"""SLR(1) 移进-归约语法分析引擎。

语法规则文件与 SLR(1) 表由生成器构造；本模块只负责读取内存中的 Token 流，
按 ACTION/GOTO 表执行移进、归约并调用语义动作构造 AST。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from common.token import EOF as EOF_TYPE
from common.token import Token

from .errors import ParseError
from .grammar import Grammar, Production
from .table import (
    AcceptAction,
    ReduceAction,
    SLRTable,
    ShiftAction,
)

__all__ = ["ActionContext", "Action", "ActionResolver", "ParserEngine"]


@dataclass
class ActionContext:
    """语义动作上下文：完整 Token 流（EOF 为最后一个 Token）。"""

    tokens: list[Token]

    @property
    def eof_token(self) -> Token:
        return self.tokens[-1]


Action = Callable[[list[Any], ActionContext], Any]
ActionResolver = Callable[[Production], Action]


class ParserEngine:
    """SLR(1) 表驱动语法分析器。"""

    def __init__(
        self,
        grammar: Grammar,
        table: SLRTable,
        resolver: ActionResolver,
    ) -> None:
        self.grammar = grammar
        self.table = table
        self.resolver = resolver

    def parse(self, tokens: list[Token]) -> Any:
        stream = list(tokens)
        self._check_stream(stream)
        context = ActionContext(stream)

        state_stack: list[int] = [0]
        value_stack: list[Any] = []
        index = 0

        while True:
            state = state_stack[-1]
            if index >= len(stream):
                last = context.eof_token
                raise ParseError(
                    "语法分析过程中 Token 流已耗尽，但分析尚未接受",
                    line=last.line,
                    column=last.column,
                    lexeme=None,
                    token_type=EOF_TYPE,
                )
            token = stream[index]
            symbol = self.grammar.match_terminal(token)
            action = (
                self.table.action.get(state, {}).get(symbol)
                if symbol is not None
                else None
            )
            if action is None:
                expected = self._expected_terminals(state)
                raise self._syntax_error(state, token, expected)

            if isinstance(action, ShiftAction):
                state_stack.append(action.to)
                value_stack.append(token)
                index += 1
                continue

            if isinstance(action, ReduceAction):
                production = self.table.production_by_id.get(action.prod)
                if production is None:
                    raise ParseError(f"内部错误：找不到产生式 {action.prod}")
                count = len(production.rhs)
                if count:
                    children = value_stack[-count:]
                    del value_stack[-count:]
                    del state_stack[-count:]
                else:
                    children = []
                value = self.resolver(production)(children, context)
                goto_state = self.table.goto.get(state_stack[-1], {}).get(
                    production.lhs
                )
                if goto_state is None:
                    raise ParseError(
                        f"内部错误：缺少 GOTO({state_stack[-1]}, {production.lhs})"
                    )
                state_stack.append(goto_state)
                value_stack.append(value)
                continue

            if isinstance(action, AcceptAction):
                if not value_stack:
                    raise ParseError("语法分析接受时语义值栈为空")
                return value_stack[-1]

            raise ParseError(f"内部错误：未知的分析动作 {action!r}")

    def _check_stream(self, stream: list[Token]) -> None:
        eof_positions = [
            index
            for index, token in enumerate(stream)
            if getattr(token, "type", None) == EOF_TYPE
        ]
        if not eof_positions:
            raise ParseError(
                "Token 流缺少 EOF，期望在末尾提供一个 EOF",
                line=None,
                column=None,
                lexeme=None,
                token_type=EOF_TYPE,
            )

        first_eof = eof_positions[0]
        token = stream[first_eof]
        if any(item.type != EOF_TYPE for item in stream[first_eof + 1 :]):
            raise ParseError(
                "EOF 提前出现，期望 EOF 后结束 Token 流",
                line=token.line,
                column=token.column,
                lexeme=None,
                token_type=EOF_TYPE,
            )
        if len(eof_positions) > 1:
            extra = stream[eof_positions[1]]
            raise ParseError(
                "Token 流中存在多余的 EOF，期望只有一个 EOF",
                line=extra.line,
                column=extra.column,
                lexeme=None,
                token_type=EOF_TYPE,
            )

    def _expected_terminals(self, state: int) -> list[str]:
        expected = set(self.table.action.get(state, {}))
        order = self.grammar.terminal_order()
        ordered = [symbol for symbol in order if symbol in expected]
        ordered.extend(sorted(expected - set(ordered)))
        return ordered

    @staticmethod
    def _describe_token(token: Token) -> str:
        if token.type == EOF_TYPE:
            return "EOF（输入结束）"
        if token.value is None:
            return token.type
        return f'{token.type}("{token.value}")'

    def _syntax_error(
        self,
        state: int,
        token: Token,
        expected: list[str],
    ) -> ParseError:
        actual = self._describe_token(token)
        if expected:
            message = f"期望 {' / '.join(expected)}，实际 {actual}"
        else:
            message = f"在分析状态 {state} 无法继续，实际 {actual}"
        return ParseError(
            message,
            line=token.line,
            column=token.column,
            lexeme=token.value,
            token_type=token.type,
        )
