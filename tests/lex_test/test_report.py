"""词法生成器报告与 DFA JSON 测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from lexer import build_lexer  # noqa: E402
from lexer.regex import OTHER  # noqa: E402
from lexer.report import dfa_to_dict, generator_report_text, symbols_to_ranges  # noqa: E402

RULES = ROOT / "rules" / "lex_rules.txt"


class SymbolsToRangesTest(unittest.TestCase):
    def test_ranges_are_merged(self) -> None:
        self.assertEqual(
            symbols_to_ranges(frozenset({"a", "b", "c"})),
            [[97, 99]],
        )
        self.assertEqual(
            symbols_to_ranges(frozenset({"_", "a", "c"})),
            [[95, 95], [97, 97], [99, 99]],
        )

    def test_other_expands_to_complement(self) -> None:
        ranges = symbols_to_ranges(
            frozenset({OTHER}),
            frozenset({"a", OTHER}),
        )
        self.assertEqual(ranges, [[0, 96], [98, 0x10FFFF]])


class DfaReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lexer = build_lexer(RULES)

    def test_raw_and_minimized_flags(self) -> None:
        raw = dfa_to_dict(self.lexer.dfa, minimized=False)
        minimized = dfa_to_dict(self.lexer.minimized_dfa, minimized=True)
        self.assertEqual(raw["kind"], "DFA")
        self.assertEqual(minimized["kind"], "DFA")
        self.assertFalse(raw["minimized"])
        self.assertTrue(minimized["minimized"])

    def test_structure(self) -> None:
        report = dfa_to_dict(
            self.lexer.minimized_dfa,
            minimized=True,
            base_alphabet=self.lexer.alphabet,
        )
        self.assertEqual(report["start"], self.lexer.minimized_dfa.start)
        self.assertEqual(
            report["states"],
            list(range(self.lexer.minimized_dfa.state_count)),
        )
        types = {item["type"] for item in report["accept"]}
        self.assertIn("IDENT", types)
        self.assertIn("NUMBER", types)
        self.assertIn("KW_INT", types)
        self.assertIn("COMMA", types)

        transitions = report["transitions"]
        keys = [(item["from"], item["to"]) for item in transitions]
        self.assertEqual(keys, sorted(keys))
        for item in transitions:
            self.assertIsInstance(item["ranges"], list)
            self.assertTrue(item["ranges"])
            for low, high in item["ranges"]:
                self.assertIsInstance(low, int)
                self.assertIsInstance(high, int)
                self.assertLessEqual(low, high)

    def test_reproducible(self) -> None:
        other = build_lexer(RULES)
        self.assertEqual(
            dfa_to_dict(self.lexer.dfa, minimized=False),
            dfa_to_dict(other.dfa, minimized=False),
        )
        self.assertEqual(self.lexer.to_nfa_dot(), other.to_nfa_dot())
        self.assertEqual(self.lexer.to_dfa_dot(), other.to_dfa_dot())
        self.assertEqual(
            self.lexer.to_minimized_dfa_dot(),
            other.to_minimized_dfa_dot(),
        )

    def test_text_report(self) -> None:
        text = generator_report_text(self.lexer)
        self.assertIn("规则数: 25", text)
        self.assertIn("NFA 状态数:", text)
        self.assertIn("DFA 状态数（最小化前）:", text)
        self.assertIn("DFA 状态数（最小化后）:", text)
        self.assertIn("冲突: 无", text)


if __name__ == "__main__":
    unittest.main()
