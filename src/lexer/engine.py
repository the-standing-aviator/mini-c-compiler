"""词法分析器（扫描器）实现。

对外接口按 docs/interface_contract.md v0.3 §4 定义：

    lexer = build_lexer("rules/lex_rules.txt")
    tokens = lexer.tokenize(source)

构造阶段读取规则文件、构造并最小化 DFA；扫描阶段只使用 DFA。
"""

from __future__ import annotations

from pathlib import Path

from common.token import EOF, Token

from .dfa import DFA, build_dfa, minimize_dfa
from .errors import LexError
from .nfa import NFA, build_nfa
from .regex import OTHER, build_alphabet
from .rules import LexRule, load_rules


def _advance_position(text: str, line: int, column: int) -> tuple[int, int]:
    """按文本中的换行更新 (行号, 列号)。

    ``\\n``、``\\r\\n``、``\\r`` 各算一次换行；Tab 和其他字符各算 1 列。
    """
    index = 0
    length = len(text)
    while index < length:
        ch = text[index]
        if ch == "\r":
            index += 1
            if index < length and text[index] == "\n":
                index += 1
            line += 1
            column = 1
        elif ch == "\n":
            index += 1
            line += 1
            column = 1
        else:
            index += 1
            column += 1
    return line, column


class Lexer:
    """Mini-C 词法分析器。

    构造时读取规则文件并建立自动机；``tokenize`` 可重复调用，
    每次调用只依赖 DFA 状态，不重新读取规则文件。

    Attributes:
        rules_path: 规则文件路径。
        rules: 规则列表（按文件顺序）。
        alphabet: 基础字母表（含特殊符号 OTHER）。
        nfa: Thompson 构造得到的 NFA。
        dfa: 子集构造得到的 DFA（最小化前）。
        minimized_dfa: Hopcroft 最小化后的 DFA（扫描时使用）。
    """

    def __init__(self, rules_path: str | Path) -> None:
        self.rules_path = Path(rules_path)
        self.rules: list[LexRule] = load_rules(self.rules_path)
        self._rule_by_order: dict[int, LexRule] = {
            rule.order: rule for rule in self.rules
        }

        self.alphabet: frozenset[str] = build_alphabet(
            [rule.regex for rule in self.rules]
        )
        self.nfa: NFA = build_nfa(self.rules, self.alphabet)
        self.dfa: DFA = build_dfa(self.nfa, self.rules)
        self.minimized_dfa: DFA = minimize_dfa(self.dfa)

    # -- 扫描 -------------------------------------------------------------

    def tokenize(self, source: str, source_name: str = "<input>") -> list[Token]:
        """把源代码扫描为 Token 列表。

        Args:
            source: 源代码文本。
            source_name: 源文件名，用于诊断信息（当前不改变错误格式）。

        Returns:
            按代码顺序排列的 Token 列表，最后一个元素固定为 EOF。

        Raises:
            LexError: 遇到无法识别的字符。
        """
        dfa = self.minimized_dfa
        alphabet = self.alphabet
        tokens: list[Token] = []

        pos = 0
        line = 1
        column = 1
        length = len(source)

        while pos < length:
            # 跳过空格、Tab 和换行（\n、\r\n、\r 各算一次换行）
            ch = source[pos]
            if ch in " \t":
                column += 1
                pos += 1
                continue
            if ch == "\r":
                pos += 1
                if pos < length and source[pos] == "\n":
                    pos += 1
                line += 1
                column = 1
                continue
            if ch == "\n":
                pos += 1
                line += 1
                column = 1
                continue

            start_line = line
            start_column = column
            start_pos = pos

            state = dfa.start
            cursor = pos
            last_accept: tuple[int, int] | None = None

            # 最大匹配：沿 DFA 一直走，记录最后一次到达接受状态的位置
            while cursor < length:
                current_char = source[cursor]
                symbol = current_char if current_char in alphabet else OTHER
                next_state = dfa.transitions.get(state, {}).get(symbol)
                if next_state is None:
                    break
                state = next_state
                cursor += 1
                rule_order = dfa.accept[state]
                if rule_order is not None:
                    last_accept = (cursor, rule_order)

            if last_accept is None:
                raise LexError(
                    f"无法识别的字符 {ch!r}", line, column, lexeme=ch
                )

            end_pos, rule_order = last_accept
            rule = self._rule_by_order[rule_order]

            lexeme = source[pos:end_pos]
            line, column = _advance_position(lexeme, line, column)
            pos = end_pos

            tokens.append(
                Token(
                    type=rule.token_type,
                    value=lexeme,
                    line=start_line,
                    column=start_column,
                )
            )

        tokens.append(Token(type=EOF, value=None, line=line, column=column))
        return tokens

    # -- 诊断与可视化辅助 --------------------------------------------------

    def statistics(self) -> dict[str, int]:
        """返回用于报告/答辩的自动机规模统计。"""
        return {
            "rules": len(self.rules),
            "nfa_states": self.nfa.state_count,
            "dfa_states": self.dfa.state_count,
            "minimized_dfa_states": self.minimized_dfa.state_count,
            "alphabet_size": len(self.alphabet),
        }

    def to_nfa_dot(self, graph_name: str = "NFA") -> str:
        """导出 NFA 的 Graphviz DOT 文本。"""
        from .visualize import nfa_to_dot

        return nfa_to_dot(self.nfa, graph_name, self._rule_names())

    def to_dfa_dot(self, graph_name: str = "DFA") -> str:
        """导出（最小化前）DFA 的 Graphviz DOT 文本。"""
        from .visualize import dfa_to_dot

        return dfa_to_dot(self.dfa, graph_name, self._rule_names())

    def to_minimized_dfa_dot(self, graph_name: str = "DFA_minimized") -> str:
        """导出最小化后 DFA 的 Graphviz DOT 文本。"""
        from .visualize import dfa_to_dot

        return dfa_to_dot(
            self.minimized_dfa,
            graph_name,
            self._rule_names(),
        )

    def _rule_names(self) -> dict[int, str]:
        return {rule.order: rule.token_type for rule in self.rules}


def build_lexer(rules_path: str | Path) -> Lexer:
    """读取 rules/lex_rules.txt，构造词法分析器（生成器入口）。"""
    return Lexer(rules_path)
