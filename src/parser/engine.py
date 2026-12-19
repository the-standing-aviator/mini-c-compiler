"""
文件名：engine.py
功能：进行LL（1）语法分析，基于LL(1)分析表，将Token流转化为语法树

分析栈上的元素有两类：
1：("sym",符号, 父节点)  待匹配的终结符或待展开的非终结符；
2：("reduce",节点, None) 代表非终结符的右部全部处理完，触发归约/语义动作，以便语法树的生成

"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
# 词法分析模块
from common.token import EOF as EOF_TYPE
from common.token import Token
# 异常处理模块
from parser.errors import ParseError, ParserConfigError
# FIRST、FOLLOW构造模块
from parser.first_follow import (
    FIRSTMap,
    FOLLOWMap,
    first_of_sequence,
    nullable_sequence,
)
# 文法解析模块
from parser.grammar import Grammar, Production
# 分析表构造模块
from parser.table import Table

__all__ = [
    "ParseNode", 		# 语法树节点
    "ActionContext", 	# 语义动作可用的上下文
    "Action", 			# 语义动作函数
    "ActionResolver",   # 
    "ParseEngine"		# 语法分析主函数接口
]

# 语义动作函数
Action = Callable[["ParseNode", list[Any], "ActionContext"], Any]
# 
ActionResolver = Callable[[Production], Action | None]

# 语法树节点：一个非终结符这次展开的结果。
@dataclass
class ParseNode:

    symbol: str
    start_index: int
    production: Production | None = None
    children: list[Any] = field(default_factory=list)  # ParseNode | Token
    value: Any = None

    @property
    def tokens(self) -> list[Token]:
        collected: list[Token] = []
        for child in self.children:
            if isinstance(child, Token):
                collected.append(child)
            elif isinstance(child, ParseNode):
                collected.extend(child.tokens)
        return collected

    def render(self, depth: int = 0) -> str:
        lines = [f"{'  ' * depth}{self.symbol}"]
        for child in self.children:
            if isinstance(child, ParseNode):
                lines.append(child.render(depth + 1))
            else:
                lexeme = "" if child.value is None else f" {child.value!r}"
                lines.append(f"{'  ' * (depth + 1)}{child.type}{lexeme}")
        return "\n".join(lines)

# 语义动作可用的上下文：完整 Token 流（用于取位置）
@dataclass
class ActionContext:


    tokens: list[Token]

    def position(self, node: ParseNode) -> tuple[int, int]:
        if not self.tokens:
            return 1, 1
        index = min(node.start_index, len(self.tokens) - 1)
        token = self.tokens[index]
        return token.line, token.column

# LL(1) 表驱动分析器
class ParseEngine:
    MAX_STEPS_PER_TOKEN = 200

    def __init__(
        self,
        grammar: Grammar,
        table: Table,
        first: FIRSTMap,
        nullable: set[str],
        follow: FOLLOWMap,
    ) -> None:
        self.grammar = grammar
        self.table = table
        self.first = first
        self.nullable = nullable
        self.follow = follow

    # 核心函数：LL(1)语法分析器
    def parse(self, tokens: list[Token], resolver: ActionResolver | None = None) -> ParseNode:
        stream = list(tokens)
        self._check_stream(stream)
        context = ActionContext(stream)

        index = 0
        root: ParseNode | None = None
        stack: list[tuple[str, Any, Any]] = [("sym", self.grammar.start, None)]	# 分析栈
        steps = 0
        limit = self.MAX_STEPS_PER_TOKEN * (len(stream) + 10)

        while stack:
            steps += 1
            if steps > limit:
                raise ParserConfigError(
                    "语法分析步数超出上限，文法中可能存在循环产生式（如 A ::= A）"
                )

            kind, payload, parent = stack.pop()
            # 规约元素，模拟利用递归函数构建语法树的步骤
            if kind == "reduce":
                node: ParseNode = payload
                values = [
                    child.value if isinstance(child, ParseNode) else child
                    for child in node.children
                ]
                action = resolver(node.production) if resolver is not None else None
                node.value = action(node, values, context) if action is not None else None
                continue

            symbol: str = payload
            token = stream[index] if index < len(stream) else stream[-1]

            if self.grammar.is_terminal(symbol):
                matched = self.grammar.match_terminal(token)
                if matched != symbol:
                    raise self._error(
                        f"期望 {self.grammar.display(symbol)}，"
                        f"实际 {self._describe(token)}",
                        token,
                    )
                if parent is None:
                    raise ParserConfigError(
                        f"开始符号 {self.grammar.start} 被推导成了终结符"
                    )
                parent.children.append(token)
                index += 1
                continue

            terminal = self.grammar.match_terminal(token)
            if terminal is None:
                expected = self._expected(symbol)
                raise self._error(
                    f"期望 {self._expect(expected)}，实际 {self._describe(token)}",
                    token,
                )

            production = self.table.get((symbol, terminal))
            if production is None:
                expected = self._expected(symbol)
                if expected:
                    detail = f"期望 {self._expect(expected)}"
                else:
                    detail = f"在 {symbol} 处无法继续"
                raise self._error(
                    f"{detail}，实际 {self._describe(token)}", token
                )

            node = ParseNode(symbol=symbol, start_index=index, production=production)
            if parent is None:
                if root is not None:
                    raise ParserConfigError("文法的开始符号被重复展开")
                root = node
            else:
                parent.children.append(node)

            stack.append(("reduce", node, None))
            for child_symbol in reversed(production.rhs):
                stack.append(("sym", child_symbol, node))

        if root is None:
            raise ParserConfigError("语法分析没有产生任何节点")

        if index < len(stream) - 1:
            token = stream[index]
            raise self._error(
                f"多余的输入 {self._describe(token)}，期望输入结束", token
            )

        return root


    def _check_stream(self, stream: list[Token]) -> None:
        if not stream:
            raise ParseError(
                "Token 流为空，缺少 EOF",
                1,
                1,
                EOF_TYPE,
                None,
            )
        last = stream[-1]
        if last.type != EOF_TYPE:
            raise ParseError(
                f"Token 流必须以 EOF 结尾，实际以 {last.type} 结尾"
                "（检查词法分析阶段的输出）",
                last.line,
                last.column,
                last.type,
                last.value,
            )

    def _expected(self, nonterminal: str) -> set[str]:
        expected: set[str] = set()
        for production in self.grammar.productions_for(nonterminal):
            expected |= first_of_sequence(production.rhs, self.first, self.nullable)
            if nullable_sequence(production.rhs, self.nullable):
                expected |= self.follow.get(nonterminal, set())
        return expected

    def _expect(self, expected: set[str]) -> str:
        return " / ".join(sorted(self.grammar.display(symbol) for symbol in expected))

    @staticmethod
    def _describe(token: Token) -> str:
        if token.type == EOF_TYPE and token.value is None:
            return "EOF（输入结束）"
        if token.value is None:
            return token.type
        return f'{token.type}("{token.value}")'

    def _error(self, message: str, token: Token) -> ParseError:
        return ParseError(
            message, token.line, token.column, token.type, token.value
        )
