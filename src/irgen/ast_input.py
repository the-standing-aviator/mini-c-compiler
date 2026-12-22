"""按契约 §5 校验 AST JSON。只读访问，不需要 Parser 的实现。"""

from collections.abc import Iterator
from typing import Protocol

from common.errors import IRError
from common.token import is_identifier


class ProgramLike(Protocol):
    def to_dict(self) -> dict: ...


class InvalidAST(IRError):
    """结构错误在 Python 中属于 IRError，命令行中按输入格式错误返回 2。"""


_STATEMENTS = {"Block", "VarDecl", "Assign", "If", "While", "Read", "Write"}
_EXPRESSIONS = {"Number", "Identifier", "BinaryOp"}
_FIELDS = {
    "Program": {"statements"},
    "Block": {"statements"},
    "VarDecl": {"name", "init"},
    "Assign": {"name", "value"},
    "If": {"condition", "then_branch", "else_branch"},
    "While": {"condition", "body"},
    "Read": {"name"},
    "Write": {"value"},
    "Number": {"value"},
    "Identifier": {"name"},
    "BinaryOp": {"op", "left", "right"},
}


def _children(node: dict, allowed: set[str]) -> Iterator[tuple[object, set[str]]]:
    """校验当前节点，按原字段顺序逐个给出子节点及其允许的类型。"""
    line, column = node.get("line"), node.get("column")
    if any(type(n) is not int or n < 1 for n in (line, column)):
        raise InvalidAST("AST 行列号必须是正整数")
    kind = node.get("kind")
    if not isinstance(kind, str):
        raise InvalidAST("AST kind 必须是字符串", line, column)
    if kind not in allowed:
        raise InvalidAST(f"此处不允许节点 {kind!r}，期望 {sorted(allowed)}", line, column)
    fields = _FIELDS[kind]
    diff = (fields | {"kind", "line", "column"}) ^ node.keys()
    if diff:
        raise InvalidAST(f"{kind} 字段缺失或多余：{sorted(diff)}", line, column)

    for key, value in node.items():
        if key not in fields:
            continue
        if key == "statements":
            if not isinstance(value, list):
                raise InvalidAST(f"{kind}.statements 必须是数组", line, column)
            for child in value:
                yield child, _STATEMENTS
        elif key == "name":
            if not is_identifier(value):
                raise InvalidAST(f"{kind}.name 不是合法标识符", line, column)
        elif key == "op":
            if not isinstance(value, str):
                raise InvalidAST("BinaryOp.op 必须是字符串", line, column)
        elif kind == "Number":
            if type(value) is not int or value < 0:
                raise InvalidAST("Number.value 必须是非负整数", line, column)
        elif key in ("init", "else_branch") and value is None:
            continue
        elif key in ("body", "then_branch", "else_branch"):
            yield value, _STATEMENTS
        else:
            yield value, _EXPRESSIONS


def _validate(node: object, allowed: set[str]) -> dict:
    if not isinstance(node, dict):
        raise InvalidAST("AST 节点必须是对象")

    # 栈顶记录当前节点及其子节点迭代器，处理完子树后从原位置继续。
    stack = [(node, _children(node, allowed))]
    active = {id(node)}
    while stack:
        parent, children = stack[-1]
        item = next(children, None)
        if item is None:
            stack.pop()
            active.remove(id(parent))
            continue

        child, expected = item
        if not isinstance(child, dict):
            raise InvalidAST("AST 节点必须是对象")
        if id(child) in active:
            raise InvalidAST("AST 包含循环引用", parent["line"], parent["column"])
        active.add(id(child))
        stack.append((child, _children(child, expected)))
    return node


def as_program(ast: dict | ProgramLike) -> dict:
    """校验 AST 字典或共享 Program 对象，供代码生成器按统一的字段读取。"""
    convert = getattr(ast, "to_dict", None)
    return _validate(convert() if callable(convert) else ast, {"Program"})
