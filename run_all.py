"""编译 Mini-C 源程序，或单独生成词法、语法分析器报告。"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
LEX_RULES = ROOT / "rules" / "lex_rules.txt"
GRAMMAR = ROOT / "rules" / "grammar.txt"
DEMO = ROOT / "tests" / "mini_c_demo"
sys.path.insert(0, str(ROOT / "src"))

from common.errors import CompilerError
from common.outputs import EXECUTION, REPORTS, STAGES, ManagedOutputs, default_output
from common.serialize import (
    write_ast, write_ast_dot, write_instructions, write_text, write_tokens,
)
from irgen import generate
from irgen.__main__ import format_report, read_inputs
from irgen.interp import execute
from lexer import build_lexer
from lexer.__main__ import main as lexer_main
from parser import build_parser
from parser.__main__ import main as parser_main


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("source", nargs="?", type=Path, help="源文件，默认使用 basic.minic")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--stage", choices=STAGES, default="irgen", help="编译到指定阶段，默认 irgen")
    mode.add_argument("--gen", choices=REPORTS, help="只生成指定分析器的报告")
    cli.add_argument("--out", type=Path, help="指定输出目录")
    cli.add_argument("--exec", dest="execute", action="store_true", help="解释执行并显示程序输出")
    cli.add_argument("--stdin", type=Path, help="执行时的输入文件，每行一个整数")
    args = cli.parse_args(argv)
    if args.gen and (args.source or args.execute or args.stdin):
        cli.error("--gen 只能与 --out 搭配使用")
    if args.execute and args.stage != "irgen":
        cli.error("--exec 需要编译到 irgen 阶段")
    if args.stdin and not args.execute:
        cli.error("--stdin 需要与 --exec 一起使用")
    return args


def _reports(kind: str, out: Path) -> int:
    # 直接复用独立入口，报告和清单只发布一次。
    if kind == "lexer":
        status = lexer_main(["gen", "--rules", str(LEX_RULES), "--out", str(out)])
    else:
        status = parser_main(["gen", "--grammar", str(GRAMMAR), "--out", str(out)])
    if not status:
        print(f"报告目录 {out}")
    return status


def _compile(source: Path, out: Path, args: argparse.Namespace) -> int:
    outputs = ManagedOutputs(out, "run_all")
    required = EXECUTION if args.execute else STAGES[args.stage]
    outputs.prepare(required, [source, args.stdin, LEX_RULES, GRAMMAR])
    inputs = read_inputs(args.stdin)
    text = source.read_text(encoding="utf-8-sig")

    # 阶段之间直接传递内存对象。每次将一个完整阶段的文件移出临时目录。
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as temp:
        work = Path(temp)
        lexer = build_lexer(LEX_RULES)
        tokens = lexer.tokenize(text, source_name=str(source))
        write_tokens(tokens, work / "tokens.json")
        outputs.publish(work)

        if args.stage == "lexer":
            return 0

        parser = build_parser(GRAMMAR)
        program = parser.parse(tokens)
        write_ast(program, work / "ast.json")
        write_ast_dot(program, work / "ast.dot")
        outputs.publish(work)

        if args.stage == "parser":
            return 0

        code = generate(program)
        write_instructions(code, work / "ir.txt")
        outputs.publish(work)

        if args.execute:
            result = execute(code, inputs)
            write_text(format_report(inputs, result), work / "run.txt")
            outputs.publish(work)
            for value in result.outputs:
                print(value)
            if result.error:
                print(result.error.format(), file=sys.stderr)
                return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        if args.gen:
            return _reports(args.gen, args.out or Path("output/_generated"))
        # 仅默认示例自动配套 basic.in，显式指定的程序由用户提供输入。
        if args.execute and args.source is None and args.stdin is None:
            args.stdin = DEMO / "basic.in"
        source = args.source or DEMO / "basic.minic"
        out = args.out or default_output(source.name.rsplit(".", 1)[0])
        status = _compile(source, out, args)
        if status == 0 and not args.execute:
            print(f"已在 {out} 生成 {', '.join(STAGES[args.stage])}")
        return status
    except CompilerError as exc:
        print(exc.record.format(), file=sys.stderr)
        # 词法规则读取失败时，Lexer 会将文件或编码错误包装为 LexError。
        return 2 if isinstance(exc.__cause__, (OSError, UnicodeError)) else 1
    except (OSError, ValueError) as exc:
        print(f"输入输出错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
