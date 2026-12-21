"""正规式（词法规则中的匹配模式）解析与字符集工具。

支持的语法见 rules/lex_rules.txt 的「匹配模式（正规式）语法」一节：

    x        普通字符
    \\x       转义字符
    .        除换行外的任意字符
    [abc]    字符类（含区间写法 [a-z]）
    [^abc]   否定字符类
    r* r+ r? 闭包 / 正闭包 / 可选
    r1|r2    或
    (r)      分组

本模块只负责把匹配模式解析为语法树，并计算 Thompson 构造所需的字母表；
NFA 构造见 nfa.py。
"""

from __future__ import annotations

import string
from dataclasses import dataclass
from typing import Union

# 代表「字母表中未逐一列出的其他字符」的特殊符号。
# 它由多个字符组成，因此不会与源代码中的任何单个字符冲突。
OTHER = "\x00OTHER"


class RegexError(ValueError):
    """正规式语法错误。"""

    def __init__(self, message: str, position: int | None = None) -> None:
        self.position = position
        if position is not None:
            message = f"位置 {position + 1}：{message}"
        super().__init__(message)


# ---------------------------------------------------------------------------
# 语法树节点
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Empty:
    """空串（ε）。"""


@dataclass(frozen=True)
class Charset:
    """字符集合。

    Attributes:
        chars: 字符集。``negated`` 为 False 时表示要匹配的字符；
            ``negated`` 为 True 时表示要排除的字符。
        negated: 是否为否定字符类。
        label: 用于可视化的原始写法（如 ``[a-z]``、``[^\\n]``）。
    """

    chars: frozenset[str]
    negated: bool
    label: str


@dataclass(frozen=True)
class Concat:
    parts: tuple["RegexNode", ...]


@dataclass(frozen=True)
class Alt:
    options: tuple["RegexNode", ...]


@dataclass(frozen=True)
class Star:
    child: "RegexNode"


@dataclass(frozen=True)
class Plus:
    child: "RegexNode"


@dataclass(frozen=True)
class Optional:
    child: "RegexNode"


RegexNode = Union[Empty, Charset, Concat, Alt, Star, Plus, Optional]


# ---------------------------------------------------------------------------
# 解析器
# ---------------------------------------------------------------------------


def parse_regex(pattern: str) -> RegexNode:
    """把一条匹配模式解析为语法树。

    Args:
        pattern: 正规式文本，例如 ``[a-zA-Z_][a-zA-Z0-9_]*``。

    Raises:
        RegexError: 正规式语法错误。
    """
    return _Parser(pattern).parse()


class _Parser:
    def __init__(self, pattern: str) -> None:
        self.pattern = pattern
        self.pos = 0

    # -- 工具 -------------------------------------------------------------

    def _peek(self) -> str | None:
        if self.pos < len(self.pattern):
            return self.pattern[self.pos]
        return None

    def parse(self) -> RegexNode:
        node = self._parse_alt()
        if self.pos != len(self.pattern):
            ch = self.pattern[self.pos]
            raise RegexError(f"多余的字符 {ch!r}", self.pos)
        return node

    # -- 语法规则 ---------------------------------------------------------
    # 优先级由低到高：|  <  连接  <  * + ?  <  原子

    def _parse_alt(self) -> RegexNode:
        options = [self._parse_concat()]
        while self._peek() == "|":
            self.pos += 1
            options.append(self._parse_concat())
        if len(options) == 1:
            return options[0]
        return Alt(tuple(options))

    def _parse_concat(self) -> RegexNode:
        parts: list[RegexNode] = []
        while True:
            ch = self._peek()
            if ch is None or ch in "|)":
                break
            parts.append(self._parse_repeat())
        if not parts:
            return Empty()
        if len(parts) == 1:
            return parts[0]
        return Concat(tuple(parts))

    def _parse_repeat(self) -> RegexNode:
        node = self._parse_atom()
        while True:
            ch = self._peek()
            if ch == "*":
                self.pos += 1
                node = Star(node)
            elif ch == "+":
                self.pos += 1
                node = Plus(node)
            elif ch == "?":
                self.pos += 1
                node = Optional(node)
            else:
                break
        return node

    def _parse_atom(self) -> RegexNode:
        ch = self._peek()
        if ch is None:
            raise RegexError("模式意外结束", self.pos)
        if ch == "(":
            self.pos += 1
            node = self._parse_alt()
            if self._peek() != ")":
                raise RegexError("缺少右括号 ')'", self.pos)
            self.pos += 1
            return node
        if ch == "[":
            return self._parse_class()
        if ch == '"':
            return self._parse_quoted_literal()
        if ch == ".":
            self.pos += 1
            # 匹配除换行外的任意字符
            return Charset(frozenset({"\n"}), True, ".")
        if ch == "\\":
            self.pos += 1
            c = self._read_escape()
            return Charset(frozenset({c}), False, display_char(c))
        if ch in "|)*+?]":
            raise RegexError(f"意外的字符 {ch!r}", self.pos)
        self.pos += 1
        return Charset(frozenset({ch}), False, display_char(ch))

    def _parse_quoted_literal(self) -> RegexNode:
        """解析 ``"..."`` 字面量；支持 ``\\"``、``\\\\``、``\\t``、``\\n``。"""
        self.pos += 1  # 跳过起始双引号
        parts: list[RegexNode] = []
        while True:
            ch = self._peek()
            if ch is None:
                raise RegexError("字面量缺少结束双引号", self.pos)
            if ch == '"':
                self.pos += 1
                break
            if ch == "\\":
                self.pos += 1
                c = self._read_escape()
            else:
                self.pos += 1
                c = ch
            parts.append(Charset(frozenset({c}), False, display_char(c)))

        if not parts:
            return Empty()
        if len(parts) == 1:
            return parts[0]
        return Concat(tuple(parts))

    # -- 字符类 -----------------------------------------------------------

    def _parse_class(self) -> RegexNode:
        start = self.pos
        self.pos += 1  # 跳过 '['
        negated = False
        if self._peek() == "^":
            negated = True
            self.pos += 1

        chars: set[str] = set()
        first = True
        while True:
            ch = self._peek()
            if ch is None:
                raise RegexError("字符类缺少右方括号 ']'", start)
            if ch == "]" and not first:
                self.pos += 1
                break

            c = self._read_class_char()
            # 判断是否构成区间 c-d
            if (
                self._peek() == "-"
                and self.pos + 1 < len(self.pattern)
                and self.pattern[self.pos + 1] != "]"
            ):
                self.pos += 1  # 跳过 '-'
                d = self._read_class_char()
                if ord(d) < ord(c):
                    raise RegexError(f"字符类区间顺序错误 {c!r}-{d!r}", self.pos)
                chars.update(chr(code) for code in range(ord(c), ord(d) + 1))
            else:
                chars.add(c)
            first = False

        if not chars:
            raise RegexError("字符类不能为空", start)
        label = self.pattern[start : self.pos]
        return Charset(frozenset(chars), negated, label)

    def _read_class_char(self) -> str:
        ch = self._peek()
        if ch is None:
            raise RegexError("字符类意外结束", self.pos)
        if ch == "\\":
            self.pos += 1
            return self._read_escape()
        self.pos += 1
        return ch

    # -- 转义 -------------------------------------------------------------

    def _read_escape(self) -> str:
        ch = self._peek()
        if ch is None:
            raise RegexError("转义符后缺少字符", self.pos)
        if ch == "n":
            self.pos += 1
            return "\n"
        if ch == "t":
            self.pos += 1
            return "\t"
        if ch == "r":
            self.pos += 1
            return "\r"
        if ch == "x":
            self.pos += 1
            digits = self.pattern[self.pos : self.pos + 2]
            if len(digits) != 2 or not all(c in string.hexdigits for c in digits):
                raise RegexError("\\x 后需要两位十六进制数字", self.pos)
            self.pos += 2
            return chr(int(digits, 16))
        self.pos += 1
        return ch


def display_char(ch: str) -> str:
    """返回单个字符在 NFA 边标签中的显示形式。"""
    if ch == "\n":
        return r"\n"
    if ch == "\t":
        return r"\t"
    if ch == "\r":
        return r"\r"
    if ch in "|()*+?[]\\.^$":
        return "\\" + ch
    return ch


# ---------------------------------------------------------------------------
# 字符收集 / 字母表 / nullable
# ---------------------------------------------------------------------------


def collect_chars(node: RegexNode, out: set[str]) -> None:
    """把语法树中出现的所有实字符加入 ``out``（用于构造字母表）。"""
    if isinstance(node, Charset):
        out.update(node.chars)
    elif isinstance(node, Concat):
        for part in node.parts:
            collect_chars(part, out)
    elif isinstance(node, Alt):
        for option in node.options:
            collect_chars(option, out)
    elif isinstance(node, (Star, Plus, Optional)):
        collect_chars(node.child, out)
    # Empty 不影响字符集


def is_nullable(node: RegexNode) -> bool:
    """判断该正规式能否匹配空串。

    词法规则若可能匹配空串，扫描时会导致无法前进，因此规则加载阶段会
    拒绝这类规则。
    """
    if isinstance(node, Empty):
        return True
    if isinstance(node, Charset):
        return False
    if isinstance(node, Concat):
        return all(is_nullable(part) for part in node.parts)
    if isinstance(node, Alt):
        return any(is_nullable(option) for option in node.options)
    if isinstance(node, (Star, Optional)):
        return True
    if isinstance(node, Plus):
        return is_nullable(node.child)
    return False


def build_alphabet(nodes: list[RegexNode]) -> frozenset[str]:
    """计算扫描与自动机构造使用的字母表。

    字母表由以下部分组成：
    * 可打印 ASCII 字符（0x20–0x7E）以及 \\n、\\t、\\r；
    * 所有正规式中显式出现的字符（含字符类区间展开后的字符）；
    * 特殊符号 :data:`OTHER`，代表未逐一列出的其他字符。

    这样既能准确处理 ``[^...]``、``.`` 这类需要匹配「任意其他字符」的写法，
    又不需要枚举整个 Unicode 字符集。
    """
    chars: set[str] = set(string.printable)
    chars.update({"\n", "\t", "\r"})
    for node in nodes:
        collect_chars(node, chars)
    chars.add(OTHER)
    return frozenset(chars)
