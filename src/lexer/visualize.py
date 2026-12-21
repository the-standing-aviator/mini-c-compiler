"""NFA / DFA 的 Graphviz DOT 可视化。

输出的 ``.dot`` 文件可直接用 Graphviz 转换：

    dot -Tpng nfa.dot -o nfa.png
    dot -Tpng dfa.dot -o dfa.png
    dot -Tpng dfa_minimized.dot -o dfa_minimized.png
"""

from __future__ import annotations

from .dfa import DFA
from .nfa import NFA
from .regex import OTHER


def _dot_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def _symbol_label(ch: str) -> str:
    if ch == " ":
        return "SP"
    if ch == "\n":
        return "\\n"
    if ch == "\t":
        return "\\t"
    if ch == "\r":
        return "\\r"
    return ch


def format_symbols(symbols: frozenset[str] | set[str]) -> str:
    """把字符集合压缩成适合显示在边标签上的文本。"""
    real = sorted(ch for ch in symbols if ch != OTHER)
    parts: list[str] = []
    index = 0
    while index < len(real):
        end = index
        while end + 1 < len(real) and ord(real[end + 1]) == ord(real[end]) + 1:
            end += 1
        if end > index:
            parts.append(f"{_symbol_label(real[index])}-{_symbol_label(real[end])}")
        else:
            parts.append(_symbol_label(real[index]))
        index = end + 1
    if OTHER in symbols:
        parts.append("other")
    return " ".join(parts) if parts else "∅"


def _state_label(state: int, accept_rule: int | None, rule_names: dict[int, str] | None) -> str:
    if accept_rule is None:
        return str(state)
    if rule_names and accept_rule in rule_names:
        return f"{state}\n[{rule_names[accept_rule]}]"
    return f"{state}\n#{accept_rule}"


def nfa_to_dot(
    nfa: NFA,
    graph_name: str = "NFA",
    rule_names: dict[int, str] | None = None,
) -> str:
    """生成 NFA 的 DOT 文本。"""
    lines = [
        f'digraph "{_dot_escape(graph_name)}" {{',
        '    graph [rankdir=LR, charset="UTF-8"];',
        '    node [shape=circle, fontname="Courier"];',
        '    edge [fontname="Courier"];',
        '    "__start" [shape=point, label=""];',
        f'    "__start" -> "s{nfa.start}";',
    ]

    for state_id, state in enumerate(nfa.states):
        shape = "doublecircle" if state.accept_rule is not None else "circle"
        label = _state_label(state_id, state.accept_rule, rule_names)
        lines.append(
            f'    "s{state_id}" [shape={shape}, label="{_dot_escape(label)}"];'
        )

    # 合并同一对状态之间的边标签，避免图中出现大量平行边
    edges: dict[tuple[int, int], list[str]] = {}

    def add_edge(source: int, target: int, label: str) -> None:
        bucket = edges.setdefault((source, target), [])
        if label not in bucket:
            bucket.append(label)

    for state_id, state in enumerate(nfa.states):
        for target in state.epsilons:
            add_edge(state_id, target, "ε")
        for edge in state.transitions:
            label = edge.label or format_symbols(edge.symbols)
            add_edge(state_id, edge.target, label)

    for (source, target), labels in sorted(edges.items()):
        text = " | ".join(labels)
        lines.append(
            f'    "s{source}" -> "s{target}" [label="{_dot_escape(text)}"];'
        )

    lines.append("}")
    return "\n".join(lines) + "\n"


def dfa_to_dot(
    dfa: DFA,
    graph_name: str = "DFA",
    rule_names: dict[int, str] | None = None,
) -> str:
    """生成 DFA 的 DOT 文本（按目标状态合并转移边）。"""
    lines = [
        f'digraph "{_dot_escape(graph_name)}" {{',
        '    graph [rankdir=LR, charset="UTF-8"];',
        '    node [shape=circle, fontname="Courier"];',
        '    edge [fontname="Courier"];',
        '    "__start" [shape=point, label=""];',
        f'    "__start" -> "s{dfa.start}";',
    ]

    for state_id in range(dfa.state_count):
        accept_rule = dfa.accept[state_id]
        shape = "doublecircle" if accept_rule is not None else "circle"
        label = _state_label(state_id, accept_rule, rule_names)
        lines.append(
            f'    "s{state_id}" [shape={shape}, label="{_dot_escape(label)}"];'
        )

    edges: dict[tuple[int, int], frozenset[str]] = {}
    for source in range(dfa.state_count):
        row = dfa.transitions.get(source, {})
        by_target: dict[int, set[str]] = {}
        for symbol, target in row.items():
            by_target.setdefault(target, set()).add(symbol)
        for target, symbols in by_target.items():
            key = (source, target)
            edges[key] = edges.get(key, frozenset()) | frozenset(symbols)

    for (source, target), symbols in sorted(edges.items()):
        label = format_symbols(symbols)
        lines.append(
            f'    "s{source}" -> "s{target}" [label="{_dot_escape(label)}"];'
        )

    lines.append("}")
    return "\n".join(lines) + "\n"
