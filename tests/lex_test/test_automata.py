"""NFA / DFA 构造与最小化的测试。"""

from __future__ import annotations

import random
import string
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from lexer import build_lexer  # noqa: E402
from lexer.dfa import DFA, epsilon_closure  # noqa: E402
from lexer.nfa import NFA  # noqa: E402
from lexer.regex import OTHER  # noqa: E402


def dfa_accepts(dfa: DFA, text: str, alphabet: frozenset[str]) -> bool:
    state = dfa.start
    for ch in text:
        symbol = ch if ch in alphabet else OTHER
        next_state = dfa.transitions.get(state, {}).get(symbol)
        if next_state is None:
            return False
        state = next_state
    return dfa.accept[state] is not None


def nfa_accepts(nfa: NFA, text: str, alphabet: frozenset[str]) -> bool:
    current = epsilon_closure(nfa, {nfa.start})
    for ch in text:
        symbol = ch if ch in alphabet else OTHER
        targets: set[int] = set()
        for state in current:
            for edge in nfa.states[state].transitions:
                if symbol in edge.symbols:
                    targets.add(edge.target)
        if not targets:
            return False
        current = epsilon_closure(nfa, targets)
    return any(nfa.states[state].accept_rule is not None for state in current)


class EpsilonClosureTest(unittest.TestCase):
    def test_closure_includes_self_and_follows_epsilon_cycles(self) -> None:
        nfa = NFA()
        for _ in range(4):
            nfa.new_state()
        nfa.add_epsilon(0, 1)
        nfa.add_epsilon(1, 2)
        nfa.add_epsilon(2, 1)
        nfa.add_epsilon(0, 3)
        self.assertEqual(epsilon_closure(nfa, {0}), frozenset({0, 1, 2, 3}))
        self.assertEqual(epsilon_closure(nfa, {3}), frozenset({3}))


class RealRulesAutomataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lexer = build_lexer(ROOT / "rules" / "lex_rules.txt")
        cls.sample_texts: list[str] = []
        chars = "aifntrwx_09=<>!+-*/;(){} \n"
        for length in range(3):
            cls.sample_texts.extend(cls._all_strings(length, chars))
        rng = random.Random(20261209)
        pool = string.printable + "中文测试@#$"
        for _ in range(500):
            cls.sample_texts.append(
                "".join(rng.choice(pool) for _ in range(rng.randint(0, 6)))
            )

    @staticmethod
    def _all_strings(length: int, chars: str) -> list[str]:
        if length == 0:
            return [""]
        return [
            prefix + ch
            for prefix in RealRulesAutomataTest._all_strings(length - 1, chars)
            for ch in chars
        ]

    def test_state_counts_are_positive(self) -> None:
        self.assertGreater(self.lexer.nfa.state_count, 0)
        self.assertGreater(self.lexer.dfa.state_count, 0)
        self.assertGreater(self.lexer.minimized_dfa.state_count, 0)

    def test_minimization_reduces_states(self) -> None:
        self.assertLess(
            self.lexer.minimized_dfa.state_count,
            self.lexer.dfa.state_count,
        )

    def test_nfa_and_dfa_accept_same_language(self) -> None:
        for text in self.sample_texts:
            self.assertEqual(
                nfa_accepts(self.lexer.nfa, text, self.lexer.alphabet),
                dfa_accepts(self.lexer.dfa, text, self.lexer.alphabet),
                msg=f"NFA/DFA 不一致：{text!r}",
            )

    def test_minimized_dfa_accepts_same_language(self) -> None:
        for text in self.sample_texts:
            self.assertEqual(
                dfa_accepts(self.lexer.dfa, text, self.lexer.alphabet),
                dfa_accepts(self.lexer.minimized_dfa, text, self.lexer.alphabet),
                msg=f"最小化前后不一致：{text!r}",
            )

    def test_statistics(self) -> None:
        stats = self.lexer.statistics()
        self.assertEqual(stats["rules"], len(self.lexer.rules))
        self.assertEqual(stats["nfa_states"], self.lexer.nfa.state_count)
        self.assertEqual(stats["dfa_states"], self.lexer.dfa.state_count)
        self.assertEqual(
            stats["minimized_dfa_states"],
            self.lexer.minimized_dfa.state_count,
        )
        self.assertEqual(stats["alphabet_size"], len(self.lexer.alphabet))


class SimplePatternAutomataTest(unittest.TestCase):
    def _lexer(self, rules_text: str):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rules.txt"
            path.write_text(rules_text, encoding="utf-8")
            return build_lexer(path)

    def test_simple_pattern(self) -> None:
        lexer = self._lexer('IDENT "ab"\n')
        self.assertEqual(
            [(t.type, t.value) for t in lexer.tokenize("ab")],
            [("IDENT", "ab"), ("EOF", None)],
        )
        self.assertLessEqual(
            lexer.minimized_dfa.state_count, lexer.dfa.state_count
        )

    def test_minimization_merges_equivalent_states(self) -> None:
        # 两个分支在前缀状态上共享后缀，最小化后状态数会减少
        lexer = self._lexer('IDENT "a"|"b"\nNUMBER "c"|"d"\n')
        self.assertLess(
            lexer.minimized_dfa.state_count,
            lexer.dfa.state_count,
        )
        self.assertEqual(
            [(t.type, t.value) for t in lexer.tokenize("a b c d")],
            [
                ("IDENT", "a"),
                ("IDENT", "b"),
                ("NUMBER", "c"),
                ("NUMBER", "d"),
                ("EOF", None),
            ],
        )


if __name__ == "__main__":
    unittest.main()
