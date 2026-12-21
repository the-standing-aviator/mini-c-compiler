"""NFA / DFA 的 DOT 可视化测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from lexer import build_lexer, write_generator_report  # noqa: E402
from lexer.regex import OTHER  # noqa: E402
from lexer.visualize import format_symbols  # noqa: E402


class VisualizationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lexer = build_lexer(ROOT / "rules" / "lex_rules.txt")

    def test_nfa_dot(self) -> None:
        dot = self.lexer.to_nfa_dot()
        self.assertTrue(dot.startswith('digraph "NFA"'))
        self.assertIn("__start", dot)
        self.assertIn("shape=doublecircle", dot)
        self.assertIn("ε", dot)
        self.assertIn("[KW_INT]", dot)

    def test_dfa_dot(self) -> None:
        dot = self.lexer.to_dfa_dot()
        self.assertTrue(dot.startswith('digraph "DFA"'))
        self.assertIn("->", dot)
        self.assertIn("[KW_INT]", dot)

    def test_minimized_dfa_dot(self) -> None:
        dot = self.lexer.to_minimized_dfa_dot()
        self.assertTrue(dot.startswith('digraph "DFA_minimized"'))
        self.assertIn("->", dot)

    def test_write_generator_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            files = write_generator_report(self.lexer, directory)
            self.assertEqual(
                set(files),
                {"nfa_dot", "dfa_raw_json", "dfa_json", "dfa_dot", "report"},
            )
            self.assertEqual(
                {path.name for path in files.values()},
                {
                    "lex_nfa.dot",
                    "lex_dfa_raw.json",
                    "lex_dfa.json",
                    "lex_dfa.dot",
                    "lex_report.txt",
                },
            )
            for name, path in files.items():
                with self.subTest(name=name):
                    self.assertTrue(path.exists())
                    content = path.read_text(encoding="utf-8")
                    self.assertGreater(len(content), 20)
                    if path.suffix == ".dot":
                        self.assertTrue(content.startswith("digraph"))

    def test_format_symbols(self) -> None:
        self.assertEqual(format_symbols(frozenset({"0", "1", "2"})), "0-2")
        self.assertEqual(format_symbols(frozenset({"a", "b", "*"})), "* a-b")
        self.assertEqual(
            format_symbols(frozenset({"a", OTHER})), "a other"
        )


if __name__ == "__main__":
    unittest.main()
