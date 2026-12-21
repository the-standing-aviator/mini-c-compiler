"""命令行入口只替换自己生成且未经修改的文件。"""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
from typing import Iterable

from .serialize import dump_json, load_json


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ManagedOutputs:
    """用清单区分编译产物和用户文件。每个入口只接受预先约定的文件组合。"""

    def __init__(self, out: Path, name: str, variants: Iterable[tuple[str, ...]]):
        self.out = out
        self.manifest = out / f".{name}_manifest.json"
        self.tool = f"mini-c-{name}"
        self.variants = [set(names) for names in variants]
        self.written: dict[str, str] = {}

    def _previous(self) -> dict[str, str]:
        if not self.manifest.exists():
            return {}
        message = f"输出清单无效，请检查 {self.manifest} 或另选输出目录"
        try:
            data = load_json(self.manifest)
        except (ValueError, RecursionError) as exc:
            raise ValueError(message) from exc
        if not isinstance(data, dict) or data.get("tool") != self.tool:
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
        names = set().union(*self.variants)
        for name in sorted(names | {self.manifest.name}):
            path = self.out / name
            if path.is_symlink():
                raise ValueError(f"输出文件不能是符号链接 {path}")
            for source in protected:
                if path.resolve() == source.resolve() or (
                    path.exists() and source.exists() and path.samefile(source)
                ):
                    raise ValueError(f"输出文件不能覆盖输入文件 {source}")

        previous = self._previous()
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
        self.manifest.unlink(missing_ok=True)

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
