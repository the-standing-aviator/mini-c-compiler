"""Token 数据结构的契约测试。

验证 ``src/common/token.py`` 符合 docs/interface_contract.md v0.3 §3.1、§4：
- Token 为 frozen dataclass，字段为 type / value / line / column；
- ``to_dict()`` 输出契约约定的四个键；
- 导出的 Token 类型常量与契约 §4 表格逐项一致；
- TOKEN_LEXEMES、KEYWORDS 查找表符合契约。

运行方式（项目根目录）::

    python -m unittest discover -s tests/contract -v
"""

from __future__ import annotations

import json
import sys
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

# 与 run_all.py 保持一致：把 src/ 加入模块搜索路径
SRC = Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(SRC))

from common.token import (  # noqa: E402
    KEYWORDS,
    TOKEN_LEXEMES,
    TOKEN_TYPES,
    Token,
)


# 契约 3.3 节「Token 类型表」列出的全部类型，逐字抄录用于比对
CONTRACT_TOKEN_TYPES = {
    # 关键字
    "KW_INT",
    "KW_IF",
    "KW_ELSE",
    "KW_WHILE",
    "KW_READ",
    "KW_WRITE",
    # 标识符
    "IDENT",
    # 整数常量
    "NUMBER",
    # 算术运算符
    "OP_PLUS",
    "OP_MINUS",
    "OP_MUL",
    "OP_DIV",
    # 关系运算符
    "OP_LT",
    "OP_GT",
    "OP_EQ",
    "OP_NE",
    "OP_LE",
    "OP_GE",
    # 赋值运算符
    "OP_ASSIGN",
    # 分隔符
    "SEMI",
    "COMMA",
    "LPAREN",
    "RPAREN",
    "LBRACE",
    "RBRACE",
    # 结束符
    "EOF",
}


class TokenContractTest(unittest.TestCase):
    """Token 结构与契约 §3.1 的一致性。"""

    def test_fields(self) -> None:
        """字段顺序与名称必须是 type / value / line / column。"""
        self.assertEqual(
            list(Token.__dataclass_fields__), ["type", "value", "line", "column"]
        )

    def test_frozen(self) -> None:
        """契约要求 frozen dataclass，赋值应抛 FrozenInstanceError。"""
        token = Token("IDENT", "x", 1, 1)
        with self.assertRaises(FrozenInstanceError):
            token.type = "KW_INT"  # type: ignore[misc]

    def test_to_dict_keys(self) -> None:
        """to_dict() 必须恰好输出四个键。"""
        token = Token("KW_INT", "int", 1, 1)
        self.assertEqual(token.to_dict(), {
            "type": "KW_INT",
            "value": "int",
            "line": 1,
            "column": 1,
        })

    def test_eof_value_is_none(self) -> None:
        """EOF 的 value 为 None，序列化为 JSON null。"""
        token = Token("EOF", None, 3, 7)
        self.assertIsNone(token.to_dict()["value"])
        payload = json.loads(json.dumps([token.to_dict()], ensure_ascii=False))
        self.assertIsNone(payload[0]["value"])

    def test_equality(self) -> None:
        """值相等的两个 Token 应判定为相等（dataclass 语义）。"""
        self.assertEqual(Token("IDENT", "x", 1, 1), Token("IDENT", "x", 1, 1))

    def test_contract_example_serialization(self) -> None:
        """契约 3.2 节的序列化示例应能原样复现。"""
        tokens = [
            Token("KW_INT", "int", 1, 1),
            Token("IDENT", "x", 1, 5),
            Token("SEMI", ";", 1, 6),
            Token("EOF", None, 1, 7),
        ]
        expected = [
            {"type": "KW_INT", "value": "int", "line": 1, "column": 1},
            {"type": "IDENT", "value": "x", "line": 1, "column": 5},
            {"type": "SEMI", "value": ";", "line": 1, "column": 6},
            {"type": "EOF", "value": None, "line": 1, "column": 7},
        ]
        self.assertEqual([t.to_dict() for t in tokens], expected)


class TokenTypesContractTest(unittest.TestCase):
    """TOKEN_TYPES 集合与契约 §4 的一致性。"""

    def test_count(self) -> None:
        """契约共列出 26 种 Token 类型（含 EOF）。"""
        self.assertEqual(len(CONTRACT_TOKEN_TYPES), 26)
        self.assertEqual(len(TOKEN_TYPES), 26)

    def test_no_missing_types(self) -> None:
        """契约列出的类型必须全部导出。"""
        missing = CONTRACT_TOKEN_TYPES - set(TOKEN_TYPES)
        self.assertFalse(missing, f"缺少 Token 类型: {sorted(missing)}")

    def test_no_extra_types(self) -> None:
        """不得导出契约之外的类型。"""
        extra = set(TOKEN_TYPES) - CONTRACT_TOKEN_TYPES
        self.assertFalse(extra, f"多出契约外的 Token 类型: {sorted(extra)}")

    def test_lexeme_table(self) -> None:
        """TOKEN_LEXEMES 覆盖全部类型，固定词素与契约一致。"""
        self.assertEqual(set(TOKEN_LEXEMES), set(TOKEN_TYPES))
        self.assertEqual(TOKEN_LEXEMES["SEMI"], ";")
        self.assertEqual(TOKEN_LEXEMES["COMMA"], ",")
        self.assertEqual(TOKEN_LEXEMES["OP_EQ"], "==")
        self.assertIsNone(TOKEN_LEXEMES["IDENT"])
        self.assertIsNone(TOKEN_LEXEMES["NUMBER"])
        self.assertIsNone(TOKEN_LEXEMES["EOF"])

    def test_keyword_table(self) -> None:
        """KEYWORDS 是六个关键字词素到 KW_* 类型的映射。"""
        self.assertEqual(
            KEYWORDS,
            {
                "int": "KW_INT",
                "if": "KW_IF",
                "else": "KW_ELSE",
                "while": "KW_WHILE",
                "read": "KW_READ",
                "write": "KW_WRITE",
            },
        )


if __name__ == "__main__":
    unittest.main()
