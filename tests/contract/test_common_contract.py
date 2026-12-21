"""公共错误、序列化与四元式的契约测试（契约 3.3、3.4、3.5 节）。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from common.ast import Program, walk  # noqa: E402
from common.errors import (  # noqa: E402
    CompilerError,
    ErrorRecord,
    IRError,
    LexError,
    ParseError,
    RuntimeIRError,
)
from common.instruction import Instruction  # noqa: E402
from common.serialize import (  # noqa: E402
    ast_to_dot,
    read_ast,
    read_tokens,
    write_text,
)
from common.token import Token  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "demo"


class ErrorContractTest(unittest.TestCase):
    def test_error_record_format_and_dict(self) -> None:
        record = ErrorRecord(
            stage="parser",
            message="期望 ;，实际 EOF",
            line=2,
            column=5,
            lexeme=";",
            token_type="SEMI",
        )
        self.assertEqual(record.format(), "语法错误 [2:5]：期望 ;，实际 EOF")
        self.assertEqual(
            set(record.to_dict()),
            {"stage", "message", "line", "column", "lexeme", "token_type"},
        )
        missing_position = ErrorRecord(stage="lexer", message="无法识别的字符 '@'")
        self.assertEqual(missing_position.format(), "词法错误 [-:-]：无法识别的字符 '@'")

    def test_stage_subclasses(self) -> None:
        expected = [
            (LexError, "lexer", "词法"),
            (ParseError, "parser", "语法"),
            (IRError, "irgen", "中间代码"),
            (RuntimeIRError, "runtime", "运行时"),
        ]
        for error_class, stage, stage_text in expected:
            error = error_class("出错了", line=2, column=3)
            self.assertIsInstance(error, CompilerError)
            self.assertEqual(error.record.stage, stage)
            self.assertEqual(error.format(), f"{stage_text}错误 [2:3]：出错了")
            self.assertEqual(error.to_dict()["stage"], stage)

    def test_parse_error_dict_has_six_keys(self) -> None:
        error = ParseError("期望 ;", line=1, column=9, lexeme=";", token_type="SEMI")
        self.assertEqual(
            error.to_dict(),
            {
                "stage": "parser",
                "message": "期望 ;",
                "line": 1,
                "column": 9,
                "lexeme": ";",
                "token_type": "SEMI",
            },
        )


class SerializeContractTest(unittest.TestCase):
    def test_read_tokens_fixture(self) -> None:
        tokens = read_tokens(FIXTURES / "tokens.json")
        self.assertTrue(all(isinstance(token, Token) for token in tokens))
        self.assertEqual(tokens[-1].type, "EOF")
        self.assertIsNone(tokens[-1].value)
        self.assertEqual(len({token.type for token in tokens}) > 1, True)

    def test_read_ast_fixture(self) -> None:
        ast = read_ast(FIXTURES / "ast.json")
        self.assertIsInstance(ast, Program)
        self.assertEqual(len(ast.statements), 3)

    def test_ast_dot_node_count_matches_walk(self) -> None:
        ast = read_ast(FIXTURES / "ast.json")
        dot = ast_to_dot(ast)
        node_lines = [
            line
            for line in dot.splitlines()
            if "[label=" in line and "->" not in line
        ]
        self.assertEqual(len(node_lines), len(list(walk(ast))))
        self.assertEqual(dot, ast_to_dot(ast))

    def test_instruction_format(self) -> None:
        cases = [
            (Instruction("=", "x", "1"), "x = 1"),
            (Instruction("<", "%t0", "x", "10"), "%t0 = x < 10"),
            (Instruction("read", "x"), "read x"),
            (Instruction("write", None, "x"), "write x"),
            (Instruction("label", None, "L0"), "L0:"),
            (Instruction("goto", None, "L0"), "goto L0"),
            (Instruction("ifFalse", None, "%t0", "L1"), "ifFalse %t0 goto L1"),
        ]
        for instruction, expected in cases:
            self.assertEqual(instruction.format(), expected)
        self.assertEqual(
            set(cases[0][0].to_dict()),
            {"op", "result", "arg1", "arg2"},
        )


class TokenJsonValidationTest(unittest.TestCase):
    def _read_single(self, token_type: str, value: object) -> list[Token]:
        item = {
            "type": token_type,
            "value": value,
            "line": 1,
            "column": 1,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tokens.json"
            write_text(json.dumps([item], ensure_ascii=False), path)
            return read_tokens(path)

    def test_trailing_newline_and_invalid_lexemes_are_rejected(self) -> None:
        cases = [
            ("IDENT", "x\n"),
            ("IDENT", "x y"),
            ("IDENT", "1abc"),
            ("IDENT", ""),
            ("NUMBER", "1 "),
            ("NUMBER", "1\n"),
            ("NUMBER", ""),
        ]
        for token_type, value in cases:
            with self.subTest(token_type=token_type, value=value):
                with self.assertRaises(ValueError):
                    self._read_single(token_type, value)

    def test_valid_ident_and_number_are_accepted(self) -> None:
        self.assertEqual(self._read_single("IDENT", "x_1")[0].value, "x_1")
        self.assertEqual(self._read_single("NUMBER", "007")[0].value, "007")


if __name__ == "__main__":
    unittest.main()
