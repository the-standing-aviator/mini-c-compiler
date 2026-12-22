"""公共文件读写与序列化工具（契约 3.5 节）。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .ast import ASTNode, Program
from .instruction import Instruction
from .token import (
    EOF,
    IDENT,
    NUMBER,
    TOKEN_LEXEMES,
    TOKEN_TYPES,
    Token,
    is_identifier,
)

__all__ = [
    "dump_json",
    "dumps_json",
    "load_json",
    "decode_deep_json",
    "write_text",
    "write_dot",
    "write_tokens",
    "write_ast",
    "ast_to_dot",
    "write_ast_dot",
    "write_instructions",
    "read_tokens",
    "read_ast",
]

_NUMBER_RE = re.compile(r"[0-9]+")
_TOKEN_KEYS = frozenset({"type", "value", "line", "column"})


def _write_file(path: str | Path, text: str) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def dumps_json(obj: Any, *, indent: int = 2) -> str:
    """迭代生成 JSON 文本（UTF-8 友好、2 空格缩进）。

    不调用 ``json.dumps`` 处理容器，避免深层 AST 触发 Python 递归深度限制；
    标量字符串等仍交给 ``json.dumps`` 完成正确的转义。
    """
    if not isinstance(indent, int) or indent < 0:
        raise ValueError("indent 必须是非负整数")
    out: list[str] = []
    stack: list[tuple[str, Any, int]] = [("value", obj, 0)]
    while stack:
        task, value, depth = stack.pop()
        if task == "literal":
            out.append(value)
            continue
        if isinstance(value, dict):
            if not value:
                out.append("{}")
                continue
            out.append("{\n")
            stack.append(("literal", " " * (indent * depth) + "}", depth))
            items = list(value.items())
            for index in range(len(items) - 1, -1, -1):
                key, item = items[index]
                suffix = ",\n" if index < len(items) - 1 else "\n"
                stack.append(("literal", suffix, depth))
                stack.append(("value", item, depth + 1))
                stack.append(("literal", ": ", depth))
                stack.append(
                    (
                        "literal",
                        " " * (indent * (depth + 1))
                        + json.dumps(key, ensure_ascii=False),
                        depth,
                    )
                )
            continue
        if isinstance(value, (list, tuple)):
            if not value:
                out.append("[]")
                continue
            out.append("[\n")
            stack.append(("literal", " " * (indent * depth) + "]", depth))
            for index in range(len(value) - 1, -1, -1):
                suffix = ",\n" if index < len(value) - 1 else "\n"
                stack.append(("literal", suffix, depth))
                stack.append(("value", value[index], depth + 1))
                stack.append(("literal", " " * (indent * (depth + 1)), depth))
            continue
        out.append(json.dumps(value, ensure_ascii=False))
    return "".join(out)


def dump_json(obj: Any, path: str | Path) -> None:
    """把对象写成 UTF-8、``ensure_ascii=False``、2 空格缩进的 JSON 文件。"""
    text = dumps_json(obj, indent=2) + "\n"
    _write_file(path, text)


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


def load_json(path: str | Path) -> Any:
    text = Path(path).read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except RecursionError:
        return decode_deep_json(text)


def write_text(text: str, path: str | Path) -> None:
    _write_file(path, text)


def write_dot(dot_text: str, path: str | Path) -> None:
    _write_file(path, dot_text)


def write_tokens(tokens: list[Token], path: str | Path) -> None:
    dump_json([token.to_dict() for token in tokens], path)


def write_ast(ast: ASTNode, path: str | Path) -> None:
    dump_json(ast.to_dict(), path)


def write_instructions(code: list[Instruction], path: str | Path) -> None:
    text = "".join(f"{instruction.format()}\n" for instruction in code)
    _write_file(path, text)


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "")
    )


def _dot_label(node: ASTNode) -> str:
    detail = node.describe()
    return f"{node.kind}\n{detail}" if detail else node.kind


def ast_to_dot(ast: ASTNode) -> str:
    """生成 AST 的 Graphviz DOT 文本；节点按前序分配编号。"""
    lines: list[str] = [
        "digraph ast {",
        "  graph [rankdir=TB, bgcolor=white];",
        '  node [shape=box, style="rounded", fontname="Microsoft YaHei"];',
        '  edge [fontname="Microsoft YaHei", fontsize=9, color="#888888"];',
    ]
    identifiers: dict[int, str] = {}
    stack: list[tuple[ASTNode, str | None, str | None]] = [(ast, None, None)]
    while stack:
        current, parent_id, edge_label = stack.pop()
        key = id(current)
        if key not in identifiers:
            identifiers[key] = f"n{len(identifiers)}"
            lines.append(f'  {identifiers[key]} [label="{_escape(_dot_label(current))}"];')
        if parent_id is not None and edge_label is not None:
            lines.append(
                f'  {parent_id} -> {identifiers[key]} '
                f'[label="{_escape(edge_label)}"];'
            )
        for name, child in reversed(current.child_edges()):
            stack.append((child, identifiers[key], name))
    lines.append("}")
    return "\n".join(lines)


def write_ast_dot(ast: ASTNode, path: str | Path) -> None:
    write_dot(ast_to_dot(ast), path)


def _validate_token_dict(item: Any, index: int) -> Token:
    if not isinstance(item, dict):
        raise ValueError(f"tokens[{index}] 必须是对象")
    if set(item.keys()) != set(_TOKEN_KEYS):
        raise ValueError(
            f"tokens[{index}] 的键必须恰为 type、value、line、column"
        )
    token_type = item["type"]
    value = item["value"]
    line = item["line"]
    column = item["column"]

    if not isinstance(token_type, str) or (value is not None and not isinstance(value, str)):
        raise ValueError(f"tokens[{index}] 的 type 必须为字符串，value 必须为字符串或 null")
    if token_type not in TOKEN_TYPES:
        raise ValueError(f"tokens[{index}] 的 type 非法：{token_type!r}")
    if not isinstance(line, int) or isinstance(line, bool) or line < 1:
        raise ValueError(f"tokens[{index}] 的 line 必须是正整数")
    if not isinstance(column, int) or isinstance(column, bool) or column < 1:
        raise ValueError(f"tokens[{index}] 的 column 必须是正整数")

    if token_type == EOF:
        if value is not None:
            raise ValueError(f"tokens[{index}] 的 EOF 词素必须为 null")
    elif token_type == IDENT:
        if not is_identifier(value):
            raise ValueError(f"tokens[{index}] 的 IDENT 词素非法：{value!r}")
    elif token_type == NUMBER:
        if not isinstance(value, str) or not _NUMBER_RE.fullmatch(value):
            raise ValueError(f"tokens[{index}] 的 NUMBER 词素非法：{value!r}")
    else:
        fixed = TOKEN_LEXEMES[token_type]
        if value != fixed:
            raise ValueError(
                f"tokens[{index}] 的 {token_type} 词素应为 {fixed!r}，实际为 {value!r}"
            )

    return Token(token_type, value, line, column)


def read_tokens(path: str | Path) -> list[Token]:
    """读取 Token JSON；EOF 的数量和位置由 Parser.parse 校验。"""
    data = load_json(path)
    if not isinstance(data, list):
        raise ValueError("tokens.json 顶层必须是数组")
    return [_validate_token_dict(item, index) for index, item in enumerate(data)]


def read_ast(path: str | Path) -> Program:
    """读取 AST JSON，并检查根节点为 ``Program``。"""
    data = load_json(path)
    node = ASTNode.from_dict(data)
    if not isinstance(node, Program):
        raise ValueError("ast.json 的根节点必须是 Program")
    return node
