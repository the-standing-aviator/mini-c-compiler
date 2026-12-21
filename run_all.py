"""Mini-C 编译器一键运行入口（docs/interface_contract.md v0.3 §8）。

用法::

    python run_all.py [SOURCE] [--stage lexer|parser|irgen] [--out DIR]
                      [--exec [--stdin FILE]]

默认编译 tests/mini_c_demo/basic.minic 到 output/basic；默认执行到 TAC。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
RULES = ROOT / "rules"
DEFAULT_SOURCE = ROOT / "tests" / "mini_c_demo" / "basic.minic"
DEFAULT_STDIN = ROOT / "tests" / "mini_c_demo" / "basic.in"
LEX_RULES = RULES / "lex_rules.txt"
GRAMMAR = RULES / "grammar.txt"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from irgen.__main__ import main as irgen_main  # noqa: E402
from lexer.__main__ import main as lexer_main  # noqa: E402
from parser.__main__ import main as parser_main  # noqa: E402

MANIFEST_NAME = ".run_all_manifest.json"
MANIFEST_TOOL = "mini-c-run-all"
ARTIFACT_NAMES = (
    "tokens.json",
    "ast.json",
    "ast.dot",
    "ir.txt",
    "run.txt",
    ".lexer_manifest.json",
    ".irgen_manifest.json",
)
_PROGRAM_RE = re.compile(r"[^0-9A-Za-z_.-]")
_RESERVED_PROGRAMS = {"", ".", "..", "_generated"}
_HEX64_RE = re.compile(r"[0-9a-fA-F]{64}")


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="run_all.py")
    parser.add_argument("source", nargs="?", type=Path, default=None)
    parser.add_argument("--stage", choices=("lexer", "parser", "irgen"), default="irgen")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--exec", dest="execute", action="store_true")
    parser.add_argument("--stdin", type=Path, default=None)
    return parser


def _same_file(first: Path, second: Path) -> bool:
    try:
        if first.exists() and second.exists() and os.path.samefile(first, second):
            return True
    except OSError:
        pass
    try:
        return first.resolve() == second.resolve()
    except OSError:
        return False


def _entry_exists(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _matches(path: Path, expected: str | None) -> bool:
    if expected is None or path.is_symlink() or not path.is_file():
        return False
    try:
        return _sha256(path) == expected
    except OSError:
        return False


def _derive_output_dir(source: Path) -> Path:
    name = source.name
    stem = name.rsplit(".", 1)[0] if "." in name else name
    program = _PROGRAM_RE.sub("_", stem)
    if program in _RESERVED_PROGRAMS:
        raise ValueError("无法从源文件名推导输出目录，请使用 --out 指定")
    return Path("output") / program


def _requested_names(stage: str, execute: bool) -> set[str]:
    names = {"tokens.json", ".lexer_manifest.json"}
    if stage in ("parser", "irgen"):
        names.update(("ast.json", "ast.dot"))
    if stage == "irgen":
        names.add("ir.txt")
        names.add(".irgen_manifest.json")
        if execute:
            names.add("run.txt")
    return names


def _read_manifest(path: Path) -> dict[str, str]:
    if not _entry_exists(path):
        return {}
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"输出目录中的 {MANIFEST_NAME} 不是普通文件")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取 {MANIFEST_NAME}：{exc}") from exc
    if not isinstance(data, dict) or data.get("tool") != MANIFEST_TOOL:
        raise ValueError(f"{MANIFEST_NAME} 不是本入口生成的清单")
    files = data.get("files")
    if not isinstance(files, dict):
        raise ValueError(f"{MANIFEST_NAME} 缺少 files 对象")
    hashes: dict[str, str] = {}
    for name, digest in files.items():
        if name not in ARTIFACT_NAMES:
            continue
        if not isinstance(digest, str) or _HEX64_RE.fullmatch(digest) is None:
            raise ValueError(f"{MANIFEST_NAME} 中的 {name!r} 哈希非法")
        hashes[name] = digest.lower()
    return hashes


def _looks_like_execution_report(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            return handle.readline(10).rstrip(b"\r\n") == b"# stdin"
    except OSError:
        return False


def _write_manifest(out_dir: Path, files: dict[str, str]) -> None:
    manifest_path = out_dir / MANIFEST_NAME
    if not files:
        if _entry_exists(manifest_path):
            manifest_path.unlink()
        return
    payload = {
        "tool": MANIFEST_TOOL,
        "version": 1,
        "files": dict(sorted(files.items())),
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _record(out_dir: Path, names: tuple[str, ...], files: dict[str, str]) -> None:
    for name in names:
        path = out_dir / name
        if path.is_file() and not path.is_symlink():
            files[name] = _sha256(path)


def _unlink_outputs(out_dir: Path, names: tuple[str, ...]) -> None:
    for name in names:
        path = out_dir / name
        if _entry_exists(path):
            path.unlink()


def _run(args: argparse.Namespace) -> int:
    source = DEFAULT_SOURCE if args.source is None else args.source
    source_was_default = args.source is None
    out_dir = args.out if args.out is not None else _derive_output_dir(source)

    stdin_path: Path | None = None
    if args.execute:
        if args.stdin is not None:
            stdin_path = args.stdin
        elif source_was_default:
            stdin_path = DEFAULT_STDIN

    protected = [source, LEX_RULES, GRAMMAR]
    if stdin_path is not None:
        protected.append(stdin_path)

    manifest_path = out_dir / MANIFEST_NAME
    all_outputs = [out_dir / name for name in ARTIFACT_NAMES] + [manifest_path]
    for output in all_outputs:
        for input_path in protected:
            if _same_file(output, input_path):
                raise ValueError(
                    f"输出文件 {output} 与输入文件 {input_path} 相同，拒绝覆盖"
                )

    old_hashes = _read_manifest(manifest_path)

    requested = _requested_names(args.stage, args.execute)
    for name in sorted(requested):
        path = out_dir / name
        if _entry_exists(path) and not _matches(path, old_hashes.get(name)):
            raise ValueError(
                f"输出文件 {path} 已存在且不是本入口上次生成的产物，拒绝覆盖"
            )

    # 非执行模式下 IRGen 不会写 run.txt，但会删除看起来像旧执行报告的
    # 非本入口文件；先拒绝这种情况，避免误删用户文件。
    if args.stage == "irgen" and not args.execute:
        run_path = out_dir / "run.txt"
        if (
            _entry_exists(run_path)
            and not _matches(run_path, old_hashes.get("run.txt"))
            and _looks_like_execution_report(run_path)
        ):
            raise ValueError(f"输出文件 {run_path} 是已有执行报告，拒绝删除")

    # 只清理本入口上一次成功写入且未被用户修改的产物。
    for name, expected in old_hashes.items():
        path = out_dir / name
        if _matches(path, expected):
            path.unlink()
    if _entry_exists(manifest_path):
        manifest_path.unlink()

    managed: dict[str, str] = {}

    def save_manifest() -> None:
        _write_manifest(out_dir, managed)

    # 1. 词法
    code = lexer_main(
        [
            "run",
            "--rules",
            str(LEX_RULES),
            "--source",
            str(source),
            "--out",
            str(out_dir),
        ]
    )
    if code != 0:
        _unlink_outputs(out_dir, ("tokens.json", ".lexer_manifest.json"))
        save_manifest()
        return code
    _record(out_dir, ("tokens.json", ".lexer_manifest.json"), managed)
    save_manifest()
    if args.stage == "lexer":
        return 0

    # 2. 语法
    code = parser_main(
        [
            "run",
            "--grammar",
            str(GRAMMAR),
            "--tokens",
            str(out_dir / "tokens.json"),
            "--out",
            str(out_dir),
        ]
    )
    if code != 0:
        _unlink_outputs(out_dir, ("ast.json", "ast.dot"))
        save_manifest()
        return code
    _record(out_dir, ("ast.json", "ast.dot"), managed)
    save_manifest()
    if args.stage == "parser":
        return 0

    # 3. 中间代码 / 解释执行
    irgen_args = [
        "run",
        "--ast",
        str(out_dir / "ast.json"),
        "--out",
        str(out_dir),
    ]
    if args.execute:
        irgen_args.append("--exec")
    if stdin_path is not None:
        irgen_args.extend(("--stdin", str(stdin_path)))

    code = irgen_main(irgen_args)
    if code != 0:
        # 运行时失败由 IRGen 写出 run.txt；此时保留 ir.txt 与 run.txt。
        run_path = out_dir / "run.txt"
        if args.execute and code == 1 and run_path.is_file():
            _record(
                out_dir,
                ("ir.txt", "run.txt", ".irgen_manifest.json"),
                managed,
            )
            save_manifest()
            return code
        names = (
            ("ir.txt", "run.txt", ".irgen_manifest.json")
            if args.execute
            else ("ir.txt", ".irgen_manifest.json")
        )
        _unlink_outputs(out_dir, names)
        save_manifest()
        return code

    _record(out_dir, ("ir.txt", ".irgen_manifest.json"), managed)
    if args.execute:
        _record(out_dir, ("run.txt",), managed)
    save_manifest()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_argument_parser()
    args = parser.parse_args(argv)

    if args.execute and args.stage != "irgen":
        print("参数错误：--exec 只能在 --stage irgen 时使用", file=sys.stderr)
        return 2
    if args.stdin is not None and not args.execute:
        print("参数错误：--stdin 需要与 --exec 一起使用", file=sys.stderr)
        return 2

    try:
        return _run(args)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"运行入口错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
