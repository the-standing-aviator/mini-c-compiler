"""
文件名：first_follow.py
功能：计算文法中各非终结符的对应FIRST/FOLLOW集合，以及获得能推导出eps的非终结符集合nullable
FIRST 集合里不包含eps
"""

from __future__ import annotations

# 文法解析模块
from parser.grammar import EOF_TERMINAL, Grammar

__all__ = [
    "nullable_set",			# 计算能推导出eps的非终结符集合
    "first_sets",			# 计算每个终结符的FIRST集合
    "follow_sets",			# 计算每个终结符的FOLLOW集合
    "first_of_sequence",	# 计算给定字符串的FIRST集合
    "nullable_sequence",	# 判断给定符号串能否推出eps
    "format_first_follow",  # 日志渲染接口
]

# 终结符集合
Terminals = set[str]
# 各终结符的FIRST集合列表
FIRSTMap = dict[str, Terminals]
# 各终结符的FOLLOW集合列表
FOLLOWMap = dict[str, Terminals]

# 计算能推导出eps的非终结符集合接口
"""
对每条产生式A->rhs：
	如果A已经在nullable里，跳过
	否则检查rhs中每个符号,如果：
		不是终结符
		已经在nullable里
	被全部满足，说明A能推出eps，把A加入nullable
	如果nullable不再新增，则结束
"""
def nullable_set(grammar: Grammar) -> set[str]:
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
    
    
# 计算每个终结符的FIRST集合
"""
对每条产生式A->X1X2...Xn：
	取 target = first[A]
	从左到右扫描rhs的每个符号symbol：
		把first[symbol]合并到first[A]；
		如果symbol是终结符，或者symbol不是可空非终结符，就停止扫描，否则继续
	如果所有first[A]大小未改变，则结束
"""
def first_sets(grammar: Grammar, nullable: set[str] | None = None) -> FIRSTMap:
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

# 计算每个终结符的FOLLOW集合
"""
对每条产生式A->...Btail...，扫描右部每个符号：
	如果symbol是终结符，跳过
	否则symbol是非终结符B，取它后面的符号串tail=rhs[index+1:]；
	把FIRST(tail)加入 FOLLOW(B)；
	如果tail能推出eps，把FOLLOW(A)加入FOLLOW(B)；
	如果所有FOLLOW(B)不变，则结束
"""
def follow_sets(
    grammar: Grammar,
    first: FIRSTMap | None = None,
    nullable: set[str] | None = None,
) -> FOLLOWMap:
    
    if nullable is None:
        nullable = nullable_set(grammar)
    if first is None:
        first = first_sets(grammar, nullable)
    # 初始为起始符的FOLLOW集合添加结束符EOF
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

# 求给定符号串的FIRST集合
def first_of_sequence(
    sequence: tuple[str, ...],
    first: FIRSTMap,
    nullable: set[str],
) -> Terminals:
    result: Terminals = set()
    for symbol in sequence:
        result |= first.get(symbol, {symbol})
        if symbol not in nullable:
            break
    return result

# 判断给定符号串能否推出eps
def nullable_sequence(sequence: tuple[str, ...], nullable: set[str]) -> bool:
    return all(symbol in nullable for symbol in sequence)

# 把FIRST/FOLLOW集合渲染成日志文本
def format_first_follow(
    grammar: Grammar,
    first: FIRSTMap,
    follow: FOLLOWMap,
    nullable: set[str],
) -> str:
    lines: list[str] = ["== nullable（可推导出空字符的非终结符）=="]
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
