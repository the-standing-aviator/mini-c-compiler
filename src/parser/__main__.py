"""``python -m parser`` 的生成器/分析器命令行入口。

用法（仓库根目录，PYTHONPATH=src）::

    python -m parser gen --grammar rules/grammar.txt --out output/_generated
    python -m parser run --grammar rules/grammar.txt --tokens output/basic/tokens.json --out output/basic
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from common.errors import ParseError
from common.serialize import (
    dump_json,
    read_tokens,
    write_ast,
    write_ast_dot,
    write_text,
)

from .parser import build_parser

__all__ = ["main"]


def _same_file(first: Path, second: Path) -> bool:
    """判断两个路径是否指向同一个文件（兼容相对路径、大小写与符号链接）。"""
    try:
        if first.exists() and second.exists() and os.path.samefile(first, second):
            return True
    except OSError:
        pass
    try:
        return first.resolve() == second.resolve()
    except OSError:
        return False


def _reject_output_conflicts(outputs: list[Path], inputs: list[Path]) -> None:
    for output in outputs:
        for source in inputs:
            if _same_file(output, source):
                raise ValueError(
                    f"输出文件 {output} 与输入/文法文件 {source} 冲突，"
                    "已中止（不会覆盖输入）"
                )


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
    outputs = [
        out_dir / "first_follow.txt",
        out_dir / "lr0_items.txt",
        out_dir / "parse_table.json",
        out_dir / "parse_conflicts.txt",
    ]
    _reject_output_conflicts(outputs, [Path(args.grammar)])
    analysis_parser = build_parser(args.grammar)
    write_text(analysis_parser.first_follow_text(), outputs[0])
    write_text(analysis_parser.lr0_items_text(), outputs[1])
    dump_json(analysis_parser.parse_table_dict(), outputs[2])
    write_text(analysis_parser.conflicts_text(), outputs[3])
    return 0


def _default_run_output(tokens_path: str) -> Path:
    program_name = Path(tokens_path).resolve().parent.name or "program"
    return Path("output") / program_name


def _run_run(args: argparse.Namespace) -> int:
    out_dir = Path(args.out) if args.out else _default_run_output(args.tokens)
    outputs = [out_dir / "ast.json", out_dir / "ast.dot"]
    _reject_output_conflicts(
        outputs, [Path(args.grammar), Path(args.tokens)]
    )
    tokens = read_tokens(args.tokens)
    analysis_parser = build_parser(args.grammar)
    ast = analysis_parser.parse(tokens)
    write_ast(ast, outputs[0])
    write_ast_dot(ast, outputs[1])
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
