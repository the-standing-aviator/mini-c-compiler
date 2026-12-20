"""Mini-C 编译器的抽象语法树（AST）节点定义（契约 3.2、5 节）。

``common.ast`` 导出 ``ASTNode``、11 个具体节点类以及 :func:`walk`。
节点用关键字参数构造，必须传入 ``line``、``column`` 和全部语义字段；
可空字段显式传 ``None``。``kind`` 由类名自动给出，调用者不能传入。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from typing import Any, ClassVar, Iterator

__all__ = [
    "ASTNode",
    "Program",
    "Block",
    "VarDecl",
    "Assign",
    "If",
    "While",
    "Read",
    "Write",
    "BinaryOp",
    "Identifier",
    "Number",
    "AST_NODE_KINDS",
    "BINARY_OPERATORS",
    "walk",
    "format_ast",
]


BINARY_OPERATORS: frozenset[str] = frozenset(
    {"+", "-", "*", "/", "<", ">", "==", "!=", "<=", ">="}
)


@dataclass
class ASTNode:
    """所有 AST 节点的基类。"""

    line: int
    column: int

    kind: ClassVar[str] = "ASTNode"

    # -- 序列化 ---------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """递归输出 ``kind``、``line``、``column`` 和全部语义字段。"""
        payload: dict[str, Any] = {
            "kind": self.kind,
            "line": self.line,
            "column": self.column,
        }
        for f in fields(self):
            if f.name in ("line", "column"):
                continue
            payload[f.name] = _encode(getattr(self, f.name))
        return payload

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: Any) -> "ASTNode":
        """从 ``to_dict()`` 形状的字典恢复具体节点类。

        未知类型、字段缺失或字段类型不符时抛 ``ValueError``。
        """
        if not isinstance(data, dict):
            raise ValueError("AST 节点必须是 JSON 对象")
        kind = data.get("kind")
        if not isinstance(kind, str):
            raise ValueError("AST 节点缺少字符串字段 'kind'")
        node_cls = _NODE_BY_KIND.get(kind)
        if node_cls is None:
            raise ValueError(f"未知的 AST 节点类型：{kind!r}")
        return node_cls._from_dict_fields(data)

    @classmethod
    def _from_dict_fields(cls, data: dict[str, Any]) -> "ASTNode":
        field_names = [f.name for f in fields(cls) if f.name not in ("line", "column")]
        expected = {"kind", "line", "column"} | set(field_names)
        keys = set(data)
        missing = expected - keys
        if missing:
            raise ValueError(
                f"{cls.kind} 节点缺少字段：{', '.join(sorted(missing))}"
            )
        extra = keys - expected
        if extra:
            raise ValueError(
                f"{cls.kind} 节点包含未知字段：{', '.join(sorted(extra))}"
            )

        kwargs: dict[str, Any] = {
            "line": _require_int(data["line"], "line"),
            "column": _require_int(data["column"], "column"),
        }
        specs = _FIELD_SPECS[cls.kind]
        for name in field_names:
            kwargs[name] = _convert_field(name, specs[name], data[name])
        return cls(**kwargs)

    # -- 遍历 -----------------------------------------------------------

    def child_edges(self) -> list[tuple[str, ASTNode]]:
        """按字段顺序返回 ``(边标签, 子节点)``。"""
        edges: list[tuple[str, ASTNode]] = []
        for f in fields(self):
            if f.name in ("line", "column"):
                continue
            value = getattr(self, f.name)
            if isinstance(value, ASTNode):
                edges.append((f.name, value))
            elif isinstance(value, list):
                edges.extend(
                    (f"{f.name}[{i}]", item)
                    for i, item in enumerate(value)
                    if isinstance(item, ASTNode)
                )
        return edges

    def iter_nodes(self) -> Iterator[ASTNode]:
        yield from walk(self)

    # -- 展示 -----------------------------------------------------------

    def describe(self) -> str:
        return ""

    def __str__(self) -> str:
        detail = self.describe()
        head = f"{self.kind} {detail}".rstrip()
        return f"{head} ({self.line}:{self.column})"


def _encode(value: Any) -> Any:
    if isinstance(value, ASTNode):
        return value.to_dict()
    if isinstance(value, list):
        return [_encode(item) for item in value]
    return value


# ---------------------------------------------------------------------------
# 11 个具体节点类
# ---------------------------------------------------------------------------


@dataclass
class Program(ASTNode):
    kind: ClassVar[str] = "Program"
    statements: list[ASTNode]

    def describe(self) -> str:
        return f"{len(self.statements)} stmt"


@dataclass
class Block(ASTNode):
    kind: ClassVar[str] = "Block"
    statements: list[ASTNode]

    def describe(self) -> str:
        return f"{len(self.statements)} stmt"


@dataclass
class VarDecl(ASTNode):
    kind: ClassVar[str] = "VarDecl"
    name: str
    init: ASTNode | None

    def describe(self) -> str:
        return self.name


@dataclass
class Assign(ASTNode):
    kind: ClassVar[str] = "Assign"
    name: str
    value: ASTNode

    def describe(self) -> str:
        return self.name


@dataclass
class If(ASTNode):
    kind: ClassVar[str] = "If"
    condition: ASTNode
    then_branch: ASTNode
    else_branch: ASTNode | None


@dataclass
class While(ASTNode):
    kind: ClassVar[str] = "While"
    condition: ASTNode
    body: ASTNode


@dataclass
class Read(ASTNode):
    kind: ClassVar[str] = "Read"
    name: str

    def describe(self) -> str:
        return self.name


@dataclass
class Write(ASTNode):
    kind: ClassVar[str] = "Write"
    value: ASTNode


@dataclass
class BinaryOp(ASTNode):
    kind: ClassVar[str] = "BinaryOp"
    op: str
    left: ASTNode
    right: ASTNode

    def __post_init__(self) -> None:
        if self.op not in BINARY_OPERATORS:
            raise ValueError(
                f"非法的二元运算符 {self.op!r}；允许的取值为 "
                f"{sorted(BINARY_OPERATORS)}"
            )

    def describe(self) -> str:
        return self.op


@dataclass
class Identifier(ASTNode):
    kind: ClassVar[str] = "Identifier"
    name: str

    def describe(self) -> str:
        return self.name


@dataclass
class Number(ASTNode):
    kind: ClassVar[str] = "Number"
    value: int

    def describe(self) -> str:
        return str(self.value)


AST_NODE_KINDS: frozenset[str] = frozenset(
    {
        Program.kind,
        Block.kind,
        VarDecl.kind,
        Assign.kind,
        If.kind,
        While.kind,
        Read.kind,
        Write.kind,
        BinaryOp.kind,
        Identifier.kind,
        Number.kind,
    }
)


# ---------------------------------------------------------------------------
# walk 与 from_dict 的字段规格
# ---------------------------------------------------------------------------


def walk(node: ASTNode) -> Iterator[ASTNode]:
    """按字段顺序前序遍历，列表按源码顺序访问，跳过空子节点。"""
    yield node
    for _, child in node.child_edges():
        yield from walk(child)


_STATEMENT_KINDS = frozenset(
    {"VarDecl", "Assign", "If", "While", "Read", "Write", "Block"}
)
_EXPRESSION_KINDS = frozenset({"BinaryOp", "Identifier", "Number"})

# 字段名 -> (种类, 允许的子节点类型集合)
# 种类：str / int / node / node_or_none / list
_FIELD_SPECS: dict[str, dict[str, tuple[str, frozenset[str]]]] = {
    "Program": {"statements": ("list", _STATEMENT_KINDS)},
    "Block": {"statements": ("list", _STATEMENT_KINDS)},
    "VarDecl": {
        "name": ("str", frozenset()),
        "init": ("node_or_none", _EXPRESSION_KINDS),
    },
    "Assign": {
        "name": ("str", frozenset()),
        "value": ("node", _EXPRESSION_KINDS),
    },
    "If": {
        "condition": ("node", _EXPRESSION_KINDS),
        "then_branch": ("node", _STATEMENT_KINDS),
        "else_branch": ("node_or_none", _STATEMENT_KINDS),
    },
    "While": {
        "condition": ("node", _EXPRESSION_KINDS),
        "body": ("node", _STATEMENT_KINDS),
    },
    "Read": {"name": ("str", frozenset())},
    "Write": {"value": ("node", _EXPRESSION_KINDS)},
    "BinaryOp": {
        "op": ("str", frozenset()),
        "left": ("node", _EXPRESSION_KINDS),
        "right": ("node", _EXPRESSION_KINDS),
    },
    "Identifier": {"name": ("str", frozenset())},
    "Number": {"value": ("int", frozenset())},
}

_NODE_BY_KIND: dict[str, type[ASTNode]] = {
    Program.kind: Program,
    Block.kind: Block,
    VarDecl.kind: VarDecl,
    Assign.kind: Assign,
    If.kind: If,
    While.kind: While,
    Read.kind: Read,
    Write.kind: Write,
    BinaryOp.kind: BinaryOp,
    Identifier.kind: Identifier,
    Number.kind: Number,
}


def _require_int(value: Any, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"字段 {name} 必须是整数")
    return value


def _convert_field(
    name: str,
    spec: tuple[str, frozenset[str]],
    value: Any,
) -> Any:
    kind, allowed = spec
    if kind == "str":
        if not isinstance(value, str):
            raise ValueError(f"字段 {name} 必须是字符串")
        return value
    if kind == "int":
        return _require_int(value, name)
    if kind == "node":
        node = ASTNode.from_dict(value)
        if node.kind not in allowed:
            raise ValueError(f"字段 {name} 不能接受 {node.kind} 节点")
        return node
    if kind == "node_or_none":
        if value is None:
            return None
        node = ASTNode.from_dict(value)
        if node.kind not in allowed:
            raise ValueError(f"字段 {name} 不能接受 {node.kind} 节点")
        return node
    if kind == "list":
        if not isinstance(value, list):
            raise ValueError(f"字段 {name} 必须是节点列表")
        nodes: list[ASTNode] = []
        for item in value:
            node = ASTNode.from_dict(item)
            if node.kind not in allowed:
                raise ValueError(f"字段 {name} 不能接受 {node.kind} 节点")
            nodes.append(node)
        return nodes
    raise ValueError(f"未知的字段规格：{kind}")


def format_ast(node: ASTNode, *, indent: str = "  ") -> str:
    """把 AST 渲染成缩进文本，便于检查与日志输出。"""
    lines: list[str] = []

    def visit(current: ASTNode, depth: int, edge: str) -> None:
        prefix = indent * depth
        label = f"{edge}: " if edge else ""
        lines.append(f"{prefix}{label}{current}")
        for name, child in current.child_edges():
            visit(child, depth + 1, name)

    visit(node, 0, "")
    return "\n".join(lines)
