"""``python -m parser`` 的生成器/分析器命令行入口。

用法（仓库根目录，PYTHONPATH=src）::

    python -m parser gen --grammar rules/grammar.txt --out output/_generated
    python -m parser run --grammar rules/grammar.txt --tokens output/basic/tokens.json --out output/basic
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common.errors import ParseError
from common.outputs import AST, REPORTS, ManagedOutputs, default_output
from common.serialize import (
    dump_json,
    read_tokens,
    write_ast,
    write_ast_dot,
    write_text,
)

from .parser import build_parser

__all__ = ["main"]


def _build_argument_parser() -> argparse.ArgumentParser:
    argument_parser = argparse.ArgumentParser(prog="python -m parser")
    subparsers = argument_parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("gen", help="生成 FIRST/FOLLOW、LR(0)、ACTION/GOTO 报告")
    generate.add_argument("--grammar", default="rules/grammar.txt")
    generate.add_argument("--out", default=None)
    generate.set_defaults(handler=_run_gen)

    run = subparsers.add_parser("run", help="分析 Token JSON 并输出 AST 与 DOT")
    run.add_argument("--grammar", default="rules/grammar.txt")
    run.add_argument("--tokens", required=True)
    run.add_argument("--out", default=None)
    run.set_defaults(handler=_run_run)

    return argument_parser


def _run_gen(args: argparse.Namespace) -> int:
    out_dir = Path(args.out) if args.out else Path("output") / "_generated"
    outputs = ManagedOutputs(out_dir, "run_all_parser")
    outputs.prepare(REPORTS["parser"], [Path(args.grammar)])
    analysis_parser = build_parser(args.grammar)
    with outputs.stage() as stage:
        write_text(analysis_parser.first_follow_text(), stage / "first_follow.txt")
        write_text(analysis_parser.lr0_items_text(), stage / "lr0_items.txt")
        dump_json(analysis_parser.parse_table_dict(), stage / "parse_table.json")
        write_text(analysis_parser.conflicts_text(), stage / "parse_conflicts.txt")
    return 0


def _run_run(args: argparse.Namespace) -> int:
    tokens_path = Path(args.tokens)
    out = Path(args.out) if args.out else default_output(tokens_path.resolve().parent.name)
    outputs = ManagedOutputs(out, "parser")
    outputs.prepare(AST, [Path(args.grammar), tokens_path])
    tokens = read_tokens(tokens_path)
    analysis_parser = build_parser(args.grammar)
    ast = analysis_parser.parse(tokens)
    with outputs.stage() as stage:
        write_ast(ast, stage / "ast.json")
        write_ast_dot(ast, stage / "ast.dot")
    return 0


def main(argv: list[str] | None = None) -> int:
    argument_parser = _build_argument_parser()
    args = argument_parser.parse_args(argv)
    try:
        return args.handler(args)
    except ParseError as exc:
        print(exc.record.format(), file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"parser: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
