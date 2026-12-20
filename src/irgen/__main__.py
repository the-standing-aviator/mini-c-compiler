"""从 AST JSON 生成 ir.txt，并按需解释执行。"""

import argparse
import json
from pathlib import Path
import re
import sys

from .ast_input import InvalidAST
from .codegen import generate
from .interp import RunResult, execute
from .model import IRError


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


def _run(args: argparse.Namespace) -> int:
    out = args.out or _default_dir(args.ast)
    ir_file, run_file = out / "ir.txt", out / "run.txt"
    for path in (ir_file, run_file):
        if path.is_symlink():
            raise ValueError(f"输出文件不能是符号链接 {path}")
        for src in (args.ast, args.stdin):
            if src and path.exists() and src.exists() and path.samefile(src):
                raise ValueError(f"输出文件不能覆盖输入文件 {src}")

    # 只清理曾由本阶段写出的报告，避免误删用户目录中的同名文件。
    if run_file.is_file():
        with run_file.open("rb") as report:
            previous_run = report.readline(10).rstrip(b"\r\n") == b"# stdin"
        if previous_run:
            run_file.unlink()
        elif args.execute:
            raise ValueError(f"请另选输出目录，已有同名文件 {run_file}")

    ast = json.loads(args.ast.read_text(encoding="utf-8"))
    inputs = _read_inputs(args.stdin)
    code = generate(ast)
    out.mkdir(parents=True, exist_ok=True)
    text = "".join(inst.format() + "\n" for inst in code)
    ir_file.write_text(text, encoding="utf-8", newline="\n")
    if not args.execute:
        return 0

    result = execute(code, inputs)
    run_file.write_text(_report(inputs, result), encoding="utf-8", newline="\n")
    if result.error:
        print(result.error.format(), file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m irgen", description=__doc__)
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--ast", required=True, type=Path, help="输入的 AST JSON")
    parser.add_argument("--out", type=Path, help="输出目录")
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
