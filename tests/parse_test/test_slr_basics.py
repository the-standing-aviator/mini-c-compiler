"""SLR(1) 生成器自测：文法读取、FIRST/FOLLOW、LR(0) 项目集、ACTION/GOTO。

运行方式（``mini-c-compiler/`` 目录下）::

    python -m unittest discover -s tests/parse_test -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from parser.errors import ParseError  # noqa: E402
from parser.first_follow import first_sets, follow_sets, nullable_set  # noqa: E402
from parser.grammar import parse_grammar, parse_grammar_file  # noqa: E402
from parser.table import (  # noqa: E402
    ShiftAction,
    build_slr_table,
    format_conflicts,
    format_lr0_items,
)

GRAMMAR_PATH = HERE.parents[1] / "rules" / "grammar.txt"


class ShippedGrammarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.grammar = parse_grammar_file(GRAMMAR_PATH)
        cls.table = build_slr_table(cls.grammar)

    def test_grammar_has_37_productions(self) -> None:
        self.assertEqual(len(self.grammar.productions), 37)
        self.assertEqual(
            [production.index for production in self.grammar.productions],
            list(range(1, 38)),
        )
        self.assertEqual(self.grammar.start, "S")

    def test_follow_and_first(self) -> None:
        nullable = nullable_set(self.grammar)
        first = first_sets(self.grammar, nullable)
        follow = follow_sets(self.grammar, first, nullable)
        self.assertEqual(follow["StatementList"], {"$", "}"})
        self.assertEqual(
            first["Statement"], {"int", "IDENT", "if", "while", "read", "write", "{"}
        )
        self.assertIn("StatementList", nullable)

    def test_lr0_state_count_for_shipped_grammar(self) -> None:
        # 标准 LR(0)（ε 作为空产生式）共 77 个项目集。
        self.assertEqual(len(self.table.states), 77)

    def test_only_expected_shift_reduce_conflict(self) -> None:
        self.assertEqual(len(self.table.conflicts), 1)
        conflict = self.table.conflicts[0]
        self.assertEqual(conflict.kind, "shift/reduce")
        self.assertEqual(conflict.symbol, "else")
        self.assertEqual(conflict.prod, 16)
        self.assertEqual(conflict.resolved, "shift")
        action = self.table.action[conflict.state].get("else")
        self.assertIsInstance(action, ShiftAction)

    def test_parse_table_json_shape(self) -> None:
        payload = self.table.to_dict()
        self.assertEqual(payload["kind"], "SLR(1)")
        self.assertEqual(len(payload["productions"]), 37)
        self.assertIn("$", payload["terminals"])
        self.assertEqual(
            payload["conflicts"],
            [
                {
                    "state": self.table.conflicts[0].state,
                    "symbol": "else",
                    "kind": "shift/reduce",
                    "prod": 16,
                    "resolved": "shift",
                }
            ],
        )

    def test_reports_are_readable(self) -> None:
        self.assertIn("else", format_conflicts(self.table.conflicts))
        self.assertIn("16", format_conflicts(self.table.conflicts))
        lr0_text = format_lr0_items(self.table)
        self.assertIn("I0:", lr0_text)
        self.assertGreater(len(lr0_text.splitlines()), 80)


class GrammarFormatTest(unittest.TestCase):
    def test_percent_start_arrows_and_epsilon(self) -> None:
        grammar = parse_grammar(
            "%start S\nS ::= IDENT\nS -> A\nA -> ε\nA ->\n"
        )
        self.assertEqual(grammar.start, "S")
        self.assertEqual(len(grammar.productions), 4)
        self.assertIn("IDENT", grammar.terminals)
        self.assertIn("$", grammar.terminals)
        self.assertTrue(grammar.productions[2].is_empty)
        self.assertTrue(grammar.productions[3].is_empty)

    def test_fixed_lexeme_and_token_type_unified(self) -> None:
        grammar = parse_grammar("S -> int IDENT ;\nS -> KW_INT NUMBER SEMI\n")
        self.assertEqual(grammar.productions[0].rhs, ("int", "IDENT", ";"))
        self.assertEqual(grammar.productions[1].rhs, ("int", "NUMBER", ";"))

    def test_unknown_symbol_reports_grammar_line(self) -> None:
        with self.assertRaises(ParseError) as caught:
            parse_grammar("S -> IDENT\nS -> missing_rule\n", name="toy")
        self.assertEqual(caught.exception.line, 2)
        self.assertIn("missing_rule", caught.exception.message)

    def test_bad_arrow_reports_grammar_line(self) -> None:
        with self.assertRaises(ParseError) as caught:
            parse_grammar("S -> IDENT\nS = IDENT\n", name="toy")
        self.assertEqual(caught.exception.line, 2)

    def test_conflicting_grammar_raises_parse_error(self) -> None:
        grammar = parse_grammar("S -> A\nA -> A + A\nA -> IDENT\n")
        with self.assertRaises(ParseError) as caught:
            build_slr_table(grammar)
        self.assertIn("shift/reduce", caught.exception.message)
        self.assertIn("+", caught.exception.message)


if __name__ == "__main__":
    unittest.main()
