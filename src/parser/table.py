"""SLR(1) 分析表构造（契约 5 节、docs/design.md「SLR(1) 构造」）。

算法：
1. 在内存中增加第 0 条产生式 ``S' -> S``，保留任务书 1..37 的编号；
2. 计算 FIRST/FOLLOW 与 LR(0) 项目集规范族；
3. 构造 ACTION/GOTO 表。

唯一允许的冲突是任务书产生式 (16) 在 ``else`` 上的移进/归约冲突，
按契约优先移进并记录；其他冲突收集后抛 ``ParseError``。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import ParseError
from .first_follow import (
    FIRSTMap,
    FOLLOWMap,
    first_sets,
    follow_sets,
    nullable_set,
)
from .grammar import EOF_TERMINAL, Grammar, Production

__all__ = [
    "Item",
    "ShiftAction",
    "ReduceAction",
    "AcceptAction",
    "Conflict",
    "SLRTable",
    "build_slr_table",
    "format_lr0_items",
    "format_conflicts",
]


@dataclass(frozen=True)
class Item:
    """LR(0) 项目：产生式 + 圆点位置。"""

    production: Production
    dot: int = 0

    def symbol_after_dot(self) -> str | None:
        if self.dot < len(self.production.rhs):
            return self.production.rhs[self.dot]
        return None

    def __str__(self) -> str:
        parts = list(self.production.rhs)
        parts.insert(self.dot, "·")
        return f"{self.production.lhs} -> {' '.join(parts)}"


@dataclass(frozen=True)
class ShiftAction:
    to: int


@dataclass(frozen=True)
class ReduceAction:
    prod: int


@dataclass(frozen=True)
class AcceptAction:
    pass


ParseAction = ShiftAction | ReduceAction | AcceptAction


@dataclass(frozen=True)
class Conflict:
    """一处被消解（或被报告）的冲突。"""

    state: int
    symbol: str
    kind: str
    prod: int | None = None
    resolved: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "state": self.state,
            "symbol": self.symbol,
            "kind": self.kind,
            "prod": self.prod,
            "resolved": self.resolved,
        }

    def __str__(self) -> str:
        prod_text = f"产生式 {self.prod}" if self.prod is not None else "产生式 -"
        resolution = f"，决议 {self.resolved}" if self.resolved else ""
        return (
            f"状态 {self.state}，符号 {self.symbol}：{self.kind}，"
            f"{prod_text}{resolution}"
        )


@dataclass
class SLRTable:
    """SLR(1) 分析表及其生成过程数据。"""

    grammar: Grammar
    action: dict[int, dict[str, ParseAction]]
    goto: dict[int, dict[str, int]]
    states: list[tuple[Item, ...]]
    transitions: dict[tuple[int, str], int]
    first: FIRSTMap
    follow: FOLLOWMap
    nullable: set[str]
    conflicts: list[Conflict]
    augmented_start: str
    augmented_production: Production
    production_by_id: dict[int, Production] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        """生成 ``parse_table.json`` 的结构。"""
        terminal_order = self.grammar.terminal_order()
        nonterminal_order = self.grammar.nonterminal_order()
        actions: dict[str, dict[str, object]] = {}
        gotos: dict[str, dict[str, int]] = {}
        for state_index in range(len(self.states)):
            state_actions = self.action.get(state_index, {})
            actions[str(state_index)] = {
                symbol: _action_to_dict(state_actions[symbol])
                for symbol in terminal_order
                if symbol in state_actions
            }
            state_goto = self.goto.get(state_index, {})
            gotos[str(state_index)] = {
                symbol: state_goto[symbol]
                for symbol in nonterminal_order
                if symbol in state_goto
            }
        return {
            "kind": "SLR(1)",
            "terminals": terminal_order,
            "nonterminals": nonterminal_order,
            "productions": [
                {
                    "id": production.index,
                    "lhs": production.lhs,
                    "rhs": list(production.rhs),
                }
                for production in self.grammar.productions
            ],
            "action": actions,
            "goto": gotos,
            "conflicts": [conflict.to_dict() for conflict in self.conflicts],
        }


def _action_to_dict(action: ParseAction) -> dict[str, object]:
    if isinstance(action, ShiftAction):
        return {"action": "shift", "to": action.to}
    if isinstance(action, ReduceAction):
        return {"action": "reduce", "prod": action.prod}
    return {"action": "accept"}


def build_slr_table(grammar: Grammar) -> SLRTable:
    """构造 SLR(1) 分析表；无法消解的冲突抛 ``ParseError``。"""
    nullable = nullable_set(grammar)
    first = first_sets(grammar, nullable)
    follow = follow_sets(grammar, first, nullable)

    start_marker = "S'"
    while start_marker in grammar.nonterminals:
        start_marker += "'"
    augmented = Production(index=0, lhs=start_marker, rhs=(grammar.start,))

    by_lhs: dict[str, list[Production]] = {
        nonterminal: grammar.productions_for(nonterminal)
        for nonterminal in grammar.nonterminals
    }
    by_lhs[start_marker] = [augmented]

    def closure(items: set[Item]) -> frozenset[Item]:
        result = set(items)
        stack = list(result)
        while stack:
            item = stack.pop()
            symbol = item.symbol_after_dot()
            if symbol is None or grammar.is_terminal(symbol):
                continue
            for production in by_lhs.get(symbol, ()):  # type: ignore[arg-type]
                new_item = Item(production, 0)
                if new_item not in result:
                    result.add(new_item)
                    stack.append(new_item)
        return frozenset(result)

    def goto(items: frozenset[Item], symbol: str) -> frozenset[Item]:
        moved = {
            Item(item.production, item.dot + 1)
            for item in items
            if item.symbol_after_dot() == symbol
        }
        return closure(moved) if moved else frozenset()

    start_items = closure({Item(augmented, 0)})
    states: list[frozenset[Item]] = [start_items]
    state_index: dict[frozenset[Item], int] = {start_items: 0}
    transitions: dict[tuple[int, str], int] = {}

    index = 0
    while index < len(states):
        items = states[index]
        symbol_set = {
            symbol
            for item in items
            if (symbol := item.symbol_after_dot()) is not None
        }
        # 先按非终结符出现顺序、再按终结符出现顺序处理转移，
        # 使状态编号稳定（并与设计文档示例的编号方式一致）。
        symbols = [
            symbol for symbol in grammar.nonterminal_order() if symbol in symbol_set
        ]
        symbols.extend(
            symbol for symbol in grammar.terminal_order() if symbol in symbol_set
        )
        symbols.extend(sorted(symbol_set - set(symbols)))
        for symbol in symbols:
            target = goto(items, symbol)
            if not target:
                continue
            target_index = state_index.get(target)
            if target_index is None:
                target_index = len(states)
                state_index[target] = target_index
                states.append(target)
            transitions[(index, symbol)] = target_index
        index += 1

    action: dict[int, dict[str, ParseAction]] = {
        state_index: {} for state_index in range(len(states))
    }
    goto_table: dict[int, dict[str, int]] = {
        state_index: {} for state_index in range(len(states))
    }

    for (state_index, symbol), target_index in transitions.items():
        if grammar.is_terminal(symbol):
            action[state_index][symbol] = ShiftAction(target_index)
        else:
            goto_table[state_index][symbol] = target_index

    conflicts: list[Conflict] = []
    unresolved: list[str] = []

    for state_index, items in enumerate(states):
        reduce_prods: dict[str, list[int]] = {}
        shift_prods: dict[str, list[int]] = {}
        has_accept = False
        for item in items:
            next_symbol = item.symbol_after_dot()
            if next_symbol is not None and grammar.is_terminal(next_symbol):
                shift_prods.setdefault(next_symbol, []).append(item.production.index)
            if item.dot != len(item.production.rhs):
                continue
            if item.production.index == 0:
                has_accept = True
                continue
            for terminal in follow[item.production.lhs]:
                reduce_prods.setdefault(terminal, []).append(item.production.index)

        state_action = action[state_index]
        symbols = set(state_action) | set(reduce_prods)
        if has_accept:
            symbols.add(EOF_TERMINAL)

        for symbol in sorted(symbols):
            shift = state_action.get(symbol)
            prods = sorted(set(reduce_prods.get(symbol, [])))
            accept_here = has_accept and symbol == EOF_TERMINAL

            if accept_here:
                if shift is not None or prods:
                    unresolved.append(
                        f"状态 {state_index}，符号 {symbol}：accept 与其他动作冲突"
                    )
                else:
                    state_action[symbol] = AcceptAction()
                continue

            if shift is not None and prods:
                if (
                    isinstance(shift, ShiftAction)
                    and prods == [16]
                    and symbol == "else"
                ):
                    conflicts.append(
                        Conflict(
                            state=state_index,
                            symbol=symbol,
                            kind="shift/reduce",
                            prod=16,
                            resolved="shift",
                        )
                    )
                    # 保留已经写入的 ShiftAction
                else:
                    shift_ids = sorted(set(shift_prods.get(symbol, [])))
                    unresolved.append(
                        f"状态 {state_index}，符号 {symbol}：shift/reduce，"
                        f"shift 产生式 {', '.join(map(str, shift_ids))}，"
                        f"reduce 产生式 {', '.join(map(str, prods))}"
                    )
            elif shift is not None:
                # 已经写入 shift
                continue
            elif len(prods) > 1:
                unresolved.append(
                    f"状态 {state_index}，符号 {symbol}：reduce/reduce，"
                    f"产生式 {', '.join(map(str, prods))}"
                )
            elif len(prods) == 1:
                state_action[symbol] = ReduceAction(prods[0])

    if unresolved:
        detail = "\n  ".join(unresolved)
        raise ParseError(
            "文法不是 SLR(1)：以下冲突无法消解，涉及的产生式编号见各条：\n  "
            + detail
        )

    production_by_id = {production.index: production for production in grammar.productions}
    production_by_id[0] = augmented
    return SLRTable(
        grammar=grammar,
        action=action,
        goto=goto_table,
        states=[tuple(sorted(state, key=lambda it: (it.production.index, it.dot))) for state in states],
        transitions=transitions,
        first=first,
        follow=follow,
        nullable=nullable,
        conflicts=conflicts,
        augmented_start=start_marker,
        augmented_production=augmented,
        production_by_id=production_by_id,
    )


def format_lr0_items(table: SLRTable) -> str:
    """渲染 LR(0) 项目集族与 GOTO 的可读文本。"""
    lines: list[str] = [
        f"LR(0) 项目集族与 GOTO：{len(table.states)} 个状态"
    ]
    for state_index, items in enumerate(table.states):
        lines.append("")
        lines.append(f"I{state_index}:")
        for item in items:
            lines.append(f"  {item}")
        transitions = sorted(
            (symbol, target)
            for (source, symbol), target in table.transitions.items()
            if source == state_index
        )
        for symbol, target in transitions:
            kind = "移进" if table.grammar.is_terminal(symbol) else "GOTO"
            lines.append(f"  {kind}(I{state_index}, {symbol}) = I{target}")
    return "\n".join(lines)


def format_conflicts(conflicts: list[Conflict]) -> str:
    """渲染 ``parse_conflicts.txt``。无冲突时写“无冲突”。"""
    if not conflicts:
        return "无冲突"
    lines = [f"冲突数：{len(conflicts)}"]
    lines.extend(str(conflict) for conflict in conflicts)
    return "\n".join(lines)
