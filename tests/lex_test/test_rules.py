"""词法规则文件读取、校验与优先级裁决测试（v0.3）。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from common.token import TOKEN_TYPES  # noqa: E402
from lexer import LexError, build_lexer  # noqa: E402
from lexer.rules import load_rules  # noqa: E402


class _TempRulesMixin:
    def _path(self, text: str) -> Path:
        handle, name = tempfile.mkstemp(suffix=".txt")
        os.close(handle)
        path = Path(name)
        path.write_text(text, encoding="utf-8")
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        return path

    def _build(self, text: str):
        return build_lexer(self._path(text))

    def _load(self, text: str):
        return load_rules(self._path(text))

    def _pairs(self, text: str, source: str):
        lexer = self._build(text)
        return [(t.type, t.value) for t in lexer.tokenize(source)]


class RuleLoadingTest(_TempRulesMixin, unittest.TestCase):
    def test_comments_and_blank_lines(self) -> None:
        rules = self._load(
            "# 整行注释\n"
            "\n"
            "IDENT   \"a\"   5    # 行尾注释\n"
            "NUMBER  \"1\"          # 缺省优先级 0\n"
        )
        self.assertEqual([r.token_type for r in rules], ["IDENT", "NUMBER"])
        self.assertEqual([r.order for r in rules], [0, 1])
        self.assertEqual([r.priority for r in rules], [5, 0])
        self.assertEqual([r.line for r in rules], [3, 4])

    def test_hash_inside_literal_or_class_is_not_comment(self) -> None:
        rules = self._load("IDENT \"#\" 5 # trailing\nIDENT [#] 5\n")
        self.assertEqual(rules[0].pattern, '"#"')
        self.assertEqual(rules[1].pattern, "[#]")
        self.assertEqual(len(rules), 2)

    def test_quoted_literal_preserves_spaces(self) -> None:
        self.assertEqual(
            self._pairs('IDENT "a b" 10  # trailing\n', "a b"),
            [("IDENT", "a b"), ("EOF", None)],
        )
        rules = self._load('IDENT [a ] 10\n')
        self.assertEqual(rules[0].pattern, "[a ]")

    def test_escaped_space_in_pattern(self) -> None:
        self.assertEqual(
            self._pairs("IDENT a\\ b 10\n", "a b"),
            [("IDENT", "a b"), ("EOF", None)],
        )

    def test_quoted_literal_rule(self) -> None:
        self.assertEqual(
            self._pairs('OP_PLUS "+" 5\n', "+"),
            [("OP_PLUS", "+"), ("EOF", None)],
        )

    def test_default_priority_is_zero(self) -> None:
        rules = self._load("IDENT \"a\"\n")
        self.assertEqual(rules[0].priority, 0)

    def test_non_overlapping_equal_priority_is_allowed(self) -> None:
        self.assertEqual(
            self._pairs("IDENT \"a\"\nNUMBER \"1\"\n", "a 1"),
            [("IDENT", "a"), ("NUMBER", "1"), ("EOF", None)],
        )

    def test_priority_overrides_a_lower_priority_rule(self) -> None:
        self.assertEqual(
            self._pairs('IDENT "a" 1\nNUMBER "a" 5\n', "a"),
            [("NUMBER", "a"), ("EOF", None)],
        )

    def test_priority_zero_is_not_discard(self) -> None:
        self.assertEqual(
            self._pairs('IDENT "a" 0\n', "a"),
            [("IDENT", "a"), ("EOF", None)],
        )

    def test_highest_priority_tie_of_different_types_is_a_conflict(self) -> None:
        with self.assertRaises(LexError) as ctx:
            self._build('IDENT "a" 5\nNUMBER "a" 5\n')
        error = ctx.exception
        self.assertIn("最高优先级 5", str(error))
        self.assertIn("IDENT", str(error))
        self.assertIn("NUMBER", str(error))
        self.assertEqual(error.line, 1)

    def test_real_rules_file_has_expected_coverage(self) -> None:
        rules = load_rules(ROOT / "rules" / "lex_rules.txt")
        produced = {r.token_type for r in rules}
        self.assertEqual(produced, set(TOKEN_TYPES) - {"EOF"})
        self.assertIn("COMMA", produced)
        # 关键字必须高于标识符，才能保证 int 是 KW_INT
        priorities = {r.token_type: r.priority for r in rules}
        self.assertGreater(priorities["KW_INT"], priorities["IDENT"])
        self.assertTrue(all(r.priority >= 0 for r in rules))


class RuleValidationTest(_TempRulesMixin, unittest.TestCase):
    def test_wrong_field_count(self) -> None:
        for text in ["IDENT\n", "IDENT a 1 extra\n"]:
            with self.subTest(text=text):
                with self.assertRaises(LexError) as ctx:
                    self._load(text)
                self.assertEqual(ctx.exception.line, 1)

    def test_unknown_token_type(self) -> None:
        with self.assertRaises(LexError):
            self._load("BOGUS a\n")
        # 新契约后不再支持 COMMENT 这类丢弃规则
        with self.assertRaises(LexError):
            self._load("COMMENT a\n")

    def test_eof_rule_is_rejected(self) -> None:
        with self.assertRaises(LexError):
            self._load("EOF a\n")

    def test_invalid_priority(self) -> None:
        for text in ["IDENT a x\n", "IDENT a -1\n", "IDENT a 1_0\n", "IDENT a +2\n"]:
            with self.subTest(text=text):
                with self.assertRaises(LexError):
                    self._load(text)

    def test_invalid_regex_reports_line(self) -> None:
        with self.assertRaises(LexError) as ctx:
            self._load("# c\nIDENT [\n")
        self.assertEqual(ctx.exception.line, 2)

    def test_nullable_pattern_is_rejected(self) -> None:
        for pattern in ['"a"*', '"a"?', '"a"|', '("a"|)']:
            with self.subTest(pattern=pattern):
                with self.assertRaises(LexError):
                    self._load(f"IDENT {pattern}\n")

    def test_no_rules(self) -> None:
        with self.assertRaises(LexError):
            self._load("# only comments\n\n")

    def test_missing_file(self) -> None:
        with self.assertRaises(LexError):
            load_rules(ROOT / "rules" / "does-not-exist.txt")


if __name__ == "__main__":
    unittest.main()
