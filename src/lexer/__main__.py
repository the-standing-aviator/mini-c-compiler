"""词法阶段独立入口。

契约/设计依据：docs/interface_contract.md v0.3 §8、docs/design.md「词法生成器报告」。

用法::

    python -m lexer gen --rules rules/lex_rules.txt --out output/_generated
    python -m lexer run --rules rules/lex_rules.txt --source tests/mini_c_demo/basic.minic --out output/basic

``run`` 在输出目录登记 Token 清单，重跑时同步清理未被修改的下游产物。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common.outputs import TOKENS, ManagedOutputs, default_output
from common.serialize import write_tokens

from .engine import build_lexer
from .errors import LexError
from .report import write_generator_report


def _derive_run_out(source: str) -> Path:
    return default_output(Path(source).name.rsplit(".", 1)[0])


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m lexer")
    subparsers = parser.add_subparsers(dest="command", required=True)

    gen = subparsers.add_parser("gen", help="生成词法生成器报告")
    gen.add_argument("--rules", default="rules/lex_rules.txt", help="词法规则文件")
    gen.add_argument("--out", default="output/_generated", help="输出目录")

    run = subparsers.add_parser("run", help="运行词法分析")
    run.add_argument("--rules", default="rules/lex_rules.txt", help="词法规则文件")
    run.add_argument("--source", required=True, help="Mini-C 源程序")
    run.add_argument("--out", default=None, help="输出目录")
    return parser


def _run(args: argparse.Namespace, rules: Path) -> None:
    source = Path(args.source)
    out = Path(args.out) if args.out else _derive_run_out(args.source)
    outputs = ManagedOutputs(out, "lexer")
    try:
        lexer = build_lexer(rules)
        tokens = lexer.tokenize(source.read_text(encoding="utf-8-sig"), source_name=str(source))
    except (LexError, OSError, UnicodeError):
        # 没有新文件要写，仍要让旧结果失效，并保留用户编辑过的文件。
        outputs.prepare((), [source, rules])
        raise
    outputs.prepare(TOKENS, [source, rules])
    with outputs.stage() as stage:
        write_tokens(tokens, stage / "tokens.json")


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    rules = Path(args.rules)
    try:
        if args.command == "gen":
            try:
                lexer = build_lexer(rules)
            except (LexError, OSError, UnicodeError):
                ManagedOutputs(Path(args.out), "run_all_lexer").prepare((), [rules])
                raise
            write_generator_report(lexer, args.out)
        else:
            _run(args, rules)
        return 0
    except LexError as error:
        print(error.record.format(), file=sys.stderr)
        return 2 if isinstance(error.__cause__, (OSError, UnicodeError)) else 1
    except (ValueError, OSError) as error:
        print(f"词法错误：{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
