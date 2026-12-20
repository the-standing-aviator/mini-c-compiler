"""Thompson 构造：正规式 → NFA。

采用带字符集边的 Thompson NFA：每条非 ε 边的标签是一个字符集合
（如 ``[a-zA-Z0-9_]`` 对应的字符集合），而不是逐个字符拆边。
这样既减少状态/边数量，也方便后面直接导出 Graphviz 图。

NFA 接受状态记录它所属规则在规则文件中的顺序 ``accept_rule``，
用于后续子集构造时处理最长匹配/优先级。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .regex import (
    Alt,
    Charset,
    Concat,
    Empty,
    Optional,
    Plus,
    RegexNode,
    Star,
)
from .rules import LexRule


@dataclass(frozen=True)
class NFAEdge:
    """一条带字符集标签的 NFA 边。"""

    symbols: frozenset[str]
    target: int
    label: str = ""


@dataclass
class NFAState:
    """NFA 状态。"""

    transitions: list[NFAEdge] = field(default_factory=list)
    epsilons: list[int] = field(default_factory=list)
    accept_rule: int | None = None


class NFA:
    """NFA 容器。"""

    def __init__(self) -> None:
        self.states: list[NFAState] = []
        self.start: int = 0

    def new_state(self) -> int:
        self.states.append(NFAState())
        return len(self.states) - 1

    def add_edge(
        self,
        source: int,
        symbols: frozenset[str],
        target: int,
        label: str = "",
    ) -> None:
        if not symbols:
            return
        self.states[source].transitions.append(
            NFAEdge(frozenset(symbols), target, label)
        )

    def add_epsilon(self, source: int, target: int) -> None:
        self.states[source].epsilons.append(target)

    @property
    def state_count(self) -> int:
        return len(self.states)


class ThompsonBuilder:
    """把正规式语法树转换为 NFA 片段的构造器。"""

    def __init__(self, nfa: NFA, alphabet: frozenset[str]) -> None:
        self.nfa = nfa
        self.alphabet = alphabet

    def build(self, node: RegexNode) -> tuple[int, int]:
        """返回该语法树对应片段的 (起始状态, 接受状态)。"""
        if isinstance(node, Empty):
            s = self.nfa.new_state()
            return s, s

        if isinstance(node, Charset):
            start = self.nfa.new_state()
            end = self.nfa.new_state()
            if node.negated:
                symbols = self.alphabet - node.chars
            else:
                symbols = frozenset(node.chars) & self.alphabet
            self.nfa.add_edge(start, symbols, end, node.label)
            return start, end

        if isinstance(node, Concat):
            fragments = [self.build(part) for part in node.parts]
            for (_, end), (next_start, _) in zip(fragments, fragments[1:]):
                self.nfa.add_epsilon(end, next_start)
            return fragments[0][0], fragments[-1][1]

        if isinstance(node, Alt):
            start = self.nfa.new_state()
            end = self.nfa.new_state()
            for option in node.options:
                option_start, option_end = self.build(option)
                self.nfa.add_epsilon(start, option_start)
                self.nfa.add_epsilon(option_end, end)
            return start, end

        if isinstance(node, Star):
            start = self.nfa.new_state()
            end = self.nfa.new_state()
            child_start, child_end = self.build(node.child)
            self.nfa.add_epsilon(start, child_start)
            self.nfa.add_epsilon(start, end)
            self.nfa.add_epsilon(child_end, child_start)
            self.nfa.add_epsilon(child_end, end)
            return start, end

        if isinstance(node, Plus):
            start = self.nfa.new_state()
            end = self.nfa.new_state()
            child_start, child_end = self.build(node.child)
            self.nfa.add_epsilon(start, child_start)
            self.nfa.add_epsilon(child_end, child_start)
            self.nfa.add_epsilon(child_end, end)
            return start, end

        if isinstance(node, Optional):
            start = self.nfa.new_state()
            end = self.nfa.new_state()
            child_start, child_end = self.build(node.child)
            self.nfa.add_epsilon(start, child_start)
            self.nfa.add_epsilon(start, end)
            self.nfa.add_epsilon(child_end, end)
            return start, end

        raise TypeError(f"未知的正规式节点类型：{type(node).__name__}")


def build_nfa(rules: list[LexRule], alphabet: frozenset[str]) -> NFA:
    """为全部词法规则构造一个合并的 NFA。

    合并方式：新建一个全局起始状态，用 ε 边连向各规则片段的起始状态；
    每条规则的片段接受状态记录 ``accept_rule``（规则顺序号）。
    """
    nfa = NFA()
    start = nfa.new_state()
    nfa.start = start

    builder = ThompsonBuilder(nfa, alphabet)
    for rule in rules:
        rule_start, rule_end = builder.build(rule.regex)
        nfa.add_epsilon(start, rule_start)
        nfa.states[rule_end].accept_rule = rule.order

    return nfa
