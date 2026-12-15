"""
文件名：ast_dot.py
功能：把 AST 导出为 Graphviz DOT 文本
渲染成图片命令:
	dot -Tpng output/<program>/ast.dot -o ast.png
"""

from __future__ import annotations

from pathlib import Path

from common.ast import ASTNode

__all__ = ["to_dot", "write_dot"]


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "")
    )


def _label(node: ASTNode) -> str:
    detail = node.describe()
    return f"{node.kind}\\n{detail}" if detail else node.kind

# 生成 DOT 文本
def to_dot(root: ASTNode, *, graph_name: str = "ast") -> str:

    lines: list[str] = [
        f"digraph {graph_name} {{",
        "  graph [rankdir=TB, bgcolor=white];",
        '  node [shape=box, style="rounded", fontname="Microsoft YaHei"];',
        '  edge [fontname="Microsoft YaHei", fontsize=9, color="#888888"];',
    ]

    identifiers: dict[int, str] = {}
    stack: list[tuple[ASTNode, str | None, str | None]] = [(root, None, None)]

    while stack:
        current, parent_identifier, edge_label = stack.pop()
        key = id(current)
        if key not in identifiers:
            identifiers[key] = f"n{len(identifiers)}"
            lines.append(
                f'  {identifiers[key]} [label="{_label(current)}"];'
            )
        if parent_identifier is not None and edge_label is not None:
            lines.append(
                f'  {parent_identifier} -> {identifiers[key]} '
                f'[label="{_escape(edge_label)}"];'
            )
        for name, child in reversed(current.child_edges()):
            stack.append((child, identifiers[key], name))

    lines.append("}")
    return "\n".join(lines)

# 把 DOT 写到文件，返回实际写入路径。
def write_dot(root: ASTNode, path: str | Path, *, graph_name: str = "ast") -> Path:

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(to_dot(root, graph_name=graph_name), encoding="utf-8")
    return target
