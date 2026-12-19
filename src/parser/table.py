"""
文件名：table.py
功能：构造LL(1)预测分析表，以及对特殊冲突进行检测与处理。

冲突处理：
1. FIRST-FOLLOW 冲突：
       if_tail ::= "else" stmt | eps 
   该语法会在 (if_tail, "else") 格子上产生冲突。
   解决方案：优先移进，当else同时属于某备选式的FIRST与含备选式的FOLLOW时，保留FIRST命中的产生式，同时实现了else与最近的未匹配if配对。
2. FIRST-FIRST 冲突：若冲突双方都属于FIRST命中，即两个非eps备选式首符相同，直接报错,说明未充分提取左公因子。

"""

from __future__ import annotations
from dataclasses import dataclass
# 异常处理模块
from parser.errors import ParserConfigError
# FIRST、FOLLOW构造模块
from parser.first_follow import (
    FIRSTMap,
    FOLLOWMap,
    first_of_sequence,
    nullable_sequence,
)
# 文法解析模块
from parser.grammar import Grammar, Production


__all__ = [
    "Conflict", 		# 冲突记录类
    "build_table", 		# 接口函数1：构造预测分析表
    "format_table", 	# 接口函数2：渲染预测分析表的接口
    "Table"				# 生成的预测分析表
]

# 预测分析表
Table = dict[tuple[str, str], Production]

# 冲突类，用于记录填表时会发生的冲突
@dataclass(frozen=True)
class Conflict:

    nonterminal: str   
    terminal: str
    kept: Production
    dropped: Production
    resolution: str

    def __str__(self) -> str:
        return (
            f"({self.nonterminal}, {self.terminal}) 冲突：保留 {self.kept}，"
            f"舍弃 {self.dropped}（{self.resolution}）"
        )

#构造预测分析表，返回分析表以及解决的冲突列表

def build_table(
    grammar: Grammar,
    first: FIRSTMap,
    nullable: set[str],
    follow: FOLLOWMap,
) -> tuple[Table, list[Conflict]]:

    table: Table = {}
    conflicts: list[Conflict] = []
    hard: list[str] = []

    def starts_with(production: Production, terminal: str) -> bool:
        return terminal in first_of_sequence(production.rhs, first, nullable)

    for production in grammar.productions:
        candidates: list[str] = list(
            first_of_sequence(production.rhs, first, nullable)
        )
        if nullable_sequence(production.rhs, nullable):
            candidates.extend(follow[production.lhs])

        for terminal in candidates:
            key = (production.lhs, terminal)
            existing = table.get(key)
            if existing is None or existing.index == production.index:
                table[key] = production
                continue

            if starts_with(production, terminal) and not starts_with(existing, terminal):
                # 优先移进：新产生式真正以该终结符开头，旧的是靠 eps 进来的
                table[key] = production
                conflicts.append(
                    Conflict(
                        nonterminal=production.lhs,
                        terminal=grammar.display(terminal),
                        kept=production,
                        dropped=existing,
                        resolution="优先 FIRST 命中（移进优先，等价于 else 就近匹配）",
                    )
                )
            elif starts_with(existing, terminal) and not starts_with(
                production, terminal
            ):
                conflicts.append(
                    Conflict(
                        nonterminal=production.lhs,
                        terminal=grammar.display(terminal),
                        kept=existing,
                        dropped=production,
                        resolution="优先 FIRST 命中（移进优先，等价于 else 就近匹配）",
                    )
                )
            else:
                hard.append(
                    f"({production.lhs}, {grammar.display(terminal)})："
                    f"{existing} 与 {production}"
                )
    if hard:
        detail = "\n  ".join(hard)
        raise ParserConfigError(
            "文法不是 LL(1)：以下单元格有两个都以该终结符开头的候选产生式，"
            "需要提取左公因子或改写文法层次：\n  " + detail
        )

    return table, conflicts
# 渲染预测分析表的接口
def format_table(
    grammar: Grammar,
    table: Table,
    *,
    max_cell: int = 28,
) -> str:
    columns = sorted(grammar.terminals)
    header = ["非终结符"] + [grammar.display(column) for column in columns]
    rows: list[list[str]] = []

    for nonterminal in grammar.nonterminal_order():
        row = [nonterminal]
        for terminal in columns:
            production = table.get((nonterminal, terminal))
            if production is None:
                cell = ""
            else:
                cell = " ".join(production.rhs) if production.rhs else "eps"
            if len(cell) > max_cell:
                cell = cell[: max_cell - 1] + "…"
            row.append(cell)
        rows.append(row)

    widths = [len(header[i]) for i in range(len(header))]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def render(row: list[str]) -> str:
        return " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row))

    lines = [render(header), "-+-".join("-" * width for width in widths)]
    lines.extend(render(row) for row in rows)
    return "\n".join(lines)
