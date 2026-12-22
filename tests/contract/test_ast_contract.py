"""AST 节点结构与序列化的契约测试（契约 3.2、5 节）。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import fields, is_dataclass
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from common.serialize import ast_to_dot, dumps_json, read_ast  # noqa: E402
from common import ast as ast_module  # noqa: E402
from common.ast import (  # noqa: E402
    AST_NODE_KINDS,
    ASTNode,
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
    walk,
)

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

    def test_semantic_fields_are_required_keywords(self) -> None:
        with self.assertRaises(TypeError):
            Number(1, 1, 7)
        with self.assertRaises(TypeError):
            Number(7, line=1, column=1)
        with self.assertRaises(TypeError):
            Number(line=1, column=1)  # type: ignore[call-arg]
        with self.assertRaises(TypeError):
            Number(line=1, column=1, value=1, kind="Number")


class ASTSerializationTest(unittest.TestCase):
    def test_to_dict_and_nested_serialization(self) -> None:
        program = Program(
            line=1,
            column=1,
            statements=[
                VarDecl(
                    line=1,
                    column=1,
                    name="x",
                    init=Number(line=1, column=9, value=1),
                )
            ],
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

    def test_optional_fields_serialize_as_null(self) -> None:
        payload = VarDecl(line=1, column=1, name="x", init=None).to_dict()
        self.assertIn("init", payload)
        self.assertIsNone(payload["init"])
        if_node = If(
            line=1,
            column=1,
            condition=Number(line=1, column=1, value=1),
            then_branch=Read(line=1, column=1, name="x"),
            else_branch=None,
        )
        self.assertIsNone(if_node.to_dict()["else_branch"])

    def test_every_kind_serializes(self) -> None:
        number = Number(line=1, column=1, value=1)
        program = Program(
            line=1,
            column=1,
            statements=[
                Block(line=1, column=1, statements=[]),
                VarDecl(line=1, column=1, name="x", init=None),
                Assign(line=1, column=1, name="x", value=number),
                If(
                    line=1,
                    column=1,
                    condition=number,
                    then_branch=Block(line=1, column=1, statements=[]),
                    else_branch=None,
                ),
                While(
                    line=1,
                    column=1,
                    condition=number,
                    body=Block(line=1, column=1, statements=[]),
                ),
                Read(line=1, column=1, name="x"),
                Write(line=1, column=1, value=number),
            ],
        )
        kinds = {item["kind"] for item in program.to_dict()["statements"]}
        self.assertEqual(
            kinds,
            {"Block", "VarDecl", "Assign", "If", "While", "Read", "Write"},
        )

    def test_json_output_is_utf8_friendly(self) -> None:
        # 中文可以出现在诊断等 JSON 文本中，不能作为 Mini-C 标识符。
        text = dumps_json({"message": "变量未赋值"})
        self.assertIn("变量", text)
        self.assertNotIn("\\u", text)
        self.assertEqual(json.loads(text)["message"], "变量未赋值")

    def test_dot_escapes_line_break_once(self) -> None:
        dot = ast_to_dot(Program(line=1, column=1, statements=[]))
        self.assertIn(r'label="Program\n0 stmt"', dot)

    def test_deep_json_read_back(self) -> None:
        one = '{"kind":"Number","line":1,"column":1,"value":1}'
        add = '{"kind":"BinaryOp","op":"+","line":1,"column":1,"left":'
        expr = add * 3000 + one + (',"right":' + one + '}') * 3000
        source = ('{"kind":"Program","line":1,"column":1,"statements":['
                  '{"kind":"Write","line":1,"column":1,"value":' + expr + '}]}')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ast.json"
            path.write_text(source, encoding="utf-8")
            self.assertEqual(sum(1 for _ in walk(read_ast(path))), 6003)

    def test_to_json_matches_standard_json_format(self) -> None:
        program = Program(
            line=1,
            column=1,
            statements=[
                Assign(
                    line=1,
                    column=1,
                    name="x",
                    value=BinaryOp(
                        line=1,
                        column=5,
                        op="+",
                        left=Number(line=1, column=5, value=1),
                        right=Number(line=1, column=9, value=2),
                    ),
                )
            ],
        )
        self.assertEqual(
            program.to_json(),
            json.dumps(program.to_dict(), ensure_ascii=False, indent=2),
        )

    def test_child_edges_cover_all_children(self) -> None:
        program = Program(
            line=1,
            column=1,
            statements=[
                Read(line=1, column=1, name="a"),
                Read(line=2, column=1, name="b"),
            ],
        )
        labels = [label for label, _ in program.child_edges()]
        self.assertEqual(labels, ["statements[0]", "statements[1]"])


class ASTWalkTest(unittest.TestCase):
    def test_walk_is_preorder(self) -> None:
        program = Program(
            line=1,
            column=1,
            statements=[
                VarDecl(
                    line=1,
                    column=1,
                    name="x",
                    init=Number(line=1, column=9, value=1),
                )
            ],
        )
        self.assertEqual(
            [node.kind for node in walk(program)], ["Program", "VarDecl", "Number"]
        )

    def test_walk_skips_none_and_keeps_list_order(self) -> None:
        program = Program(
            line=1,
            column=1,
            statements=[
                If(
                    line=1,
                    column=1,
                    condition=Identifier(line=1, column=5, name="a"),
                    then_branch=Read(line=1, column=8, name="x"),
                    else_branch=None,
                ),
                Read(line=2, column=1, name="y"),
            ],
        )
        self.assertEqual(
            [node.kind for node in walk(program)],
            ["Program", "If", "Identifier", "Read", "Read"],
        )


class ASTFromDictTest(unittest.TestCase):
    def test_invalid_fields_are_rejected(self) -> None:
        for field, bad in (("line", 0), ("column", -1), ("value", -1), ("value", True)):
            data = Number(line=1, column=1, value=0).to_dict()
            data[field] = bad
            with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                ASTNode.from_dict(data)
        for name in ("a.b", "变量", "if", "1x"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                ASTNode.from_dict({"kind": "Read", "line": 1, "column": 1, "name": name})

    def test_cycle_in_dictionary_is_rejected(self) -> None:
        block = Block(line=1, column=1, statements=[]).to_dict()
        block["statements"].append(block)
        with self.assertRaisesRegex(ValueError, "循环引用"):
            ASTNode.from_dict(block)

    def test_round_trip(self) -> None:
        program = Program(
            line=1,
            column=1,
            statements=[
                VarDecl(
                    line=1,
                    column=1,
                    name="x",
                    init=Number(line=1, column=9, value=1),
                )
            ],
        )
        restored = ASTNode.from_dict(program.to_dict())
        self.assertIsInstance(restored, Program)
        self.assertEqual(restored.to_dict(), program.to_dict())
        self.assertEqual(restored.to_dict()["statements"][0]["init"]["value"], 1)

    def test_unknown_kind_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ASTNode.from_dict({"kind": "Unknown", "line": 1, "column": 1})

    def test_missing_field_rejected(self) -> None:
        payload = Number(line=1, column=1, value=1).to_dict()
        del payload["value"]
        with self.assertRaises(ValueError):
            ASTNode.from_dict(payload)

    def test_wrong_type_rejected(self) -> None:
        payload = Number(line=1, column=1, value=1).to_dict()
        payload["value"] = "1"
        with self.assertRaises(ValueError):
            ASTNode.from_dict(payload)

    def test_extra_field_rejected(self) -> None:
        payload = Number(line=1, column=1, value=1).to_dict()
        payload["extra"] = 1
        with self.assertRaises(ValueError):
            ASTNode.from_dict(payload)

    def test_invalid_operator_rejected_through_from_dict(self) -> None:
        payload = BinaryOp(
            line=1,
            column=1,
            op="+",
            left=Number(line=1, column=1, value=1),
            right=Number(line=1, column=1, value=2),
        ).to_dict()
        payload["op"] = "%"
        with self.assertRaises(ValueError):
            ASTNode.from_dict(payload)


class BinaryOpValidationTest(unittest.TestCase):
    def test_allowed_operators(self) -> None:
        for op in ("+", "-", "*", "/", "<", ">", "==", "!=", "<=", ">="):
            BinaryOp(
                line=1,
                column=1,
                op=op,
                left=Number(line=1, column=1, value=1),
                right=Number(line=1, column=1, value=1),
            )

    def test_invalid_operator_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            BinaryOp(
                line=1,
                column=1,
                op="%",
                left=Number(line=1, column=1, value=1),
                right=Number(line=1, column=1, value=1),
            )


if __name__ == "__main__":
    unittest.main()
