"""从 AST JSON 生成 ir.txt，并按需解释执行。"""

import argparse
import hashlib
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from common.errors import IRError
from common.instruction import Instruction
from common.serialize import dump_json, load_json, write_instructions, write_text

from .ast_input import InvalidAST, decode_deep_json
from .codegen import generate
from .interp import RunResult, execute

_MANIFEST = ".irgen_manifest.json"
_OUTPUTS = ("ir.txt", "run.txt")


def _read_inputs(path: Path | None) -> list[int]:
    if path is None:
        return []
    values = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if not re.fullmatch(r"[+-]?[0-9]+", line):
            raise ValueError(f"{path} 第 {number} 行需要一个十进制整数")
        values.append(int(line))
    return values


def _report(inputs: list[int], result: RunResult) -> str:
    lines = ["# stdin", *map(str, inputs), "# stdout", *map(str, result.outputs)]
    lines.append("# variables")
    lines.extend(f"{name}={value}" for name, value in sorted(result.variables.items()))
    lines.extend(["# steps", str(result.steps)])
    if result.error:
        lines.extend(["# error", result.error.format()])
    return "\n".join(lines) + "\n"


def _default_dir(ast: Path) -> Path:
    name = re.sub(r"[^0-9A-Za-z_.-]", "_", ast.resolve().parent.name)
    if name in ("", ".", "..", "_generated"):
        raise ValueError("请使用 --out 指定输出目录")
    return Path("output") / name


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_manifest(path: Path) -> dict[str, str]:
    """只接受本模块的完整清单，不把清单中的任意字符串当作文件路径。"""
    message = f"输出清单无效，请检查 {path} 或另选输出目录"
    try:
        data = load_json(path)
    except ValueError as exc:
        raise ValueError(message) from exc
    if not isinstance(data, dict) or data.get("tool") != "mini-c-irgen":
        raise ValueError(message)
    files = data.get("files")
    if not isinstance(files, dict) or set(files) not in ({"ir.txt"}, set(_OUTPUTS)):
        raise ValueError(message)
    for digest in files.values():
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(message)
    return files


def _prepare_output(out: Path, args: argparse.Namespace) -> None:
    """先保护输入，再清理上次生成且内容未变的文件。"""
    for name in (*_OUTPUTS, _MANIFEST):
        path = out / name
        if path.is_symlink():
            raise ValueError(f"输出文件不能是符号链接 {path}")
        for src in (args.ast, args.stdin):
            if src and path.exists() and src.exists() and path.samefile(src):
                raise ValueError(f"输出文件不能覆盖输入文件 {src}")

    manifest = out / _MANIFEST
    if manifest.exists():
        files = _read_manifest(manifest)
        for name in _OUTPUTS:
            path = out / name
            if name in files and path.is_file() and _digest(path) == files[name]:
                path.unlink()
        manifest.unlink()

    # 不执行时允许目录中保留用户自己的 run.txt。
    required = _OUTPUTS if args.execute else ("ir.txt",)
    for name in required:
        if (out / name).exists():
            raise ValueError(f"已有同名文件或文件已被修改，请另选输出目录：{out / name}")


def _write_outputs(out: Path, code: list[Instruction], report: str | None) -> None:
    """在临时目录中写完本次结果，避免写入失败留下半份报告。"""
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as temp:
        stage = Path(temp)
        write_instructions(code, stage / "ir.txt")
        if report is not None:
            write_text(report, stage / "run.txt")
        names = _OUTPUTS if report is not None else ("ir.txt",)
        files = {name: _digest(stage / name) for name in names}
        dump_json({"tool": "mini-c-irgen", "files": files}, stage / _MANIFEST)
        for name in (_MANIFEST, *names):
            (stage / name).rename(out / name)


def _run(args: argparse.Namespace) -> int:
    out = args.out or _default_dir(args.ast)
    _prepare_output(out, args)

    # 由 generate 区分结构错误和非法运算符，后者需要报告节点位置并退出 1。
    try:
        ast = load_json(args.ast)
    except RecursionError:
        ast = decode_deep_json(args.ast.read_text(encoding="utf-8"))
    inputs = _read_inputs(args.stdin)
    code = generate(ast)
    result = execute(code, inputs) if args.execute else None
    _write_outputs(out, code, _report(inputs, result) if result is not None else None)
    if result is not None and result.error:
        print(result.error.format(), file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m irgen", description=__doc__)
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--ast", required=True, type=Path, help="输入的 AST JSON")
    parser.add_argument("--out", type=Path, help="输出目录，仅替换本工具生成且未经修改的文件")
    parser.add_argument("--exec", dest="execute", action="store_true", help="解释执行 TAC")
    parser.add_argument("--stdin", type=Path, help="每行一个整数的输入文件")
    args = parser.parse_args(argv)
    if args.stdin and not args.execute:
        parser.error("--stdin 需要与 --exec 一起使用")
    try:
        return _run(args)
    except (OSError, ValueError, InvalidAST) as exc:
        print(f"输入输出错误：{exc}", file=sys.stderr)
        return 2
    except IRError as exc:
        print(exc.record.format(), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
