"""AST 节点结构的契约测试。

验证 ``src/common/ast.py`` 符合 ``docs/interface_contract.md`` 第 4.2、4.3 节：

- 节点类型集合与契约表格逐项一致；
- 每个节点都是 dataclass，带 ``line``、``column``；
- ``to_dict()`` 输出 ``kind, line, column`` 加专有字段，键顺序与契约示例一致；
- ``BinaryOp.op`` 只接受契约列出的运算符。

运行方式（``mini-c-compiler/`` 目录下）::

    python -m unittest discover -s tests/contract -v
"""

from __future__ import annotations

import json
import sys
import unittest
from dataclasses import fields, is_dataclass
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from common import ast as ast_module  # noqa: E402
from common.ast import (  # noqa: E402
    AST_NODE_KINDS,
    Assign,
    BinaryOp,
    Block,
    Identifier,
    If,
    Number,
    Program,
    Read,
    VarDecl,
    While,
    Write,
)


# 契约 4.3 节「节点类型定义」表格，逐字抄录用于比对
CONTRACT_NODE_FIELDS = {
    "Program": ["statements"],
    "Block": ["statements"],
    "VarDecl": ["name", "init"],
    "Assign": ["name", "value"],
    "If": ["condition", "then_branch", "else_branch"],
    "While": ["condition", "body"],
    "Read": ["name"],
    "Write": ["value"],
    "BinaryOp": ["op", "left", "right"],
    "Identifier": ["name"],
    "Number": ["value"],
}


class ASTNodeContractTest(unittest.TestCase):
    """节点类型与字段名必须与契约 4.3 节完全一致。"""

    def test_kind_set_matches_contract(self) -> None:
        self.assertEqual(AST_NODE_KINDS, set(CONTRACT_NODE_FIELDS))

    def test_every_kind_has_a_dataclass(self) -> None:
        for kind, expected_fields in CONTRACT_NODE_FIELDS.items():
            node_class = getattr(ast_module, kind)
            self.assertTrue(is_dataclass(node_class), f"{kind} 不是 dataclass")
            self.assertEqual(node_class.kind, kind)
            names = [
                f.name for f in fields(node_class) if f.name not in ("line", "column")
            ]
            self.assertEqual(names, expected_fields, f"{kind} 字段与契约不一致")

    def test_position_fields_come_first(self) -> None:
        for kind in CONTRACT_NODE_FIELDS:
            node_class = getattr(ast_module, kind)
            names = [f.name for f in fields(node_class)][:2]
            self.assertEqual(names, ["line", "column"], f"{kind} 缺少位置字段")


class ASTSerializationTest(unittest.TestCase):
    """to_dict 的输出形状必须与契约示例一致。"""

    def test_key_order_matches_contract_example(self) -> None:
        node = BinaryOp(
            op="+",
            left=Identifier(name="x", line=3, column=9),
            right=Number(value=1, line=3, column=13),
            line=3,
            column=9,
        )
        self.assertEqual(
            list(node.to_dict()), ["kind", "line", "column", "op", "left", "right"]
        )

    def test_nested_serialization(self) -> None:
        program = Program(
            statements=[
                VarDecl(
                    name="x",
                    init=Number(value=1, line=1, column=9),
                    line=1,
                    column=1,
                )
            ],
            line=1,
            column=1,
        )
        self.assertEqual(
            program.to_dict(),
            {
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
                    }
                ],
            },
        )

    def test_every_kind_serializes(self) -> None:
        sample = Program(
            statements=[
                Block(statements=[], line=1, column=1),
                VarDecl(name="x", line=1, column=1),
                Assign(name="x", value=Number(value=1, line=1, column=1), line=1, column=1),
                If(
                    condition=Number(value=1, line=1, column=1),
                    then_branch=Block(statements=[], line=1, column=1),
                    line=1,
                    column=1,
                ),
                While(
                    condition=Number(value=1, line=1, column=1),
                    body=Block(statements=[], line=1, column=1),
                    line=1,
                    column=1,
                ),
                Read(name="x", line=1, column=1),
                Write(value=Number(value=1, line=1, column=1), line=1, column=1),
            ],
            line=1,
            column=1,
        )
        payload = sample.to_dict()
        kinds = {item["kind"] for item in payload["statements"]}
        self.assertEqual(
            kinds,
            {"Block", "VarDecl", "Assign", "If", "While", "Read", "Write"},
        )

    def test_json_output_is_utf8_friendly(self) -> None:
        program = Program(
            statements=[Read(name="变量", line=1, column=1)], line=1, column=1
        )
        text = program.to_json()
        self.assertIn("变量", text)
        self.assertNotIn("\\u", text)
        self.assertEqual(json.loads(text)["statements"][0]["name"], "变量")

    def test_child_edges_cover_all_children(self) -> None:
        program = Program(
            statements=[Read(name="a", line=1, column=1), Read(name="b", line=2, column=1)],
            line=1,
            column=1,
        )
        labels = [label for label, _ in program.child_edges()]
        self.assertEqual(labels, ["statements[0]", "statements[1]"])
        self.assertEqual(len(list(program.iter_nodes())), 3)


class BinaryOpValidationTest(unittest.TestCase):
    """op 取值受契约 4.3 节限制。"""

    def test_allowed_operators(self) -> None:
        for op in ("+", "-", "*", "/", "<", ">", "==", "!=", "<=", ">="):
            BinaryOp(op=op, line=1, column=1)

    def test_invalid_operator_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            BinaryOp(op="%", line=1, column=1)


if __name__ == "__main__":
    unittest.main()
