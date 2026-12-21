"""语法分析器对外接口（契约 5 节）。

用法::

    from parser import build_parser

    parser = build_parser("rules/grammar.txt")
    ast = parser.parse(tokens)          # tokens: list[common.token.Token]
"""

from __future__ import annotations

from pathlib import Path

from common.ast import Program
from common.token import Token

from .actions import resolve_action, validate_grammar
from .engine import ParserEngine
from .errors import ParseError
from .first_follow import format_first_follow
from .grammar import Grammar, parse_grammar_file
from .table import (
    SLRTable,
    build_slr_table,
    format_conflicts,
    format_lr0_items,
)

__all__ = ["Parser", "build_parser"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GRAMMAR = PROJECT_ROOT / "rules" / "grammar.txt"


class Parser:
    """SLR(1) 语法分析器；构造时读取规则并现场构造分析表。"""

    def __init__(self, grammar_path: str | Path) -> None:
        self.grammar_path = Path(grammar_path)
        self.grammar: Grammar = parse_grammar_file(self.grammar_path)
        validate_grammar(self.grammar)
        self.table: SLRTable = build_slr_table(self.grammar)
        self._engine = ParserEngine(self.grammar, self.table, resolve_action)

    def parse(self, tokens: list[Token]) -> Program:
        result = self._engine.parse(tokens)
        if not isinstance(result, Program):
            raise ParseError("语法分析根节点不是 Program")
        return result

    # -- 生成器报告辅助（供命令行与测试使用） -----------------------------

    def first_follow_text(self) -> str:
        return format_first_follow(
            self.grammar,
            self.table.first,
            self.table.follow,
            self.table.nullable,
        )

    def lr0_items_text(self) -> str:
        return format_lr0_items(self.table)

    def parse_table_dict(self) -> dict[str, object]:
        return self.table.to_dict()

    def conflicts_text(self) -> str:
        return format_conflicts(self.table.conflicts)


def build_parser(grammar_path: str | Path) -> Parser:
    return Parser(grammar_path)
