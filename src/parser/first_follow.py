"""FIRST / FOLLOW / nullable 集合计算（供 SLR(1) 与分析器报告使用）。"""

from __future__ import annotations

from .grammar import EOF_TERMINAL, Grammar

__all__ = [
    "nullable_set",
    "first_sets",
    "follow_sets",
    "first_of_sequence",
    "nullable_sequence",
    "format_first_follow",
]

Terminals = set[str]
FIRSTMap = dict[str, Terminals]
FOLLOWMap = dict[str, Terminals]


def nullable_set(grammar: Grammar) -> set[str]:
    """能推导出 ε 的非终结符集合（最小不动点）。"""
    nullable: set[str] = set()
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            if production.lhs in nullable:
                continue
            if all(
                not grammar.is_terminal(symbol) and symbol in nullable
                for symbol in production.rhs
            ):
                nullable.add(production.lhs)
                changed = True
    return nullable


def first_sets(grammar: Grammar, nullable: set[str] | None = None) -> FIRSTMap:
    """每个符号的 FIRST 集合；终结符的 FIRST 就是它自己。"""
    if nullable is None:
        nullable = nullable_set(grammar)

    first: FIRSTMap = {terminal: {terminal} for terminal in grammar.terminals}
    for nonterminal in grammar.nonterminals:
        first.setdefault(nonterminal, set())

    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            target = first[production.lhs]
            before = len(target)
            for symbol in production.rhs:
                target |= first[symbol]
                if grammar.is_terminal(symbol) or symbol not in nullable:
                    break
            if len(target) != before:
                changed = True
    return first


def follow_sets(
    grammar: Grammar,
    first: FIRSTMap | None = None,
    nullable: set[str] | None = None,
) -> FOLLOWMap:
    """每个非终结符的 FOLLOW 集合；``FOLLOW(开始符号)`` 含 ``$``。"""
    if nullable is None:
        nullable = nullable_set(grammar)
    if first is None:
        first = first_sets(grammar, nullable)

    follow: FOLLOWMap = {nonterminal: set() for nonterminal in grammar.nonterminals}
    follow[grammar.start].add(EOF_TERMINAL)

    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            for index, symbol in enumerate(production.rhs):
                if grammar.is_terminal(symbol):
                    continue
                tail = production.rhs[index + 1 :]
                target = follow[symbol]
                before = len(target)
                target |= first_of_sequence(tail, first, nullable)
                if nullable_sequence(tail, nullable):
                    target |= follow[production.lhs]
                if len(target) != before:
                    changed = True
    return follow


def first_of_sequence(
    sequence: tuple[str, ...],
    first: FIRSTMap,
    nullable: set[str],
) -> Terminals:
    """符号串的 FIRST 集合（不含 ε）。"""
    result: Terminals = set()
    for symbol in sequence:
        result |= first.get(symbol, {symbol})
        if symbol not in nullable:
            break
    return result


def nullable_sequence(sequence: tuple[str, ...], nullable: set[str]) -> bool:
    return all(symbol in nullable for symbol in sequence)


def format_first_follow(
    grammar: Grammar,
    first: FIRSTMap,
    follow: FOLLOWMap,
    nullable: set[str],
) -> str:
    """渲染 FIRST/FOLLOW 报告文本。"""
    lines: list[str] = ["== nullable（可推导出空串的非终结符）=="]
    lines.append("  " + (", ".join(sorted(nullable)) if nullable else "（无）"))
    lines.append("")
    lines.append("== FIRST ==")
    for nonterminal in grammar.nonterminal_order():
        members = ", ".join(
            grammar.display(symbol) for symbol in sorted(first[nonterminal])
        )
        lines.append(f"  FIRST({nonterminal}) = {{ {members} }}")
    lines.append("")
    lines.append("== FOLLOW ==")
    for nonterminal in grammar.nonterminal_order():
        members = ", ".join(
            grammar.display(symbol) for symbol in sorted(follow[nonterminal])
        )
        lines.append(f"  FOLLOW({nonterminal}) = {{ {members} }}")
    return "\n".join(lines)
