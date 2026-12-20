"""词法阶段独立入口。

契约/设计依据：docs/interface_contract.md v0.3 §8、docs/design.md「词法生成器报告」。

用法::

    python -m lexer gen --rules rules/lex_rules.txt --out output/_generated
    python -m lexer run --rules rules/lex_rules.txt --source tests/mini_c_demo/basic.minic --out output/basic
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .engine import build_lexer
from .errors import LexError
from .report import write_generator_report

_PROGRAM_RE = re.compile(r"[^0-9A-Za-z_.-]")
_RESERVED_PROGRAMS = {"", ".", "..", "_generated"}


def _derive_run_out(source: str) -> Path:
    """按契约 §8 从源文件名推导 output/<program>。"""
    name = Path(source).name
    stem = name.rsplit(".", 1)[0] if "." in name else name
    program = _PROGRAM_RE.sub("_", stem)
    if program in _RESERVED_PROGRAMS:
        raise ValueError("无法从源文件名推导输出目录，请使用 --out 指定")
    return Path("output") / program


def _write_tokens(tokens, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "tokens.json"
    payload = [token.to_dict() for token in tokens]
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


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


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    rules_path = Path(args.rules)
    # 先区分 I/O/编码错误（退出码 2）与规则内容错误（退出码 1）
    try:
        rules_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        print(f"词法错误：无法读取规则文件 {rules_path}：{exc}", file=sys.stderr)
        return 2

    try:
        lexer = build_lexer(rules_path)
    except LexError as error:
        print(error.record.format(), file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as exc:
        print(f"词法错误：无法读取规则文件 {rules_path}：{exc}", file=sys.stderr)
        return 2

    if args.command == "gen":
        try:
            write_generator_report(lexer, args.out)
        except OSError as exc:
            print(f"词法错误：无法写入输出目录 {args.out}：{exc}", file=sys.stderr)
            return 2
        return 0

    source_path = Path(args.source)
    try:
        source = source_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        print(f"词法错误：无法读取源文件 {source_path}：{exc}", file=sys.stderr)
        return 2

    try:
        tokens = lexer.tokenize(source, source_name=str(source_path))
    except LexError as error:
        print(error.record.format(), file=sys.stderr)
        return 1

    try:
        out_dir = Path(args.out) if args.out is not None else _derive_run_out(args.source)
        _write_tokens(tokens, out_dir)
    except ValueError as exc:
        print(f"词法错误：{exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"词法错误：无法写入输出目录：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
