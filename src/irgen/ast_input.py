"""按契约 §5 校验 AST JSON。只读访问，不需要 Parser 的实现。"""

import re
from typing import Protocol

from common.errors import IRError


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


def _validate(node: object, allowed: set[str]) -> dict:
    if not isinstance(node, dict):
        raise InvalidAST("AST 节点必须是对象")
    line, column = node.get("line"), node.get("column")
    if any(type(n) is not int or n < 1 for n in (line, column)):
        raise InvalidAST("AST 行列号必须是正整数")
    kind = node.get("kind")
    if not isinstance(kind, str) or kind not in allowed:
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
                _validate(child, _STATEMENTS)
        elif key == "name":
            if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", value):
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
            _validate(value, _STATEMENTS)
        else:
            _validate(value, _EXPRESSIONS)
    return node


def as_program(ast: dict | ProgramLike) -> dict:
    """校验 AST 字典或共享 Program 对象，供代码生成器按统一的字段读取。"""
    convert = getattr(ast, "to_dict", None)
    return _validate(convert() if callable(convert) else ast, {"Program"})
