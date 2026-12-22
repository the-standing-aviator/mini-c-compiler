"""Mini-C 编译器的抽象语法树（AST）节点定义（契约 3.2、5 节）。

``common.ast`` 导出 ``ASTNode``、11 个具体节点类以及 :func:`walk`。
节点用关键字参数构造，必须传入 ``line``、``column`` 和全部语义字段；
可空字段显式传 ``None``。``kind`` 由类名自动给出，调用者不能传入。
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, ClassVar, Iterator

from .token import is_identifier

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


@dataclass(kw_only=True)
class ASTNode:
    """所有 AST 节点的基类。"""

    line: int
    column: int

    kind: ClassVar[str] = "ASTNode"

    def __post_init__(self) -> None:
        if any(type(n) is not int or n < 1 for n in (self.line, self.column)):
            raise ValueError("AST 行列号必须是正整数")
        if hasattr(self, "name") and not is_identifier(self.name):
            raise ValueError(f"{self.kind}.name 不是合法标识符")

    # -- 序列化 ---------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """输出 ``kind``、``line``、``column`` 和全部语义字段。

        使用显式栈代替递归，因此连续左结合表达式形成的深层 AST 不会触发
        Python 的递归深度限制。
        """
        root_payload = _node_payload(self)
        stack: list[tuple[ASTNode, dict[str, Any]]] = [(self, root_payload)]
        while stack:
            node, payload = stack.pop()
            for f in fields(node):
                if f.name in ("line", "column"):
                    continue
                value = getattr(node, f.name)
                if isinstance(value, ASTNode):
                    child_payload = _node_payload(value)
                    payload[f.name] = child_payload
                    stack.append((value, child_payload))
                elif isinstance(value, list):
                    items: list[Any] = []
                    for item in value:
                        if isinstance(item, ASTNode):
                            child_payload = _node_payload(item)
                            items.append(child_payload)
                            stack.append((item, child_payload))
                        else:
                            items.append(item)
                    payload[f.name] = items
                else:
                    payload[f.name] = value
        return root_payload

    def to_json(self, *, indent: int = 2) -> str:
        # 延迟导入避免 ast 与 serialize 的循环依赖；JSON 文本同样用显式栈生成。
        from .serialize import dumps_json

        return dumps_json(self.to_dict(), indent=indent)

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
        """迭代构建节点，避免深层 AST 的反序列化递归。

        第一遍按前序收集节点字典并校验结构，第二遍逆序构建节点，使父节点
        需要子节点时子节点已经存在。
        """
        nodes: list[tuple[type[ASTNode], dict[str, Any]]] = []
        stack = [(data, False)]
        active: set[int] = set()
        while stack:
            current, leaving = stack.pop()
            if leaving:
                active.remove(id(current))
                continue
            if id(current) in active:
                raise ValueError("AST 包含循环引用")
            active.add(id(current))
            stack.append((current, True))
            if not isinstance(current, dict):
                raise ValueError("AST 节点必须是 JSON 对象")
            kind = current.get("kind")
            if not isinstance(kind, str):
                raise ValueError("AST 节点缺少字符串字段 'kind'")
            node_cls = _NODE_BY_KIND.get(kind)
            if node_cls is None:
                raise ValueError(f"未知的 AST 节点类型：{kind!r}")

            field_names = [
                f.name for f in fields(node_cls) if f.name not in ("line", "column")
            ]
            expected = {"kind", "line", "column"} | set(field_names)
            keys = set(current)
            missing = expected - keys
            if missing:
                raise ValueError(
                    f"{node_cls.kind} 节点缺少字段：{', '.join(sorted(missing))}"
                )
            extra = keys - expected
            if extra:
                raise ValueError(
                    f"{node_cls.kind} 节点包含未知字段：{', '.join(sorted(extra))}"
                )
            _require_int(current["line"], "line")
            _require_int(current["column"], "column")

            specs = _FIELD_SPECS[node_cls.kind]
            for name in field_names:
                spec_kind, _allowed = specs[name]
                value = current[name]
                if spec_kind == "str":
                    if not isinstance(value, str):
                        raise ValueError(f"字段 {name} 必须是字符串")
                elif spec_kind == "int":
                    _require_int(value, name)
                elif spec_kind == "node":
                    if not isinstance(value, dict):
                        raise ValueError(f"字段 {name} 必须是 AST 节点对象")
                    stack.append((value, False))
                elif spec_kind == "node_or_none":
                    if value is not None:
                        if not isinstance(value, dict):
                            raise ValueError(f"字段 {name} 必须是 AST 节点对象或 null")
                        stack.append((value, False))
                elif spec_kind == "list":
                    if not isinstance(value, list):
                        raise ValueError(f"字段 {name} 必须是节点列表")
                    for item in value:
                        if not isinstance(item, dict):
                            raise ValueError(f"字段 {name} 必须是节点列表")
                        stack.append((item, False))
                else:
                    raise ValueError(f"未知的字段规格：{spec_kind}")
            nodes.append((node_cls, current))

        built: dict[int, ASTNode] = {}
        for node_cls, current in reversed(nodes):
            field_names = [
                f.name for f in fields(node_cls) if f.name not in ("line", "column")
            ]
            specs = _FIELD_SPECS[node_cls.kind]
            kwargs: dict[str, Any] = {
                "line": current["line"],
                "column": current["column"],
            }
            for name in field_names:
                spec_kind, allowed = specs[name]
                value = current[name]
                if spec_kind in ("str", "int"):
                    kwargs[name] = value
                elif spec_kind == "node":
                    child = built[id(value)]
                    if child.kind not in allowed:
                        raise ValueError(f"字段 {name} 不能接受 {child.kind} 节点")
                    kwargs[name] = child
                elif spec_kind == "node_or_none":
                    if value is None:
                        kwargs[name] = None
                    else:
                        child = built[id(value)]
                        if child.kind not in allowed:
                            raise ValueError(
                                f"字段 {name} 不能接受 {child.kind} 节点"
                            )
                        kwargs[name] = child
                elif spec_kind == "list":
                    children: list[ASTNode] = []
                    for item in value:
                        child = built[id(item)]
                        if child.kind not in allowed:
                            raise ValueError(
                                f"字段 {name} 不能接受 {child.kind} 节点"
                            )
                        children.append(child)
                    kwargs[name] = children
            built[id(current)] = node_cls(**kwargs)

        result = built[id(data)]
        if result.kind != cls.kind:
            raise ValueError(f"AST 根节点类型应为 {cls.kind}，实际为 {result.kind}")
        return result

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


def _node_payload(node: ASTNode) -> dict[str, Any]:
    """为一个节点创建按键序预填的字典壳，子节点稍后迭代填充。"""
    payload: dict[str, Any] = {
        "kind": node.kind,
        "line": node.line,
        "column": node.column,
    }
    for f in fields(node):
        if f.name not in ("line", "column"):
            payload[f.name] = None
    return payload


# ---------------------------------------------------------------------------
# 11 个具体节点类
# ---------------------------------------------------------------------------


@dataclass(kw_only=True)
class Program(ASTNode):
    kind: ClassVar[str] = "Program"
    statements: list[ASTNode]

    def describe(self) -> str:
        return f"{len(self.statements)} stmt"


@dataclass(kw_only=True)
class Block(ASTNode):
    kind: ClassVar[str] = "Block"
    statements: list[ASTNode]

    def describe(self) -> str:
        return f"{len(self.statements)} stmt"


@dataclass(kw_only=True)
class VarDecl(ASTNode):
    kind: ClassVar[str] = "VarDecl"
    name: str
    init: ASTNode | None

    def describe(self) -> str:
        return self.name


@dataclass(kw_only=True)
class Assign(ASTNode):
    kind: ClassVar[str] = "Assign"
    name: str
    value: ASTNode

    def describe(self) -> str:
        return self.name


@dataclass(kw_only=True)
class If(ASTNode):
    kind: ClassVar[str] = "If"
    condition: ASTNode
    then_branch: ASTNode
    else_branch: ASTNode | None


@dataclass(kw_only=True)
class While(ASTNode):
    kind: ClassVar[str] = "While"
    condition: ASTNode
    body: ASTNode


@dataclass(kw_only=True)
class Read(ASTNode):
    kind: ClassVar[str] = "Read"
    name: str

    def describe(self) -> str:
        return self.name


@dataclass(kw_only=True)
class Write(ASTNode):
    kind: ClassVar[str] = "Write"
    value: ASTNode


@dataclass(kw_only=True)
class BinaryOp(ASTNode):
    kind: ClassVar[str] = "BinaryOp"
    op: str
    left: ASTNode
    right: ASTNode

    def __post_init__(self) -> None:
        super().__post_init__()
        if not isinstance(self.op, str) or self.op not in BINARY_OPERATORS:
            raise ValueError(
                f"非法的二元运算符 {self.op!r}；允许的取值为 "
                f"{sorted(BINARY_OPERATORS)}"
            )

    def describe(self) -> str:
        return self.op


@dataclass(kw_only=True)
class Identifier(ASTNode):
    kind: ClassVar[str] = "Identifier"
    name: str

    def describe(self) -> str:
        return self.name


@dataclass(kw_only=True)
class Number(ASTNode):
    kind: ClassVar[str] = "Number"
    value: int

    def __post_init__(self) -> None:
        super().__post_init__()
        if type(self.value) is not int or self.value < 0:
            raise ValueError("Number.value 必须是非负整数")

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
    stack: list[ASTNode] = [node]
    while stack:
        current = stack.pop()
        yield current
        for _, child in reversed(current.child_edges()):
            stack.append(child)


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


def format_ast(node: ASTNode, *, indent: str = "  ") -> str:
    """把 AST 渲染成缩进文本，便于检查与日志输出。"""
    lines: list[str] = []
    stack: list[tuple[ASTNode, int, str]] = [(node, 0, "")]
    while stack:
        current, depth, edge = stack.pop()
        prefix = indent * depth
        label = f"{edge}: " if edge else ""
        lines.append(f"{prefix}{label}{current}")
        for name, child in reversed(current.child_edges()):
            stack.append((child, depth + 1, name))
    return "\n".join(lines)
