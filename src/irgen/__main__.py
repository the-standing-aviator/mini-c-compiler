"""从 AST JSON 生成 ir.txt，并按需解释执行。"""

import argparse
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from common.errors import IRError
from common.outputs import ManagedOutputs
from common.serialize import load_json, write_instructions, write_text

from .ast_input import InvalidAST, decode_deep_json
from .codegen import generate
from .interp import RunResult, execute

_OUTPUTS = ("ir.txt", "run.txt")


def read_inputs(path: Path | None) -> list[int]:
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


def format_report(inputs: list[int], result: RunResult) -> str:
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
    outputs = ManagedOutputs(out, "irgen", [_OUTPUTS[:1], _OUTPUTS])
    outputs.prepare(_OUTPUTS if args.execute else _OUTPUTS[:1], [args.ast, args.stdin])

    # 由 generate 区分结构错误和非法运算符，后者需要报告节点位置并退出 1。
    try:
        ast = load_json(args.ast)
    except RecursionError:
        ast = decode_deep_json(args.ast.read_text(encoding="utf-8"))
    inputs = read_inputs(args.stdin)
    code = generate(ast)
    result = execute(code, inputs) if args.execute else None
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as temp:
        stage = Path(temp)
        write_instructions(code, stage / "ir.txt")
        if result is not None:
            write_text(format_report(inputs, result), stage / "run.txt")
        outputs.publish(stage)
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
