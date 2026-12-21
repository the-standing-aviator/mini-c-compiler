"""NFA → DFA 子集构造与 Hopcroft DFA 最小化。

* 子集构造（``build_dfa``）：ε 闭包 + move，得到确定有限自动机；
  一个 DFA 状态若对应多条规则的接受状态，按「优先级高者优先，
  同优先级文件顺序靠前者优先」选出唯一的接受规则；最高优先级并列且
  类型不同时报告规则冲突。
* 最小化（``minimize_dfa``）：Hopcroft 分割算法。先把缺失转移补到
  一个显式的死状态，划分结束后再删除死状态，使 DFA 重新成为部分自动机。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from common.errors import LexError

from .nfa import NFA
from .rules import LexRule, best_rule_key


@dataclass
class DFA:
    """确定性有限自动机。

    Attributes:
        start: 起始状态编号。
        transitions: ``transitions[state][symbol] = target``。
        accept: ``accept[state]`` 为该状态接受时对应的规则顺序号，
            不接受时为 ``None``。
        accept_key: 每个状态的接受类型与优先级 ``(type, priority)``，
            用于最小化的初始划分和生成器报告。
        state_count: 状态总数。
        alphabet: 该 DFA 使用的符号字母表（含特殊符号 OTHER）。
    """

    start: int
    transitions: dict[int, dict[str, int]]
    accept: list[int | None]
    state_count: int
    alphabet: frozenset[str]
    accept_key: list[tuple[str, int] | None] | None = None


def epsilon_closure(nfa: NFA, states: set[int] | frozenset[int]) -> frozenset[int]:
    """计算状态集合的 ε 闭包（DFS，含自身）。"""
    seen = set(states)
    stack = list(states)
    while stack:
        state = stack.pop()
        for target in nfa.states[state].epsilons:
            if target not in seen:
                seen.add(target)
                stack.append(target)
    return frozenset(seen)


def build_dfa(
    nfa: NFA,
    rules: list[LexRule],
    alphabet: frozenset[str] | None = None,
) -> DFA:
    """用子集构造法把 NFA 转为 DFA。

    Args:
        nfa: Thompson 构造得到的 NFA。
        rules: 规则列表，用于按优先级挑选接受规则。
        alphabet: 字母表；省略时取 NFA 所有边上出现过的符号。
    """
    if alphabet is None:
        symbols: set[str] = set()
        for state in nfa.states:
            for edge in state.transitions:
                symbols.update(edge.symbols)
        alphabet = frozenset(symbols)

    rule_by_order = {rule.order: rule for rule in rules}
    symbols = sorted(alphabet)

    # 预计算 move(state, symbol)：NFA 状态在该符号上能到达的状态集合
    move: dict[tuple[int, str], set[int]] = {}
    for state_id, state in enumerate(nfa.states):
        for edge in state.transitions:
            for symbol in edge.symbols:
                if symbol in alphabet:
                    move.setdefault((state_id, symbol), set()).add(edge.target)

    start_set = epsilon_closure(nfa, {nfa.start})
    subset_index: dict[frozenset[int], int] = {start_set: 0}
    subsets: list[frozenset[int]] = [start_set]
    transitions: dict[int, dict[str, int]] = {}
    accept: list[int | None] = []
    accept_key: list[tuple[str, int] | None] = []
    queue: deque[int] = deque([0])

    while queue:
        dfa_state = queue.popleft()
        current = subsets[dfa_state]
        row: dict[str, int] = {}

        for symbol in symbols:
            targets: set[int] = set()
            for nfa_state in current:
                targets.update(move.get((nfa_state, symbol), ()))
            if not targets:
                continue
            next_set = epsilon_closure(nfa, targets)
            next_id = subset_index.get(next_set)
            if next_id is None:
                next_id = len(subsets)
                subset_index[next_set] = next_id
                subsets.append(next_set)
                queue.append(next_id)
            row[symbol] = next_id

        transitions[dfa_state] = row

        accepting_orders = {
            nfa.states[nfa_state].accept_rule
            for nfa_state in current
            if nfa.states[nfa_state].accept_rule is not None
        }
        if accepting_orders:
            accepting_rules = [rule_by_order[order] for order in accepting_orders]
            max_priority = max(rule.priority for rule in accepting_rules)
            top_rules = [
                rule for rule in accepting_rules if rule.priority == max_priority
            ]
            top_types = {rule.token_type for rule in top_rules}
            if len(top_types) > 1:
                detail = "、".join(
                    f"{rule.token_type}(规则第 {rule.line} 行)"
                    for rule in sorted(top_rules, key=lambda item: item.line)
                )
                raise LexError(
                    f"最高优先级 {max_priority} 并列且类型不同：{detail}",
                    line=min(rule.line for rule in top_rules),
                    column=1,
                )
            best = max(accepting_rules, key=best_rule_key)
            accept.append(best.order)
            accept_key.append((best.token_type, best.priority))
        else:
            accept.append(None)
            accept_key.append(None)

    return DFA(
        start=0,
        transitions=transitions,
        accept=accept,
        state_count=len(subsets),
        alphabet=alphabet,
        accept_key=accept_key,
    )


def minimize_dfa(dfa: DFA) -> DFA:
    """用 Hopcroft 分割算法最小化 DFA。"""
    state_count = dfa.state_count
    alphabet = dfa.alphabet
    symbols = sorted(alphabet)

    if state_count == 0:
        return dfa

    # ---- 1. 补全为完全 DFA，显式加入死状态 -----------------------------
    dead = state_count
    total = state_count + 1
    complete: list[dict[str, int]] = []
    for state in range(state_count):
        existing = dfa.transitions.get(state, {})
        complete.append({symbol: existing.get(symbol, dead) for symbol in symbols})
    complete.append({symbol: dead for symbol in symbols})

    accept: list[int | None] = list(dfa.accept) + [None]

    # 反向转移，便于计算某个块在符号 c 上的原像（preimage）
    inverse: dict[str, dict[int, set[int]]] = {symbol: {} for symbol in alphabet}
    for state in range(total):
        for symbol, target in complete[state].items():
            inverse[symbol].setdefault(target, set()).add(state)

    # ---- 2. 初始划分：按接受类型与优先级分组（不接受为一组）------------
    if dfa.accept_key is not None:
        accept_groups: list[tuple[str, int] | None] = list(dfa.accept_key) + [None]
    else:
        accept_groups = list(accept)
    groups: dict[object, set[int]] = {}
    for state in range(total):
        groups.setdefault(accept_groups[state], set()).add(state)
    blocks: list[frozenset[int]] = [frozenset(g) for g in groups.values()]
    work: set[frozenset[int]] = set(blocks)

    # ---- 3. Hopcroft 分割 ----------------------------------------------
    while work:
        block_a = work.pop()
        for symbol in symbols:
            inv = inverse[symbol]
            preimage: set[int] = set()
            for target in block_a:
                preimage.update(inv.get(target, ()))
            if not preimage:
                continue
            x_set = frozenset(preimage)

            changed = False
            new_blocks: list[frozenset[int]] = []
            for block_y in blocks:
                intersection = block_y & x_set
                difference = block_y - x_set
                if intersection and difference:
                    changed = True
                    new_blocks.append(intersection)
                    new_blocks.append(difference)
                    if block_y in work:
                        work.discard(block_y)
                        work.add(intersection)
                        work.add(difference)
                    else:
                        work.add(
                            intersection
                            if len(intersection) <= len(difference)
                            else difference
                        )
                else:
                    new_blocks.append(block_y)
            if changed:
                blocks = new_blocks

    # ---- 4. 删除死状态块，构造最小化后的 DFA ---------------------------
    block_of: dict[int, int] = {}
    for index, block in enumerate(blocks):
        for state in block:
            block_of[state] = index

    dead_block = block_of[dead]
    start_block = block_of[dfa.start]

    # 极端情况：起始状态与死状态等价（语言为空）
    if start_block == dead_block:
        return DFA(
            start=0,
            transitions={},
            accept=[None],
            state_count=1,
            alphabet=alphabet,
            accept_key=[None] if dfa.accept_key is not None else None,
        )

    kept_blocks = sorted(
        (block for index, block in enumerate(blocks) if index != dead_block),
        key=min,
    )
    # 原块编号 -> 新状态编号
    block_id_to_new = {
        block_of[min(block)]: new_index
        for new_index, block in enumerate(kept_blocks)
    }

    new_transitions: dict[int, dict[str, int]] = {}
    new_accept: list[int | None] = []
    new_accept_key: list[tuple[str, int] | None] | None = (
        [] if dfa.accept_key is not None else None
    )
    for new_index, block in enumerate(kept_blocks):
        representative = min(block)
        row: dict[str, int] = {}
        for symbol in symbols:
            target_block = block_of[complete[representative][symbol]]
            if target_block == dead_block:
                continue
            row[symbol] = block_id_to_new[target_block]
        new_transitions[new_index] = row
        new_accept.append(accept[representative])
        if new_accept_key is not None:
            assert dfa.accept_key is not None
            new_accept_key.append(dfa.accept_key[representative])

    return DFA(
        start=block_id_to_new[start_block],
        transitions=new_transitions,
        accept=new_accept,
        state_count=len(kept_blocks),
        alphabet=alphabet,
        accept_key=new_accept_key,
    )
