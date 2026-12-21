"""词法分析器（Lexer）的端到端测试。

覆盖 v0.3 契约 §4 的接口与行为：Token 流、EOF、位置信息、
最长匹配、关键字优先、COMMA、无源注释以及错误处理。
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from common.token import Token  # noqa: E402
from lexer import LexError, build_lexer  # noqa: E402

RULES = ROOT / "rules" / "lex_rules.txt"


class LexerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lexer = build_lexer(RULES)

    def tokenize(self, source: str) -> list[Token]:
        return self.lexer.tokenize(source)

    def pairs(self, source: str) -> list[tuple[str, str | None]]:
        return [(t.type, t.value) for t in self.tokenize(source)]

    # -- 基本契约 ---------------------------------------------------------

    def test_empty_input(self) -> None:
        tokens = self.tokenize("")
        self.assertEqual(len(tokens), 1)
        self.assertEqual(tokens[0].type, "EOF")
        self.assertIsNone(tokens[0].value)
        self.assertEqual((tokens[0].line, tokens[0].column), (1, 1))
        self.assertIsInstance(tokens[0], Token)

    def test_contract_example_positions(self) -> None:
        tokens = self.tokenize("int x;")
        self.assertEqual(
            [(t.type, t.value, t.line, t.column) for t in tokens],
            [
                ("KW_INT", "int", 1, 1),
                ("IDENT", "x", 1, 5),
                ("SEMI", ";", 1, 6),
                ("EOF", None, 1, 7),
            ],
        )

    def test_token_stream_ends_with_eof(self) -> None:
        for source in ["", "x", "int x;", "x\r\n", "/* not a comment"]:
            with self.subTest(source=source):
                tokens = self.tokenize(source)
                self.assertTrue(tokens)
                self.assertEqual(tokens[-1].type, "EOF")
                self.assertEqual(sum(1 for t in tokens if t.type == "EOF"), 1)

    def test_all_token_types_are_reachable(self) -> None:
        source = (
            "int if else while read write x 0 "
            "+ - * / < > == != <= >= = ; , ( ) { }"
        )
        tokens = self.tokenize(source)
        self.assertEqual(
            [t.type for t in tokens],
            [
                "KW_INT",
                "KW_IF",
                "KW_ELSE",
                "KW_WHILE",
                "KW_READ",
                "KW_WRITE",
                "IDENT",
                "NUMBER",
                "OP_PLUS",
                "OP_MINUS",
                "OP_MUL",
                "OP_DIV",
                "OP_LT",
                "OP_GT",
                "OP_EQ",
                "OP_NE",
                "OP_LE",
                "OP_GE",
                "OP_ASSIGN",
                "SEMI",
                "COMMA",
                "LPAREN",
                "RPAREN",
                "LBRACE",
                "RBRACE",
                "EOF",
            ],
        )

    def test_demo_fixture_matches_expected_token_stream(self) -> None:
        fixture = ROOT / "tests" / "contract" / "fixtures" / "demo"
        source = (fixture / "source.minic").read_text(encoding="utf-8")
        expected = json.loads(
            (fixture / "tokens.json").read_text(encoding="utf-8")
        )
        actual = [token.to_dict() for token in self.tokenize(source)]
        self.assertEqual(actual, expected)

    def test_source_name_argument(self) -> None:
        tokens = self.lexer.tokenize("int x;", source_name="demo.minic")
        self.assertEqual(tokens[-1].type, "EOF")

    # -- 最长匹配与优先级 -------------------------------------------------

    def test_keyword_vs_identifier(self) -> None:
        source = "int intx if ifx else elseif while whiley read reading write write1"
        self.assertEqual(
            self.pairs(source),
            [
                ("KW_INT", "int"),
                ("IDENT", "intx"),
                ("KW_IF", "if"),
                ("IDENT", "ifx"),
                ("KW_ELSE", "else"),
                ("IDENT", "elseif"),
                ("KW_WHILE", "while"),
                ("IDENT", "whiley"),
                ("KW_READ", "read"),
                ("IDENT", "reading"),
                ("KW_WRITE", "write"),
                ("IDENT", "write1"),
                ("EOF", None),
            ],
        )

    def test_keywords_are_case_sensitive(self) -> None:
        self.assertEqual(
            self.pairs("Int INT If"),
            [("IDENT", "Int"), ("IDENT", "INT"), ("IDENT", "If"), ("EOF", None)],
        )

    def test_longest_match_for_operators(self) -> None:
        source = "a=b==c!=d<=e>=f<g>h"
        self.assertEqual(
            self.pairs(source),
            [
                ("IDENT", "a"),
                ("OP_ASSIGN", "="),
                ("IDENT", "b"),
                ("OP_EQ", "=="),
                ("IDENT", "c"),
                ("OP_NE", "!="),
                ("IDENT", "d"),
                ("OP_LE", "<="),
                ("IDENT", "e"),
                ("OP_GE", ">="),
                ("IDENT", "f"),
                ("OP_LT", "<"),
                ("IDENT", "g"),
                ("OP_GT", ">"),
                ("IDENT", "h"),
                ("EOF", None),
            ],
        )

    def test_number_keeps_raw_lexeme(self) -> None:
        self.assertEqual(
            self.pairs("007 0 123"),
            [
                ("NUMBER", "007"),
                ("NUMBER", "0"),
                ("NUMBER", "123"),
                ("EOF", None),
            ],
        )

    def test_comma_is_recognized(self) -> None:
        self.assertEqual(
            self.pairs("int x,y;"),
            [
                ("KW_INT", "int"),
                ("IDENT", "x"),
                ("COMMA", ","),
                ("IDENT", "y"),
                ("SEMI", ";"),
                ("EOF", None),
            ],
        )

    # -- 无源注释：/ 是除号 ----------------------------------------------

    def test_source_does_not_support_line_comments(self) -> None:
        self.assertEqual(
            self.pairs("a // b"),
            [
                ("IDENT", "a"),
                ("OP_DIV", "/"),
                ("OP_DIV", "/"),
                ("IDENT", "b"),
                ("EOF", None),
            ],
        )

    def test_source_does_not_support_block_comments(self) -> None:
        self.assertEqual(
            self.pairs("a /* b */ c"),
            [
                ("IDENT", "a"),
                ("OP_DIV", "/"),
                ("OP_MUL", "*"),
                ("IDENT", "b"),
                ("OP_MUL", "*"),
                ("OP_DIV", "/"),
                ("IDENT", "c"),
                ("EOF", None),
            ],
        )

    def test_division_is_operator(self) -> None:
        self.assertEqual(
            self.pairs("a / b"),
            [
                ("IDENT", "a"),
                ("OP_DIV", "/"),
                ("IDENT", "b"),
                ("EOF", None),
            ],
        )

    # -- 空白与位置 -------------------------------------------------------

    def test_whitespace_and_blank_lines(self) -> None:
        tokens = self.tokenize("int x;   \n\n  x")
        self.assertEqual(
            [(t.type, t.value, t.line, t.column) for t in tokens],
            [
                ("KW_INT", "int", 1, 1),
                ("IDENT", "x", 1, 5),
                ("SEMI", ";", 1, 6),
                ("IDENT", "x", 3, 3),
                ("EOF", None, 3, 4),
            ],
        )

    def test_crlf_line_endings(self) -> None:
        tokens = self.tokenize("int x;\r\nint y;")
        self.assertEqual(
            [(t.type, t.value, t.line, t.column) for t in tokens],
            [
                ("KW_INT", "int", 1, 1),
                ("IDENT", "x", 1, 5),
                ("SEMI", ";", 1, 6),
                ("KW_INT", "int", 2, 1),
                ("IDENT", "y", 2, 5),
                ("SEMI", ";", 2, 6),
                ("EOF", None, 2, 7),
            ],
        )

    def test_cr_only_line_endings(self) -> None:
        tokens = self.tokenize("int x;\rint y;")
        self.assertEqual(
            [(t.type, t.value, t.line, t.column) for t in tokens],
            [
                ("KW_INT", "int", 1, 1),
                ("IDENT", "x", 1, 5),
                ("SEMI", ";", 1, 6),
                ("KW_INT", "int", 2, 1),
                ("IDENT", "y", 2, 5),
                ("SEMI", ";", 2, 6),
                ("EOF", None, 2, 7),
            ],
        )

    def test_eof_after_trailing_newlines(self) -> None:
        for source, expected in [
            ("x\n", (2, 1)),
            ("x\r\n", (2, 1)),
            ("x\r", (2, 1)),
            ("x\t", (1, 3)),
        ]:
            with self.subTest(source=repr(source)):
                tokens = self.tokenize(source)
                self.assertEqual(
                    (tokens[-1].line, tokens[-1].column), expected
                )

    def test_tab_is_one_column(self) -> None:
        tokens = self.tokenize("a\tb")
        self.assertEqual(
            [(t.type, t.value, t.line, t.column) for t in tokens],
            [
                ("IDENT", "a", 1, 1),
                ("IDENT", "b", 1, 3),
                ("EOF", None, 1, 4),
            ],
        )

    # -- 错误处理 ---------------------------------------------------------

    def test_unrecognized_character(self) -> None:
        with self.assertRaises(LexError) as ctx:
            self.tokenize("int x;\n  @")
        error = ctx.exception
        self.assertEqual((error.line, error.column), (2, 3))
        self.assertEqual(error.lexeme, "@")
        self.assertIn("无法识别的字符", str(error))
        self.assertIn("词法错误 [2:3]", str(error))

    def test_tokens_before_error_are_not_returned(self) -> None:
        # 契约采用「首错即停」：错误以异常形式抛出；正常 token 不会被返回
        with self.assertRaises(LexError):
            self.tokenize("int @")
        self.assertEqual(
            self.pairs("int x;"),
            [
                ("KW_INT", "int"),
                ("IDENT", "x"),
                ("SEMI", ";"),
                ("EOF", None),
            ],
        )


if __name__ == "__main__":
    unittest.main()
