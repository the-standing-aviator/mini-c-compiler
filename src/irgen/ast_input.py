"""按契约 §5 校验 AST JSON。只读访问，不需要 Parser 的实现。"""

import json
import re
from collections.abc import Iterator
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


def _children(node: dict, allowed: set[str]) -> Iterator[tuple[object, set[str]]]:
    """校验当前节点，按原字段顺序逐个给出子节点及其允许的类型。"""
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
                yield child, _STATEMENTS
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


def decode_deep_json(text: str) -> object:
    """标准库解码器超出递归深度时，用栈处理容器，标量仍交给标准库。"""
    decoder = json.JSONDecoder()
    pos = 0

    def skip_space() -> None:
        nonlocal pos
        while pos < len(text) and text[pos] in " \t\r\n":
            pos += 1

    def take(symbol: str) -> bool:
        nonlocal pos
        skip_space()
        if not text.startswith(symbol, pos):
            return False
        pos += 1
        return True

    def read_value():
        nonlocal pos
        if take("{"):
            return {}
        if take("["):
            return []
        value, pos = decoder.raw_decode(text, pos)
        return value

    root = read_value()
    stack = [root] if isinstance(root, (dict, list)) else []
    while stack:
        parent = stack[-1]
        is_object = isinstance(parent, dict)
        if take("}" if is_object else "]"):
            stack.pop()
            continue
        if parent and not take(","):
            raise json.JSONDecodeError("缺少逗号", text, pos)

        if is_object:
            skip_space()
            if not text.startswith('"', pos):
                raise json.JSONDecodeError("需要字段名", text, pos)
            key, pos = decoder.raw_decode(text, pos)
            if not take(":"):
                raise json.JSONDecodeError("缺少冒号", text, pos)
            child = read_value()
            parent[key] = child
        else:
            child = read_value()
            parent.append(child)
        if isinstance(child, (dict, list)):
            stack.append(child)

    skip_space()
    if pos != len(text):
        raise json.JSONDecodeError("根节点后有多余内容", text, pos)
    return root
