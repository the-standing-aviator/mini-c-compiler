"""词法阶段的接口契约测试。

对应 docs/interface_contract.md v0.3 §3.4、§4。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from common.token import TOKEN_TYPES, Token  # noqa: E402
from common.errors import LexError as CommonLexError  # noqa: E402
from lexer import LexError, Lexer, build_lexer  # noqa: E402

RULES = ROOT / "rules" / "lex_rules.txt"


class LexerContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lexer = build_lexer(RULES)

    def test_build_lexer_returns_lexer(self) -> None:
        self.assertIsInstance(self.lexer, Lexer)

    def test_token_stream_ends_with_eof(self) -> None:
        tokens = self.lexer.tokenize("int x = 1;")
        self.assertTrue(tokens)
        self.assertEqual(tokens[-1].type, "EOF")
        self.assertIsNone(tokens[-1].value)

    def test_empty_input_only_eof(self) -> None:
        tokens = self.lexer.tokenize("")
        self.assertEqual(len(tokens), 1)
        self.assertEqual(tokens[0].type, "EOF")

    def test_types_and_positions_are_valid(self) -> None:
        source = (
            "int x = 1;\n"
            "while (x < 10) { x = x + 1; }\n"
            "if (x == 10) write(x); else write(0);\n"
            "read(x);\n"
        )
        tokens = self.lexer.tokenize(source)
        self.assertTrue(tokens)
        self.assertTrue(tokens[-1].type == "EOF")

        previous = (0, 0)
        for token in tokens:
            self.assertIsInstance(token, Token)
            self.assertIn(token.type, TOKEN_TYPES)
            self.assertGreaterEqual(token.line, 1)
            self.assertGreaterEqual(token.column, 1)
            self.assertTrue(
                (token.line, token.column) > previous,
                msg=f"位置未递增：{token}",
            )
            previous = (token.line, token.column)

    def test_recognized_token_values(self) -> None:
        tokens = self.lexer.tokenize("int x;")
        self.assertEqual(
            [(t.type, t.value) for t in tokens],
            [
                ("KW_INT", "int"),
                ("IDENT", "x"),
                ("SEMI", ";"),
                ("EOF", None),
            ],
        )
        for token in tokens:
            self.assertEqual(
                set(token.to_dict()),
                {"type", "value", "line", "column"},
            )

    def test_lex_error_fields(self) -> None:
        with self.assertRaises(LexError) as ctx:
            self.lexer.tokenize("int x;\n  @")
        error = ctx.exception
        self.assertEqual(error.stage, "lexer")
        self.assertEqual(error.line, 2)
        self.assertEqual(error.column, 3)
        self.assertEqual(error.lexeme, "@")
        self.assertEqual(error.record.stage, "lexer")
        self.assertIsNone(error.token_type)
        self.assertIn("词法错误 [2:3]", str(error))
        self.assertEqual(error.format(), str(error))
        self.assertEqual(
            set(error.to_dict()),
            {"stage", "message", "line", "column", "lexeme", "token_type"},
        )

    def test_error_record_format_and_stage_text(self) -> None:
        err = LexError("无法识别的字符 '@'", 2, 5, lexeme="@")
        self.assertEqual(str(err), "词法错误 [2:5]：无法识别的字符 '@'")
        self.assertEqual(err.format(), str(err))
        self.assertEqual(
            err.record.to_dict(),
            {
                "stage": "lexer",
                "message": "无法识别的字符 '@'",
                "line": 2,
                "column": 5,
                "lexeme": "@",
                "token_type": None,
            },
        )
        self.assertEqual(str(LexError("无位置错误")), "词法错误 [-:-]：无位置错误")
        self.assertIs(LexError, CommonLexError)


if __name__ == "__main__":
    unittest.main()
