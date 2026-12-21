"""Mini-C 文法规则读取与表示（契约 5 节、docs/design.md「语法规则」）。

规则文件格式：

- 每行一条产生式，箭头 ``->`` 与 ``::=`` 等价；
- 空右部、``ε``、``epsilon``（以及兼容的 ``eps``）表示空产生式；
- ``#`` 开始行尾注释，空行忽略；
- 可写 ``%start S`` 指定开始符号，否则取第一条产生式左部；
- 终结符可写 Token 类型名（如 ``IDENT``、``NUMBER``）或固定词素
  （如 ``int``、``;``、``<=``）；固定词素和 Token 类型按 ``common.token``
  的映射统一成同一写法；
- ``EOF`` 与 ``$`` 是系统保留的结束符，由引擎隐式处理，禁止在产生式右部
  或 ``%start`` 中显式书写。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from common.token import EOF, TOKEN_LEXEMES, TOKEN_TYPES, Token

from .errors import ParseError

__all__ = [
    "EOF_TERMINAL",
    "EPSILON_WORDS",
    "Production",
    "Grammar",
    "parse_grammar",
    "parse_grammar_file",
]

EOF_TERMINAL = "$"
_RESERVED_END_SYMBOLS: frozenset[str] = frozenset({EOF, EOF_TERMINAL})
EPSILON_WORDS: frozenset[str] = frozenset(
    {"ε", "epsilon", "eps", "EPSILON", "EPS"}
)

_NONTERMINAL_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_']*$")

# 固定词素的集合（IDENT、NUMBER、EOF 的映射值为 None）。
_FIXED_LEXEMES: frozenset[str] = frozenset(
    lexeme for lexeme in TOKEN_LEXEMES.values() if lexeme is not None
)


@dataclass(frozen=True)
class Production:
    """一条产生式，``index`` 从 1 开始。"""

    index: int
    lhs: str
    rhs: tuple[str, ...]

    @property
    def is_empty(self) -> bool:
        return not self.rhs

    def __str__(self) -> str:
        body = " ".join(self.rhs) if self.rhs else "ε"
        return f"{self.lhs} -> {body}"


@dataclass
class Grammar:
    """一张文法：产生式、开始符号及终结符/非终结符划分。

    ``terminals`` 中始终包含结束符 ``$``。
    """

    productions: list[Production]
    start: str
    nonterminals: set[str]
    terminals: set[str]

    _by_lhs: dict[str, list[Production]] = field(
        default_factory=dict, init=False, repr=False
    )
    _by_index: dict[int, Production] = field(
        default_factory=dict, init=False, repr=False
    )

    def __post_init__(self) -> None:
        self._by_lhs = {}
        self._by_index = {}
        for production in self.productions:
            self._by_lhs.setdefault(production.lhs, []).append(production)
            self._by_index[production.index] = production

    @property
    def symbols(self) -> set[str]:
        return self.nonterminals | self.terminals

    def production(self, index: int) -> Production | None:
        return self._by_index.get(index)

    def productions_for(self, nonterminal: str) -> list[Production]:
        return list(self._by_lhs.get(nonterminal, ()))

    def is_terminal(self, symbol: str) -> bool:
        return symbol in self.terminals

    def is_nonterminal(self, symbol: str) -> bool:
        return symbol in self.nonterminals

    def match_terminal(self, token: Token) -> str | None:
        """把 Token 映射成分析表中的终结符写法（``$`` 表示 EOF）。"""
        if token.type == EOF:
            return EOF_TERMINAL
        if token.type in self.terminals:
            return token.type
        if token.value is not None and token.value in self.terminals:
            return token.value
        return None

    @staticmethod
    def display(symbol: str) -> str:
        return symbol

    def format_productions(self) -> str:
        lines: list[str] = []
        for nonterminal in self.nonterminal_order():
            for production in self.productions_for(nonterminal):
                lines.append(f"{production.index:>3}. {production}")
        return "\n".join(lines)

    def nonterminal_order(self) -> list[str]:
        seen: list[str] = []
        for production in self.productions:
            if production.lhs not in seen:
                seen.append(production.lhs)
        return seen

    def terminal_order(self) -> list[str]:
        seen: list[str] = []
        for production in self.productions:
            for symbol in production.rhs:
                if symbol in self.terminals and symbol not in seen:
                    seen.append(symbol)
        if EOF_TERMINAL in seen:
            seen.remove(EOF_TERMINAL)
        seen.append(EOF_TERMINAL)
        return seen

    def rules(self) -> list[tuple[str, tuple[str, ...]]]:
        return [(p.lhs, p.rhs) for p in self.productions]


def _grammar_error(where: str, message: str, *, line: int, lexeme: str | None = None) -> ParseError:
    return ParseError(
        f"{where} 第 {line} 行：{message}",
        line=line,
        column=1,
        lexeme=lexeme,
        token_type=None,
    )


def _split_alternatives(text: str) -> list[str]:
    return [part.strip() for part in text.split("|")]


def parse_grammar(text: str, *, name: str = "<grammar>") -> Grammar:
    """解析文法文本，返回 Grammar。"""
    raw_rules: list[tuple[int, str, tuple[str, ...]]] = []
    explicit_start: str | None = None
    explicit_start_line: int | None = None

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue

        if line.startswith("%start"):
            parts = line.split()
            if len(parts) != 2:
                raise _grammar_error(
                    name, "%start 的格式应为 '%start 非终结符'", line=lineno
                )
            if explicit_start is not None:
                raise _grammar_error(name, "重复的 %start 指令", line=lineno)
            if parts[1] in _RESERVED_END_SYMBOLS:
                raise _grammar_error(
                    name,
                    f"%start 不能使用系统保留的结束符 {parts[1]!r}",
                    line=lineno,
                    lexeme=parts[1],
                )
            explicit_start = parts[1]
            explicit_start_line = lineno
            continue

        if "::=" in line:
            lhs_text, _, rhs_text = line.partition("::=")
        elif "->" in line:
            lhs_text, _, rhs_text = line.partition("->")
        else:
            raise _grammar_error(
                name, f"缺少产生式箭头 '->' 或 '::='：{line!r}", line=lineno
            )

        lhs = lhs_text.strip()
        if lhs in _RESERVED_END_SYMBOLS:
            raise _grammar_error(
                name,
                f"EOF 与 $ 是系统保留的结束符，不能作为非终结符：{lhs!r}",
                line=lineno,
                lexeme=lhs,
            )
        if not _NONTERMINAL_NAME.match(lhs):
            raise _grammar_error(
                name, f"左部 {lhs!r} 不是合法的非终结符名", line=lineno, lexeme=lhs
            )

        for alternative in _split_alternatives(rhs_text):
            if not alternative:
                rhs: tuple[str, ...] = ()
            else:
                symbols = alternative.split()
                if len(symbols) == 1 and symbols[0] in EPSILON_WORDS:
                    rhs = ()
                elif any(symbol in EPSILON_WORDS for symbol in symbols):
                    raise _grammar_error(
                        name,
                        f"ε 必须单独出现在一个备选式里，实际为 {symbols}",
                        line=lineno,
                    )
                else:
                    rhs = tuple(symbols)
            raw_rules.append((lineno, lhs, rhs))

    if not raw_rules:
        raise ParseError(f"{name} 中没有解析到任何产生式")

    nonterminals = {lhs for _, lhs, _ in raw_rules}
    if explicit_start is not None:
        if explicit_start not in nonterminals:
            raise _grammar_error(
                name,
                f"%start 指定的开始符号 {explicit_start!r} 没有产生式",
                line=explicit_start_line or 1,
            )
        start = explicit_start
    else:
        start = raw_rules[0][1]

    terminals: set[str] = {EOF_TERMINAL}
    canonical_rules: list[tuple[str, tuple[str, ...]]] = []

    for lineno, lhs, rhs in raw_rules:
        canonical_rhs: list[str] = []
        for raw_symbol in rhs:
            symbol = raw_symbol
            if len(symbol) >= 2 and symbol.startswith('"') and symbol.endswith('"'):
                symbol = symbol[1:-1]

            if symbol in _RESERVED_END_SYMBOLS:
                raise _grammar_error(
                    name,
                    f"EOF 与 $ 是系统保留的结束符，不能显式出现在 {lhs} 的产生式右部",
                    line=lineno,
                    lexeme=symbol,
                )

            if symbol in nonterminals:
                canonical_rhs.append(symbol)
                continue

            if symbol in TOKEN_TYPES:
                lexeme = TOKEN_LEXEMES[symbol]
                canonical = lexeme if lexeme is not None else symbol
                terminals.add(canonical)
                canonical_rhs.append(canonical)
                continue

            if symbol in _FIXED_LEXEMES:
                terminals.add(symbol)
                canonical_rhs.append(symbol)
                continue

            if _NONTERMINAL_NAME.match(symbol) or (symbol.isupper() and symbol):
                raise _grammar_error(
                    name,
                    f"{lhs} 的产生式引用了未定义的非终结符或未知符号 {symbol!r}",
                    line=lineno,
                    lexeme=symbol,
                )
            raise _grammar_error(
                name,
                f"{lhs} 的产生式中出现未知符号 {symbol!r}",
                line=lineno,
                lexeme=symbol,
            )
        canonical_rules.append((lhs, tuple(canonical_rhs)))

    productions = [
        Production(index=index, lhs=lhs, rhs=rhs)
        for index, (lhs, rhs) in enumerate(canonical_rules, start=1)
    ]
    return Grammar(
        productions=productions,
        start=start,
        nonterminals=nonterminals,
        terminals=terminals,
    )


def parse_grammar_file(path: str | Path) -> Grammar:
    """按 UTF-8 读取并解析文法文件。"""
    grammar_path = Path(path)
    return parse_grammar(
        grammar_path.read_text(encoding="utf-8"), name=str(grammar_path)
    )
