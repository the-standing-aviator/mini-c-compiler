"""LL(1) 基础设施自测：文法读取、左递归消除、左公因子、FIRST/FOLLOW、预测表。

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

from parser import build_parser  # noqa: E402
from parser.errors import ParserConfigError  # noqa: E402
from parser.first_follow import first_sets, follow_sets, nullable_set  # noqa: E402
from parser.grammar import parse_grammar, parse_grammar_file  # noqa: E402
from parser.table import build_table  # noqa: E402
from parser.transform import (  # noqa: E402
    eliminate_left_recursion,
    extract_left_factors,
    transform,
)

GRAMMAR_PATH = HERE.parents[1] / "rules" / "grammar.txt"

TOY_LEFT_RECURSIVE = """
e ::= e "+" t | t
t ::= t "*" f | f
f ::= IDENT | "(" e ")"
"""

TOY_COMMON_PREFIX = """
s ::= "int" IDENT ";" | "int" IDENT "=" NUMBER ";"
"""


def analyse(grammar):
    """一次性算出 nullable/FIRST/FOLLOW/预测表。"""
    nullable = nullable_set(grammar)
    first = first_sets(grammar, nullable)
    follow = follow_sets(grammar, first, nullable)
    table, conflicts = build_table(grammar, first, nullable, follow)
    return nullable, first, follow, table, conflicts


class ShippedGrammarTest(unittest.TestCase):
    """仓库里的 rules/grammar.txt 应是一张可直接使用的 LL(1) 文法。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.grammar = parse_grammar_file(GRAMMAR_PATH)

    def test_start_symbol_and_terminals(self) -> None:
        self.assertEqual(self.grammar.start, "program")
        self.assertIn("stmt", self.grammar.nonterminals)
        self.assertIn('"+"', self.grammar.terminals)
        self.assertIn("IDENT", self.grammar.terminals)
        self.assertIn("EOF", self.grammar.terminals)

    def test_alternative_counts(self) -> None:
        # 每条产生式一行，7 种语句、6 种关系符
        self.assertEqual(len(self.grammar.productions_for("stmt")), 7)
        self.assertEqual(len(self.grammar.productions_for("rel_op")), 6)
        self.assertEqual(len(self.grammar.productions_for("factor")), 3)

    def test_nullable_and_follow(self) -> None:
        nullable = nullable_set(self.grammar)
        for expected in ("program", "stmt_list", "expr_tail", "term_tail", "cond_tail", "if_tail"):
            self.assertIn(expected, nullable)
        self.assertNotIn("stmt", nullable)
        self.assertNotIn("expr", nullable)

        follow = follow_sets(self.grammar, first_sets(self.grammar, nullable), nullable)
        self.assertEqual(follow["program"], {"EOF"})

    def test_only_the_dangling_else_conflict_is_resolved(self) -> None:
        _, _, follow, table, conflicts = analyse(self.grammar)
        self.assertEqual(len(conflicts), 1, "除悬空 else 外不应再有冲突")
        conflict = conflicts[0]
        self.assertEqual(conflict.nonterminal, "if_tail")
        self.assertEqual(conflict.terminal, "else")
        # 保留的必须是「以 else 开头」的那条产生式
        self.assertEqual(table[("if_tail", '"else"')].rhs, ('"else"', "stmt"))

    def test_prediction_table_covers_every_nonterminal(self) -> None:
        _, _, _, table, _ = analyse(self.grammar)
        covered = {nonterminal for nonterminal, _ in table}
        self.assertEqual(covered, set(self.grammar.nonterminals))

    def test_parser_exposes_diagnostics(self) -> None:
        parser = build_parser(GRAMMAR_PATH)
        self.assertIn("if_tail", parser.prediction_table_text())
        self.assertIn("if_tail", parser.conflicts_text())
        self.assertIn("FOLLOW", parser.first_follow_text())
        self.assertEqual(parser.transform_steps, [], "已写成 LL(1) 的文法不应被改写")


class GrammarValidationTest(unittest.TestCase):
    """文法文件写错时要尽早、清楚地报错。"""

    def test_unknown_token_type_is_rejected(self) -> None:
        with self.assertRaises(ParserConfigError) as caught:
            parse_grammar('a ::= KW_LET\n')
        self.assertIn("KW_LET", str(caught.exception))

    def test_undefined_nonterminal_is_rejected(self) -> None:
        with self.assertRaises(ParserConfigError) as caught:
            parse_grammar("a ::= missing_rule\n")
        self.assertIn("missing_rule", str(caught.exception))

    def test_missing_definition_operator_is_rejected(self) -> None:
        with self.assertRaises(ParserConfigError):
            parse_grammar("a = \"x\"\n")

    def test_hard_ll1_conflict_is_reported(self) -> None:
        # 两个备选式都以 "x" 开头，FIRST 重叠且无法靠移进优先消解
        grammar = parse_grammar('a ::= "x" "y" | "x" "z"\n')
        with self.assertRaises(ParserConfigError) as caught:
            analyse(grammar)
        self.assertIn("LL(1)", str(caught.exception))


class LeftRecursionTest(unittest.TestCase):
    """消除左递归（含间接）后再建表应无冲突。"""

    def test_direct_and_indirect_left_recursion(self) -> None:
        grammar = parse_grammar(TOY_LEFT_RECURSIVE)
        rules, steps = eliminate_left_recursion(grammar.rules())
        self.assertTrue(steps, "应该记录了改写步骤")

        for lhs, rhs in rules:
            self.assertFalse(
                rhs and rhs[0] == lhs,
                f"{lhs} 仍存在直接左递归：{lhs} -> {' '.join(rhs)}",
            )

        transformed = transform(grammar)
        nullable, first, follow, table, conflicts = analyse(transformed.grammar)
        self.assertEqual(conflicts, [])
        self.assertTrue(table)

    def test_expression_grammar_becomes_ll1(self) -> None:
        # 经典 E/T/F 左递归文法，消除后必须能建出无冲突的预测表
        grammar = parse_grammar(TOY_LEFT_RECURSIVE)
        result = transform(grammar)
        self.assertTrue(result.changed)
        self.assertTrue(any("左递归" in step for step in result.steps))


class LeftFactoringTest(unittest.TestCase):
    """提取左公因子后同层备选式的首符不再重复。"""

    def test_common_prefix_is_extracted(self) -> None:
        grammar = parse_grammar(TOY_COMMON_PREFIX)
        rules, steps = extract_left_factors(grammar.rules())
        self.assertTrue(steps)

        grouped: dict[str, list[tuple[str, ...]]] = {}
        for lhs, rhs in rules:
            grouped.setdefault(lhs, []).append(rhs)
        for lhs, rhs_list in grouped.items():
            firsts = [rhs[0] for rhs in rhs_list if rhs]
            self.assertEqual(
                len(firsts), len(set(firsts)), f"{lhs} 仍有公共前缀未提取"
            )

        result = transform(grammar)
        _, _, _, table, conflicts = analyse(result.grammar)
        self.assertEqual(conflicts, [])
        self.assertTrue(table)

    def test_already_factored_grammar_untouched(self) -> None:
        grammar = parse_grammar_file(GRAMMAR_PATH)
        rules, steps = extract_left_factors(grammar.rules())
        self.assertEqual(steps, [])
        self.assertEqual(rules, grammar.rules())


if __name__ == "__main__":
    unittest.main()
