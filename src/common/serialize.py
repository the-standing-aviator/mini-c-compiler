"""公共文件读写与序列化工具（契约 3.5 节）。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from common.ast import ASTNode, Program
from common.instruction import Instruction
from common.token import (
    EOF,
    IDENT,
    KEYWORDS,
    NUMBER,
    TOKEN_LEXEMES,
    TOKEN_TYPES,
    Token,
)

__all__ = [
    "dump_json",
    "load_json",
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

_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_NUMBER_RE = re.compile(r"^[0-9]+$")
_TOKEN_KEYS = frozenset({"type", "value", "line", "column"})


def _write_file(path: str | Path, text: str) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def dump_json(obj: Any, path: str | Path) -> None:
    """把对象写成 UTF-8、``ensure_ascii=False``、2 空格缩进的 JSON 文件。"""
    text = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    _write_file(path, text)


def load_json(path: str | Path) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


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
    return f"{node.kind}\\n{detail}" if detail else node.kind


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

    if not isinstance(token_type, str) or token_type not in TOKEN_TYPES:
        raise ValueError(f"tokens[{index}] 的 type 非法：{token_type!r}")
    if not isinstance(line, int) or isinstance(line, bool) or line < 1:
        raise ValueError(f"tokens[{index}] 的 line 必须是正整数")
    if not isinstance(column, int) or isinstance(column, bool) or column < 1:
        raise ValueError(f"tokens[{index}] 的 column 必须是正整数")

    if token_type == EOF:
        if value is not None:
            raise ValueError(f"tokens[{index}] 的 EOF 词素必须为 null")
    elif token_type == IDENT:
        if (
            not isinstance(value, str)
            or not _IDENT_RE.match(value)
            or value in KEYWORDS
        ):
            raise ValueError(f"tokens[{index}] 的 IDENT 词素非法：{value!r}")
    elif token_type == NUMBER:
        if not isinstance(value, str) or not _NUMBER_RE.match(value):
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
