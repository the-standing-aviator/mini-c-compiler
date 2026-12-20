"""正规式解析与字符集工具的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(SRC))

from lexer.regex import (  # noqa: E402
    OTHER,
    Alt,
    Charset,
    Concat,
    Empty,
    Optional,
    Plus,
    RegexError,
    Star,
    build_alphabet,
    collect_chars,
    is_nullable,
    parse_regex,
)


class RegexParserTest(unittest.TestCase):
    def test_literal_concatenation(self) -> None:
        node = parse_regex("int")
        self.assertIsInstance(node, Concat)
        self.assertEqual(len(node.parts), 3)

    def test_quoted_literal(self) -> None:
        node = parse_regex('"int"')
        self.assertIsInstance(node, Concat)
        self.assertEqual(len(node.parts), 3)
        self.assertEqual(parse_regex('"\\n"').chars, frozenset({"\n"}))
        self.assertEqual(parse_regex('"\\""').chars, frozenset({'"'}))

    def test_alternation(self) -> None:
        node = parse_regex("a|bc")
        self.assertIsInstance(node, Alt)
        self.assertEqual(len(node.options), 2)
        self.assertIsInstance(node.options[0], Charset)
        self.assertIsInstance(node.options[1], Concat)

    def test_group_and_star(self) -> None:
        node = parse_regex("(ab|c)*")
        self.assertIsInstance(node, Star)
        self.assertIsInstance(node.child, Alt)

    def test_plus_and_optional(self) -> None:
        self.assertIsInstance(parse_regex("a+"), Plus)
        self.assertIsInstance(parse_regex("a?"), Optional)

    def test_character_class(self) -> None:
        node = parse_regex("[a-zA-Z0-9_]")
        self.assertIsInstance(node, Charset)
        self.assertFalse(node.negated)
        self.assertEqual(len(node.chars), 26 * 2 + 10 + 1)
        self.assertEqual(node.label, "[a-zA-Z0-9_]")

    def test_negated_character_class(self) -> None:
        node = parse_regex("[^*/]")
        self.assertIsInstance(node, Charset)
        self.assertTrue(node.negated)
        self.assertEqual(node.chars, frozenset({"*", "/"}))

    def test_dot_is_negated_newline(self) -> None:
        node = parse_regex(".")
        self.assertIsInstance(node, Charset)
        self.assertTrue(node.negated)
        self.assertEqual(node.chars, frozenset({"\n"}))
        self.assertEqual(node.label, ".")

    def test_escapes(self) -> None:
        self.assertEqual(parse_regex("\\n").chars, frozenset({"\n"}))
        self.assertEqual(parse_regex("\\t").chars, frozenset({"\t"}))
        self.assertEqual(parse_regex("\\x41").chars, frozenset({"A"}))
        self.assertEqual(parse_regex("\\+").chars, frozenset({"+"}))
        self.assertEqual(parse_regex("\\\\").chars, frozenset({"\\"}))

    def test_character_class_with_escaped_chars(self) -> None:
        node = parse_regex("[\\]\\-]")
        self.assertEqual(node.chars, frozenset({"]", "-"}))

    def test_negated_class_label(self) -> None:
        node = parse_regex("//[^\\n]*")
        self.assertIsInstance(node, Concat)
        self.assertIsInstance(node.parts[2], Star)
        self.assertEqual(node.parts[2].child.label, "[^\\n]")

    def test_empty_concat_is_empty_node(self) -> None:
        self.assertIsInstance(parse_regex(""), Empty)

    def test_errors(self) -> None:
        for pattern in ["(", "(ab", ")", "[", "[z-a]", "[]", "\\", '"abc']:
            with self.subTest(pattern=pattern):
                with self.assertRaises(RegexError):
                    parse_regex(pattern)


class RegexPropertyTest(unittest.TestCase):
    def test_nullable(self) -> None:
        self.assertTrue(is_nullable(parse_regex("")))
        self.assertTrue(is_nullable(parse_regex("a*")))
        self.assertTrue(is_nullable(parse_regex("a?")))
        self.assertFalse(is_nullable(parse_regex("a+")))
        self.assertFalse(is_nullable(parse_regex("ab")))
        self.assertTrue(is_nullable(parse_regex("a|b*")))
        self.assertFalse(is_nullable(parse_regex("a|b")))

    def test_collect_and_alphabet(self) -> None:
        node = parse_regex("[a-c]x\\n")
        chars: set[str] = set()
        collect_chars(node, chars)
        self.assertEqual(chars, {"a", "b", "c", "x", "\n"})

        alphabet = build_alphabet([node])
        self.assertIn(OTHER, alphabet)
        for ch in "abcx\n":
            self.assertIn(ch, alphabet)
        # 可打印 ASCII 也应在字母表中，以支持 [^...] / . 的“其他字符”
        self.assertIn("@", alphabet)


if __name__ == "__main__":
    unittest.main()
