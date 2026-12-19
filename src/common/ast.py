"""
文件名：ast.py
功能：本模块是语法分析到中间代码生成之间的接口契约
1. 所有节点都是dataclass，公共字段 line、column（均从 1 开始）；
2. 每个节点类用类属性kind标识节点类型；
3. to_dict()输出JSON，键顺序为kind, line, column加该节点的专有字段，具体由json.dump(..., ensure_ascii=False, indent=2)控制
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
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
    "format_ast",
]


# BinaryOp.op 的合法取值，与Token保持一致。
BINARY_OPERATORS: frozenset[str] = frozenset(
    {"+", "-", "*", "/", "<", ">", "==", "!=", "<=", ">="}
)
"""
所有 AST 节点的基类。
Attributes:
    line: 起始行号，从 1 开始。
    column: 起始列号，从 1 开始，按字符计。
"""
@dataclass
class ASTNode:
    

    line: int
    column: int

    kind: ClassVar[str] = "ASTNode"

    # 序列化为契约 4.2/4.3 节约定的字典形式,递归展开子节点
    def to_dict(self) -> dict[str, Any]:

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
        
    # 输出 ast.json 用的 JSON 文本
    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    # 遍历
    def child_edges(self) -> list[tuple[str, ASTNode]]:
        """按字段顺序返回 (边标签, 子节点)，供遍历与 dot可视化使用。"""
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
        """先序遍历全部节点，包括自身"""
        yield self
        for _, child in self.child_edges():
            yield from child.iter_nodes()

    # 调试信息展示
    # 节点上除kind外需要展示的关键信息，默认没有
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



# 节点类型定义

# 程序根节点，parse() 的返回值为本节点
@dataclass
class Program(ASTNode):
    

    kind: ClassVar[str] = "Program"
    statements: list[ASTNode] = field(default_factory=list)

    def describe(self) -> str:
        return f"{len(self.statements)} stmt"

# 复合语句 { ... }
@dataclass
class Block(ASTNode):

    kind: ClassVar[str] = "Block"
    statements: list[ASTNode] = field(default_factory=list)

    def describe(self) -> str:
        return f"{len(self.statements)} stmt"

# int x; / int x = expr;
@dataclass
class VarDecl(ASTNode):

    kind: ClassVar[str] = "VarDecl"
    name: str = ""
    init: ASTNode | None = None

    def describe(self) -> str:
        return self.name

# x = expr;
@dataclass
class Assign(ASTNode):


    kind: ClassVar[str] = "Assign"
    name: str = ""
    value: ASTNode | None = None

    def describe(self) -> str:
        return self.name

# if (expr) stmt / if (expr) stmt else stmt
@dataclass
class If(ASTNode):

    kind: ClassVar[str] = "If"
    condition: ASTNode | None = None
    then_branch: ASTNode | None = None
    else_branch: ASTNode | None = None

# while (expr) stmt
@dataclass
class While(ASTNode):

    kind: ClassVar[str] = "While"
    condition: ASTNode | None = None
    body: ASTNode | None = None

# read(x);
@dataclass
class Read(ASTNode):

    kind: ClassVar[str] = "Read"
    name: str = ""

    def describe(self) -> str:
        return self.name

# write(expr);
@dataclass
class Write(ASTNode):

    kind: ClassVar[str] = "Write"
    value: ASTNode | None = None

# 二元运算，op取值为 + - * / < > == != <= >= 之一
@dataclass
class BinaryOp(ASTNode):
    

    kind: ClassVar[str] = "BinaryOp"
    op: str = "+"
    left: ASTNode | None = None
    right: ASTNode | None = None

    def __post_init__(self) -> None:
        if self.op not in BINARY_OPERATORS:
            raise ValueError(
                f"非法的二元运算符 {self.op!r}；允许的取值为 "
                f"{sorted(BINARY_OPERATORS)}（契约 4.3 节）"
            )

    def describe(self) -> str:
        return self.op

# 变量引用
@dataclass
class Identifier(ASTNode):


    kind: ClassVar[str] = "Identifier"
    name: str = ""

    def describe(self) -> str:
    
        return self.name
        
# 整数字面量
@dataclass
class Number(ASTNode):


    kind: ClassVar[str] = "Number"
    value: int = 0

    def describe(self) -> str:
        return str(self.value)


# 全部节点类型，供测试与 IR 生成器校验使用。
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


# 文本预览
def format_ast(node: ASTNode, *, indent: str = "  ") -> str:
    """把 AST 渲染成缩进文本，便于检查与日志输出。"""
    lines: list[str] = []

    def walk(current: ASTNode, depth: int, edge: str) -> None:
        prefix = indent * depth
        label = f"{edge}: " if edge else ""
        lines.append(f"{prefix}{label}{current}")
        for name, child in current.child_edges():
            walk(child, depth + 1, name)

    walk(node, 0, "")
    return "\n".join(lines)
