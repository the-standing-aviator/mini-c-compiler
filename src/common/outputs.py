"""命令行入口只替换编译器生成且未经修改的文件。"""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import Iterable, Iterator

from .serialize import dump_json, load_json


TOKENS = ("tokens.json",)
AST = ("ast.json", "ast.dot")
IR = ("ir.txt",)
RUN = ("run.txt",)
STAGES = {"lexer": TOKENS, "parser": TOKENS + AST, "irgen": TOKENS + AST + IR}
EXECUTION = STAGES["irgen"] + RUN
REPORTS = {
    "lexer": ("lex_nfa.dot", "lex_dfa_raw.json", "lex_dfa.json", "lex_dfa.dot", "lex_report.txt"),
    "parser": ("first_follow.txt", "lr0_items.txt", "parse_table.json", "parse_conflicts.txt"),
}
# 每类清单只能登记该入口实际能生成的完整文件组合。
_VARIANTS = {
    "run_all": (*STAGES.values(), EXECUTION),
    "lexer": (TOKENS,),
    "parser": (AST,),
    "irgen": (IR, IR + RUN),
    "run_all_lexer": (REPORTS["lexer"],),
    "run_all_parser": (REPORTS["parser"],),
}
# 从当前阶段开始重跑，上游文件不属于本次清理范围。
_DOWNSTREAM = {
    "run_all": EXECUTION,
    "lexer": EXECUTION,
    "parser": AST + IR + RUN,
    "irgen": IR + RUN,
}


def default_output(program: str) -> Path:
    name = re.sub(r"[^0-9A-Za-z_.-]", "_", program)
    if name in ("", ".", "..", "_generated"):
        raise ValueError("无法推导输出目录，请用 --out 指定")
    return Path("output") / name


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ManagedOutputs:
    """用清单区分编译产物和用户文件。每个入口只接受预先约定的文件组合。"""

    def __init__(self, out: Path, name: str):
        self.out = out
        self.name = name
        self.manifest = out / f".{name}_manifest.json"
        self.tool = f"mini-c-{name}"
        self.variants = [set(names) for names in _VARIANTS[name]]
        self.written: dict[str, str] = {}

    def _previous(self) -> dict[str, str]:
        if not self.manifest.exists():
            return {}
        message = f"输出清单无效，请检查 {self.manifest} 或另选输出目录"
        try:
            data = load_json(self.manifest)
        except (ValueError, RecursionError) as exc:
            raise ValueError(message) from exc
        if not isinstance(data, dict) or set(data) != {"tool", "files"} or data["tool"] != self.tool:
            raise ValueError(message)
        files = data.get("files")
        if not isinstance(files, dict) or set(files) not in self.variants:
            raise ValueError(message)
        for digest in files.values():
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(message)
        return files

    def prepare(self, required: tuple[str, ...], inputs: Iterable[Path | None]) -> None:
        """先检查所有路径，再清理旧产物，避免重跑失败后留下旧的下游结果。"""
        protected = [path for path in inputs if path is not None]
        if self.name in _DOWNSTREAM:
            names = set(_DOWNSTREAM[self.name])
            owners = [
                ManagedOutputs(self.out, key) for key in _DOWNSTREAM
                if names.intersection(_VARIANTS[key][-1])
            ]
        else:
            names = self.variants[0]
            owners = [self]
        manifests = {owner.manifest.name for owner in owners}
        for name in sorted(names | manifests):
            path = self.out / name
            if path.is_symlink():
                raise ValueError(f"输出文件不能是符号链接 {path}")
            for source in protected:
                if path.resolve() == source.resolve() or (
                    path.exists() and source.exists() and path.samefile(source)
                ):
                    raise ValueError(f"拒绝覆盖输入文件 {source}")

        # 先核对所有相关清单。旧版没有清单的文件无法判断来源，按用户文件保护。
        records = [(owner, owner._previous()) for owner in owners]
        previous = {}
        for _, files in records:
            for name, digest in files.items():
                if name in names:
                    if name in previous and previous[name] != digest:
                        raise ValueError(f"输出清单记录冲突，请另选输出目录：{name}")
                    previous[name] = digest
        unchanged = {
            name for name, digest in previous.items()
            if (self.out / name).is_file() and _digest(self.out / name) == digest
        }
        for name in required:
            path = self.out / name
            if path.exists() and name not in unchanged:
                raise ValueError(f"已有同名文件或文件已被修改，请另选输出目录：{path}")
        for name in unchanged:
            (self.out / name).unlink()
        for owner, files in records:
            if not names.intersection(files):
                continue
            # 独立 Parser / IRGen 接续统一入口时，保留统一清单的上游部分。
            kept = {key: value for key, value in files.items() if key not in names}
            if kept:
                with TemporaryDirectory(dir=self.out) as temp:
                    manifest = Path(temp) / owner.manifest.name
                    dump_json({"tool": owner.tool, "files": kept}, manifest)
                    manifest.replace(owner.manifest)
            else:
                owner.manifest.unlink()

    @contextmanager
    def stage(self) -> Iterator[Path]:
        """独立入口在临时目录写完本阶段全部文件后再发布。"""
        self.out.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=self.out) as temp:
            work = Path(temp)
            yield work
            self.publish(work)

    def publish(self, stage: Path) -> None:
        """将一个完整阶段移出临时目录，失败时保留此前成功的阶段。"""
        files = list(stage.iterdir())
        hashes = self.written | {path.name: _digest(path) for path in files}
        if set(hashes) not in self.variants:
            raise ValueError("当前阶段的输出文件不完整")
        manifest = stage / self.manifest.name
        dump_json({"tool": self.tool, "files": hashes}, manifest)
        moved = []
        try:
            for path in files:
                target = self.out / path.name
                if target.exists() or target.is_symlink():
                    raise ValueError(f"拒绝覆盖已有文件 {target}")
                path.rename(target)
                moved.append(target)
            manifest.replace(self.manifest)
        except (OSError, ValueError):
            for path in moved:
                path.unlink(missing_ok=True)
            raise
        self.written = hashes
