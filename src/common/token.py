"""Mini-C 编译器的 Token 数据结构与词法/语法共享查表。

契约依据：docs/interface_contract.md（v0.3）
- 3.1 节：Token 数据结构（type / value / line / column，frozen dataclass）
- 3.1 节：TOKEN_TYPES（26 种类型，含 EOF）、TOKEN_LEXEMES、KEYWORDS
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Final

# ---------------------------------------------------------------------------
# Token 类型常量
# ---------------------------------------------------------------------------

# 关键字
KW_INT: Final[str] = "KW_INT"
KW_IF: Final[str] = "KW_IF"
KW_ELSE: Final[str] = "KW_ELSE"
KW_WHILE: Final[str] = "KW_WHILE"
KW_READ: Final[str] = "KW_READ"
KW_WRITE: Final[str] = "KW_WRITE"

# 标识符
IDENT: Final[str] = "IDENT"

# 整数常量
NUMBER: Final[str] = "NUMBER"

# 算术运算符
OP_PLUS: Final[str] = "OP_PLUS"
OP_MINUS: Final[str] = "OP_MINUS"
OP_MUL: Final[str] = "OP_MUL"
OP_DIV: Final[str] = "OP_DIV"

# 关系运算符
OP_LT: Final[str] = "OP_LT"
OP_GT: Final[str] = "OP_GT"
OP_EQ: Final[str] = "OP_EQ"
OP_NE: Final[str] = "OP_NE"
OP_LE: Final[str] = "OP_LE"
OP_GE: Final[str] = "OP_GE"

# 赋值运算符
OP_ASSIGN: Final[str] = "OP_ASSIGN"

# 分隔符
SEMI: Final[str] = "SEMI"
COMMA: Final[str] = "COMMA"
LPAREN: Final[str] = "LPAREN"
RPAREN: Final[str] = "RPAREN"
LBRACE: Final[str] = "LBRACE"
RBRACE: Final[str] = "RBRACE"

# 结束符
EOF: Final[str] = "EOF"


# 契约 3.1 节列出的全部 Token 类型（26 种，含 EOF）。
TOKEN_TYPES: Final[frozenset[str]] = frozenset(
    {
        KW_INT,
        KW_IF,
        KW_ELSE,
        KW_WHILE,
        KW_READ,
        KW_WRITE,
        IDENT,
        NUMBER,
        OP_PLUS,
        OP_MINUS,
        OP_MUL,
        OP_DIV,
        OP_LT,
        OP_GT,
        OP_EQ,
        OP_NE,
        OP_LE,
        OP_GE,
        OP_ASSIGN,
        SEMI,
        COMMA,
        LPAREN,
        RPAREN,
        LBRACE,
        RBRACE,
        EOF,
    }
)

# 类型 -> 固定词素；IDENT、NUMBER、EOF 的词素不固定，对应 None。
TOKEN_LEXEMES: Final[dict[str, str | None]] = {
    KW_INT: "int",
    KW_IF: "if",
    KW_ELSE: "else",
    KW_WHILE: "while",
    KW_READ: "read",
    KW_WRITE: "write",
    IDENT: None,
    NUMBER: None,
    OP_PLUS: "+",
    OP_MINUS: "-",
    OP_MUL: "*",
    OP_DIV: "/",
    OP_LT: "<",
    OP_GT: ">",
    OP_EQ: "==",
    OP_NE: "!=",
    OP_LE: "<=",
    OP_GE: ">=",
    OP_ASSIGN: "=",
    SEMI: ";",
    COMMA: ",",
    LPAREN: "(",
    RPAREN: ")",
    LBRACE: "{",
    RBRACE: "}",
    EOF: None,
}

# 关键字词素 -> Token 类型（语法分析识别固定词素时也依赖它）。
KEYWORDS: Final[dict[str, str]] = {
    "int": KW_INT,
    "if": KW_IF,
    "else": KW_ELSE,
    "while": KW_WHILE,
    "read": KW_READ,
    "write": KW_WRITE,
}


# ---------------------------------------------------------------------------
# Token 数据结构（契约 3.1 节）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Token:
    """一个单词符号的内部表示。

    Attributes:
        type: Token 类型，取值见 ``TOKEN_TYPES``。
        value: 原始词素文本；``EOF`` 类型为 ``None``。
        line: 起始行号，从 1 开始。
        column: 起始列号，从 1 开始，按字符计。
    """

    type: str
    value: str | None
    line: int
    column: int

    def to_dict(self) -> dict:
        """序列化为契约约定的四键字典。"""
        return {
            "type": self.type,
            "value": self.value,
            "line": self.line,
            "column": self.column,
        }

    def __str__(self) -> str:
        if self.value is None:
            return f"{self.type}@{self.line}:{self.column}"
        return f"{self.type}({self.value!r})@{self.line}:{self.column}"


def is_identifier(value: object) -> bool:
    """Mini-C 标识符只允许 ASCII 字母、数字和下划线，且不能是关键字。"""
    return (
        isinstance(value, str)
        and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", value) is not None
        and value not in KEYWORDS
    )


__all__ = [
    "is_identifier",
    "KW_INT",
    "KW_IF",
    "KW_ELSE",
    "KW_WHILE",
    "KW_READ",
    "KW_WRITE",
    "IDENT",
    "NUMBER",
    "OP_PLUS",
    "OP_MINUS",
    "OP_MUL",
    "OP_DIV",
    "OP_LT",
    "OP_GT",
    "OP_EQ",
    "OP_NE",
    "OP_LE",
    "OP_GE",
    "OP_ASSIGN",
    "SEMI",
    "COMMA",
    "LPAREN",
    "RPAREN",
    "LBRACE",
    "RBRACE",
    "EOF",
    "TOKEN_TYPES",
    "TOKEN_LEXEMES",
    "KEYWORDS",
    "Token",
]
