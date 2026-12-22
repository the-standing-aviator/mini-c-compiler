"""用手工构造的 Token 流自测语法分析器。

运行方式（``mini-c-compiler/`` 目录下）::

    python -m unittest discover -s tests/parse_test -v

覆盖点：

1. 契约 §9 联调程序的精简版 → AST 逐字段对齐（含 line/column）；
2. 运算符优先级与左结合；
3. ``else`` 就近匹配（悬空 else）；
4. 语法错误的行/列定位与提示文本；
5. ``a < b < c`` 这类连续比较被拒绝，关系运算可用于普通表达式；
6. 空程序、缺失 EOF / 提前 EOF / 多余 EOF、逗号等边界。
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
for path in (str(SRC), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

from common.ast import BinaryOp, Number  # noqa: E402
from common.serialize import read_ast, read_tokens  # noqa: E402
from parser import ParseError, build_parser  # noqa: E402
from mini_c_tokens import check_stream, eof, t  # noqa: E402

GRAMMAR_PATH = HERE.parents[1] / "rules" / "grammar.txt"


# 契约 §9 的精简版，省略末尾的 write(x)。完整样例另用 demo 文件验证。
#   int x = 1;
#   while (x < 10) {
#       x = x + 1;
#   }
SHORT_EXAMPLE_TOKENS = check_stream(
    [
        t("KW_INT", "int", 1, 1),
        t("IDENT", "x", 1, 5),
        t("OP_ASSIGN", "=", 1, 7),
        t("NUMBER", "1", 1, 9),
        t("SEMI", ";", 1, 10),
        t("KW_WHILE", "while", 2, 1),
        t("LPAREN", "(", 2, 7),
        t("IDENT", "x", 2, 8),
        t("OP_LT", "<", 2, 10),
        t("NUMBER", "10", 2, 12),
        t("RPAREN", ")", 2, 14),
        t("LBRACE", "{", 2, 16),
        t("IDENT", "x", 3, 5),
        t("OP_ASSIGN", "=", 3, 7),
        t("IDENT", "x", 3, 9),
        t("OP_PLUS", "+", 3, 11),
        t("NUMBER", "1", 3, 13),
        t("SEMI", ";", 3, 14),
        t("RBRACE", "}", 4, 1),
        eof(5, 1),
    ]
)


class ParserManualTokenTest(unittest.TestCase):
    """不依赖词法分析器的 parser 自测。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.parser = build_parser(GRAMMAR_PATH)

    # -- 主干：精简样例与预期 AST 对照 --------------------------------------

    def test_short_example_matches_expected_ast(self) -> None:
        ast = self.parser.parse(SHORT_EXAMPLE_TOKENS)
        self.assertEqual(ast.to_dict(), SHORT_EXAMPLE_AST)

    def test_short_example_survives_json_round_trip(self) -> None:
        ast = self.parser.parse(SHORT_EXAMPLE_TOKENS)
        text = json.dumps(ast.to_dict(), ensure_ascii=False, indent=2)
        self.assertEqual(json.loads(text), SHORT_EXAMPLE_AST)

    # -- 表达式：优先级与结合性 -----------------------------------------

    def test_multiplication_binds_tighter_than_addition(self) -> None:
        # x = 1 + 2 * 3;  →  x = (1 + (2 * 3))
        ast = self.parser.parse(
            check_stream(
                [
                    t("IDENT", "x", 1, 1),
                    t("OP_ASSIGN", "=", 1, 3),
                    t("NUMBER", "1", 1, 5),
                    t("OP_PLUS", "+", 1, 7),
                    t("NUMBER", "2", 1, 9),
                    t("OP_MUL", "*", 1, 11),
                    t("NUMBER", "3", 1, 13),
                    t("SEMI", ";", 1, 14),
                    eof(1, 15),
                ]
            )
        )
        value = ast.statements[0].value
        self.assertIsInstance(value, BinaryOp)
        self.assertEqual(value.op, "+")
        self.assertEqual(value.left, Number(value=1, line=1, column=5))
        self.assertIsInstance(value.right, BinaryOp)
        self.assertEqual(value.right.op, "*")

    def test_subtraction_is_left_associative(self) -> None:
        # x = 1 - 2 - 3;  →  ((1 - 2) - 3)
        ast = self.parser.parse(
            check_stream(
                [
                    t("IDENT", "x", 1, 1),
                    t("OP_ASSIGN", "=", 1, 3),
                    t("NUMBER", "1", 1, 5),
                    t("OP_MINUS", "-", 1, 7),
                    t("NUMBER", "2", 1, 9),
                    t("OP_MINUS", "-", 1, 11),
                    t("NUMBER", "3", 1, 13),
                    t("SEMI", ";", 1, 14),
                    eof(1, 15),
                ]
            )
        )
        value = ast.statements[0].value
        self.assertEqual(value.op, "-")
        self.assertIsInstance(value.left, BinaryOp)
        self.assertEqual(value.left.op, "-")
        self.assertEqual(value.left.left, Number(value=1, line=1, column=5))

    def test_parentheses_override_precedence(self) -> None:
        # x = (1 + 2) * 3;  →  ((1 + 2) * 3)，括号不建节点（契约 §5）
        ast = self.parser.parse(
            check_stream(
                [
                    t("IDENT", "x", 1, 1),
                    t("OP_ASSIGN", "=", 1, 3),
                    t("LPAREN", "(", 1, 5),
                    t("NUMBER", "1", 1, 6),
                    t("OP_PLUS", "+", 1, 8),
                    t("NUMBER", "2", 1, 10),
                    t("RPAREN", ")", 1, 11),
                    t("OP_MUL", "*", 1, 13),
                    t("NUMBER", "3", 1, 15),
                    t("SEMI", ";", 1, 16),
                    eof(1, 17),
                ]
            )
        )
        value = ast.statements[0].value
        self.assertEqual(value.op, "*")
        self.assertIsInstance(value.left, BinaryOp)
        self.assertEqual(value.left.op, "+")

    # -- 语句 -----------------------------------------------------------

    def test_dangling_else_binds_to_nearest_if(self) -> None:
        # if (a) if (b) x = 1; else x = 2;
        ast = self.parser.parse(
            check_stream(
                [
                    t("KW_IF", "if", 1, 1),
                    t("LPAREN", "(", 1, 4),
                    t("IDENT", "a", 1, 5),
                    t("RPAREN", ")", 1, 6),
                    t("KW_IF", "if", 1, 8),
                    t("LPAREN", "(", 1, 11),
                    t("IDENT", "b", 1, 12),
                    t("RPAREN", ")", 1, 13),
                    t("IDENT", "x", 1, 15),
                    t("OP_ASSIGN", "=", 1, 17),
                    t("NUMBER", "1", 1, 19),
                    t("SEMI", ";", 1, 20),
                    t("KW_ELSE", "else", 1, 22),
                    t("IDENT", "x", 1, 27),
                    t("OP_ASSIGN", "=", 1, 29),
                    t("NUMBER", "2", 1, 31),
                    t("SEMI", ";", 1, 32),
                    eof(1, 33),
                ]
            )
        )
        outer = ast.statements[0]
        self.assertEqual(outer.kind, "If")
        self.assertIsNone(outer.else_branch, "外层 if 不应拿到 else")
        inner = outer.then_branch
        self.assertEqual(inner.kind, "If")
        self.assertIsNotNone(inner.else_branch, "else 应绑定到最近的 if")
        self.assertEqual(inner.else_branch.name, "x")

    def test_empty_program_yields_empty_program_node(self) -> None:
        ast = self.parser.parse(check_stream([eof(1, 1)]))
        self.assertEqual(ast.kind, "Program")
        self.assertEqual(ast.statements, [])
        self.assertEqual((ast.line, ast.column), (1, 1))

    def test_read_and_write(self) -> None:
        ast = self.parser.parse(
            check_stream(
                [
                    t("KW_READ", "read", 1, 1),
                    t("LPAREN", "(", 1, 5),
                    t("IDENT", "x", 1, 6),
                    t("RPAREN", ")", 1, 7),
                    t("SEMI", ";", 1, 8),
                    t("KW_WRITE", "write", 2, 1),
                    t("LPAREN", "(", 2, 6),
                    t("IDENT", "x", 2, 7),
                    t("RPAREN", ")", 2, 8),
                    t("SEMI", ";", 2, 9),
                    eof(3, 1),
                ]
            )
        )
        self.assertEqual([node.kind for node in ast.statements], ["Read", "Write"])
        self.assertEqual(ast.statements[0].name, "x")
        self.assertEqual(ast.statements[1].value.kind, "Identifier")

    # -- 错误处理 -------------------------------------------------------

    def test_missing_expression_reports_token_position(self) -> None:
        # int x = ;
        tokens = check_stream(
            [
                t("KW_INT", "int", 1, 1),
                t("IDENT", "x", 1, 5),
                t("OP_ASSIGN", "=", 1, 7),
                t("SEMI", ";", 1, 9),
                eof(1, 10),
            ]
        )
        with self.assertRaises(ParseError) as caught:
            self.parser.parse(tokens)
        error = caught.exception
        self.assertEqual((error.line, error.column), (1, 9))
        self.assertIn("期望", error.message)
        self.assertIn("实际", error.message)
        self.assertTrue(str(error).startswith("语法错误 [1:9]："))

    def test_chained_comparison_is_rejected(self) -> None:
        # if (a < b < c) x = 1;  ← README 明确不支持连续比较，第二个 '<' 应报错
        tokens = check_stream(
            [
                t("KW_IF", "if", 1, 1),
                t("LPAREN", "(", 1, 4),
                t("IDENT", "a", 1, 5),
                t("OP_LT", "<", 1, 7),
                t("IDENT", "b", 1, 9),
                t("OP_LT", "<", 1, 11),
                t("IDENT", "c", 1, 13),
                t("RPAREN", ")", 1, 14),
                t("IDENT", "x", 1, 16),
                t("OP_ASSIGN", "=", 1, 18),
                t("NUMBER", "1", 1, 20),
                t("SEMI", ";", 1, 21),
                eof(1, 22),
            ]
        )
        with self.assertRaises(ParseError) as caught:
            self.parser.parse(tokens)
        self.assertEqual((caught.exception.line, caught.exception.column), (1, 11))

    def test_relational_operator_is_part_of_expression(self) -> None:
        # v0.3 的任务书文法允许关系运算出现在普通表达式里。
        tokens = check_stream(
            [
                t("IDENT", "x", 1, 1),
                t("OP_ASSIGN", "=", 1, 3),
                t("IDENT", "a", 1, 5),
                t("OP_LT", "<", 1, 7),
                t("IDENT", "b", 1, 9),
                t("SEMI", ";", 1, 10),
                eof(1, 11),
            ]
        )
        ast = self.parser.parse(tokens)
        value = ast.statements[0].value
        self.assertIsInstance(value, BinaryOp)
        self.assertEqual(value.op, "<")

    def test_missing_eof_is_reported(self) -> None:
        tokens = [
            t("KW_INT", "int", 1, 1),
            t("IDENT", "x", 1, 5),
            t("SEMI", ";", 1, 6),
        ]
        with self.assertRaises(ParseError) as caught:
            self.parser.parse(tokens)
        self.assertIn("EOF", caught.exception.message)
        self.assertIsNone(caught.exception.line)
        self.assertIsNone(caught.exception.column)

    def test_stream_validation_precedes_table_lookup(self) -> None:
        with self.assertRaises(ParseError) as caught:
            self.parser.parse([t("COMMA", ",", 1, 1)])
        self.assertIn("缺少 EOF", caught.exception.message)
        self.assertIn("期望", caught.exception.message)

    def test_early_and_extra_eof_are_reported(self) -> None:
        early = [
            t("KW_INT", "int", 1, 1),
            t("IDENT", "x", 1, 5),
            eof(1, 6),
            t("SEMI", ";", 1, 7),
        ]
        with self.assertRaises(ParseError) as caught:
            self.parser.parse(early)
        self.assertEqual((caught.exception.line, caught.exception.column), (1, 6))

        extra = check_stream(
            [
                t("KW_INT", "int", 1, 1),
                t("IDENT", "x", 1, 5),
                t("SEMI", ";", 1, 6),
                eof(1, 7),
            ]
        ) + [eof(1, 8)]
        with self.assertRaises(ParseError) as caught:
            self.parser.parse(extra)
        self.assertEqual((caught.exception.line, caught.exception.column), (1, 8))

    def test_comma_is_rejected_by_grammar(self) -> None:
        tokens = check_stream(
            [
                t("KW_INT", "int", 1, 1),
                t("IDENT", "x", 1, 5),
                t("COMMA", ",", 1, 6),
                t("IDENT", "y", 1, 7),
                t("SEMI", ";", 1, 8),
                eof(1, 9),
            ]
        )
        with self.assertRaises(ParseError) as caught:
            self.parser.parse(tokens)
        self.assertEqual((caught.exception.line, caught.exception.column), (1, 6))
        self.assertIn("COMMA", caught.exception.message)

    def test_error_record_has_contract_keys(self) -> None:
        tokens = check_stream(
            [
                t("KW_INT", "int", 1, 1),
                t("IDENT", "x", 1, 5),
                t("OP_ASSIGN", "=", 1, 7),
                t("SEMI", ";", 1, 9),
                eof(1, 10),
            ]
        )
        with self.assertRaises(ParseError) as caught:
            self.parser.parse(tokens)
        error = caught.exception
        self.assertEqual(
            set(error.to_dict().keys()),
            {"stage", "message", "line", "column", "lexeme", "token_type"},
        )
        self.assertEqual(error.to_dict()["stage"], "parser")

    def test_unbalance_brace_is_reported(self) -> None:
        tokens = check_stream(
            [
                t("LBRACE", "{", 1, 1),
                t("IDENT", "x", 1, 3),
                t("OP_ASSIGN", "=", 1, 5),
                t("NUMBER", "1", 1, 7),
                t("SEMI", ";", 1, 8),
                eof(1, 9),
            ]
        )
        with self.assertRaises(ParseError) as caught:
            self.parser.parse(tokens)
        self.assertEqual((caught.exception.line, caught.exception.column), (1, 9))

    def test_demo_fixture_matches_expected_ast(self) -> None:
        fixtures = HERE.parents[1] / "tests" / "contract" / "fixtures" / "demo"
        ast = self.parser.parse(read_tokens(fixtures / "tokens.json"))
        expected = read_ast(fixtures / "ast.json")
        self.assertEqual(ast.to_dict(), expected.to_dict())


# 精简样例的预期 AST。按契约 §5，Block 取左花括号的位置（第 2 行第 16 列）。
SHORT_EXAMPLE_AST = {
    "kind": "Program",
    "line": 1,
    "column": 1,
    "statements": [
        {
            "kind": "VarDecl",
            "line": 1,
            "column": 1,
            "name": "x",
            "init": {"kind": "Number", "line": 1, "column": 9, "value": 1},
        },
        {
            "kind": "While",
            "line": 2,
            "column": 1,
            "condition": {
                "kind": "BinaryOp",
                "line": 2,
                "column": 8,
                "op": "<",
                "left": {"kind": "Identifier", "line": 2, "column": 8, "name": "x"},
                "right": {"kind": "Number", "line": 2, "column": 12, "value": 10},
            },
            "body": {
                "kind": "Block",
                "line": 2,
                "column": 16,
                "statements": [
                    {
                        "kind": "Assign",
                        "line": 3,
                        "column": 5,
                        "name": "x",
                        "value": {
                            "kind": "BinaryOp",
                            "line": 3,
                            "column": 9,
                            "op": "+",
                            "left": {
                                "kind": "Identifier",
                                "line": 3,
                                "column": 9,
                                "name": "x",
                            },
                            "right": {
                                "kind": "Number",
                                "line": 3,
                                "column": 13,
                                "value": 1,
                            },
                        },
                    }
                ],
            },
        },
    ],
}


if __name__ == "__main__":
    unittest.main()
