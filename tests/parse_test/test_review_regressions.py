"""代码评审回归测试：深层 AST、保留结束符与产生式动作一致性。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from common.ast import walk  # noqa: E402
from common.serialize import read_ast, write_ast  # noqa: E402
from common.token import Token  # noqa: E402
from parser import ParseError, build_parser  # noqa: E402
from parser.engine import ParserEngine  # noqa: E402
from parser.grammar import Grammar, Production, parse_grammar  # noqa: E402
from parser.table import build_slr_table  # noqa: E402

GRAMMAR_PATH = HERE.parents[1] / "rules" / "grammar.txt"


def _expression_tokens(terms: int) -> list[Token]:
    tokens = [
        Token("KW_WRITE", "write", 1, 1),
        Token("LPAREN", "(", 1, 6),
    ]
    column = 7
    for index in range(terms):
        tokens.append(Token("NUMBER", "1", 1, column))
        column += 1
        if index < terms - 1:
            tokens.append(Token("OP_PLUS", "+", 1, column))
            column += 1
    tokens.extend(
        [
            Token("RPAREN", ")", 1, column),
            Token("SEMI", ";", 1, column + 1),
            Token("EOF", None, 1, column + 2),
        ]
    )
    return tokens


class GrammarBoundaryTest(unittest.TestCase):
    def test_wrong_start_symbol_rejected_before_building_table(self) -> None:
        text = GRAMMAR_PATH.read_text(encoding="utf-8").replace("%start S", "%start StatementList")
        with tempfile.TemporaryDirectory() as directory:
            grammar = Path(directory) / "grammar.txt"
            grammar.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ParseError, "开始符号"):
                build_parser(grammar)

    def test_decimal_conversion_limit(self) -> None:
        limit = getattr(sys, "get_int_max_str_digits", lambda: 0)()
        if not limit:
            self.skipTest("当前 Python 未限制十进制整数位数")
        tokens = _expression_tokens(1)
        tokens[2] = Token("NUMBER", "9" * (limit + 1), 1, 7)
        with self.assertRaisesRegex(ParseError, "整数字面量过长") as error:
            build_parser(GRAMMAR_PATH).parse(tokens)
        self.assertEqual((error.exception.line, error.exception.column), (1, 7))


class DeepAstRegressionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.parser = build_parser(GRAMMAR_PATH)

    def test_500_term_expression_serializes_and_round_trips(self) -> None:
        ast = self.parser.parse(_expression_tokens(500))
        self.assertEqual(ast.statements[0].kind, "Write")
        self.assertEqual(sum(1 for _ in walk(ast)), 1001)

        payload = ast.to_dict()
        self.assertEqual(payload["statements"][0]["kind"], "Write")
        text = ast.to_json()
        self.assertIn('"kind": "BinaryOp"', text)
        self.assertTrue(text.startswith("{") and text.endswith("}"))

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ast.json"
            write_ast(ast, path)
            self.assertGreater(path.stat().st_size, 0)
            restored = read_ast(path)
        self.assertEqual(restored.kind, "Program")
        self.assertEqual(sum(1 for _ in walk(restored)), 1001)


class GrammarSafetyRegressionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = GRAMMAR_PATH.read_text(encoding="utf-8")

    def test_explicit_eof_and_dollar_in_rhs_are_rejected_with_line(self) -> None:
        source_line = next(
            number
            for number, line in enumerate(self.text.splitlines(), start=1)
            if line.strip() == "S -> Program"
        )
        for suffix in ("EOF", "$"):
            with self.subTest(suffix=suffix):
                changed = self.text.replace(
                    "S -> Program", f"S -> Program {suffix}", 1
                )
                with self.assertRaises(ParseError) as caught:
                    parse_grammar(changed, name="reserved-end.txt")
                self.assertEqual(caught.exception.line, source_line)
                self.assertEqual(caught.exception.lexeme, suffix)
                self.assertIn("保留", caught.exception.message)

    def test_eof_start_symbol_is_rejected(self) -> None:
        with self.assertRaises(ParseError) as caught:
            parse_grammar("%start EOF\nS -> IDENT\n", name="bad-start.txt")
        self.assertEqual(caught.exception.line, 1)
        self.assertIn("保留", caught.exception.message)

    def test_explicit_eof_grammar_file_is_rejected_by_build_parser(self) -> None:
        changed = self.text.replace(
            "S -> Program", "S -> Program EOF", 1
        )
        with tempfile.TemporaryDirectory() as tmp:
            grammar_path = Path(tmp) / "reserved-end.txt"
            grammar_path.write_text(changed, encoding="utf-8")
            with self.assertRaises(ParseError) as caught:
                build_parser(grammar_path)
        self.assertIn("保留", caught.exception.message)
        self.assertIsNotNone(caught.exception.line)

    def test_swapped_production_order_is_rejected(self) -> None:
        swapped = self.text.replace(
            "Factor -> IDENT\nFactor -> NUMBER",
            "Factor -> NUMBER\nFactor -> IDENT",
            1,
        )
        self.assertNotEqual(swapped, self.text)
        with tempfile.TemporaryDirectory() as tmp:
            grammar_path = Path(tmp) / "swapped.txt"
            grammar_path.write_text(swapped, encoding="utf-8")
            with self.assertRaises(ParseError) as caught:
                build_parser(grammar_path)
        message = caught.exception.message
        self.assertIn("语义动作", message)
        self.assertIn("第 35 条产生式", message)
        self.assertIn("Factor -> IDENT", message)


class EngineBoundaryRegressionTest(unittest.TestCase):
    def test_engine_does_not_index_past_token_stream(self) -> None:
        # 绕过 parse_grammar 的保留符校验，直接验证引擎的边界保护。
        grammar = Grammar(
            productions=[Production(index=1, lhs="S", rhs=("IDENT", "$"))],
            start="S",
            nonterminals={"S"},
            terminals={"IDENT", "$"},
        )
        table = build_slr_table(grammar)
        engine = ParserEngine(
            grammar,
            table,
            lambda production: (lambda children, context: None),
        )
        tokens = [
            Token("IDENT", "x", 1, 1),
            Token("EOF", None, 1, 2),
        ]
        with self.assertRaises(ParseError) as caught:
            engine.parse(tokens)
        self.assertIn("Token 流已耗尽", caught.exception.message)


if __name__ == "__main__":
    unittest.main()
