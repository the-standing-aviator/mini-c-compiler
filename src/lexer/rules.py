"""词法规则文件的读取与校验。

契约与设计依据：docs/interface_contract.md v0.3 §4、docs/design.md「词法规则」。

文件格式::

    <Token 类型>  <匹配模式>  [优先级]

* 类型取自契约 §4，``EOF`` 不能写成规则；
* 优先级为非负十进制整数，缺省为 0；
* 空行忽略；引号和字符类之外，未转义的 ``#`` 开始行尾注释；
* 规则格式、优先级冲突等在构造阶段以 :class:`LexError` 报告，并指出规则行。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from common.errors import LexError
from common.token import EOF, TOKEN_TYPES

from .regex import RegexError, RegexNode, is_nullable, parse_regex

_TYPE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class LexRule:
    """一条词法规则。

    Attributes:
        order: 规则在文件中的顺序（从 0 开始）。
        token_type: 产出的 Token 类型。
        pattern: 匹配模式的原始文本。
        priority: 优先级，越大越优先；缺省为 0。
        regex: 匹配模式解析后的语法树。
        line: 规则在规则文件中的行号（从 1 开始）。
    """

    order: int
    token_type: str
    pattern: str
    priority: int
    regex: RegexNode
    line: int = 0


def _strip_inline_comment(line: str) -> str:
    """去掉引号/字符类外的行尾 ``#`` 注释。"""
    in_quote = False
    in_class = False
    escaped = False
    for index, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if in_quote:
            if ch == '"':
                in_quote = False
            continue
        if in_class:
            if ch == "]":
                in_class = False
            continue
        if ch == '"':
            in_quote = True
        elif ch == "[":
            in_class = True
        elif ch == "#":
            return line[:index]
    return line


def _split_fields(line: str) -> list[str]:
    """按空白拆分规则字段，保留引号、字符类和转义内的空白。"""
    fields: list[str] = []
    current: list[str] = []
    in_quote = False
    in_class = False
    escaped = False

    for ch in line:
        if escaped:
            current.append(ch)
            escaped = False
            continue
        if ch == "\\":
            current.append(ch)
            escaped = True
            continue
        if in_quote:
            current.append(ch)
            if ch == '"':
                in_quote = False
            continue
        if in_class:
            current.append(ch)
            if ch == "]":
                in_class = False
            continue
        if ch == '"':
            current.append(ch)
            in_quote = True
        elif ch == "[":
            current.append(ch)
            in_class = True
        elif ch.isspace():
            if current:
                fields.append("".join(current))
                current = []
        else:
            current.append(ch)

    if current:
        fields.append("".join(current))
    return fields


def _rule_error(message: str, line: int, column: int = 1, **extra) -> LexError:
    """构造并返回一条带规则位置的 LexError。"""
    return LexError(message, line=line, column=column, **extra)


def load_rules(rules_path: str | Path) -> list[LexRule]:
    """读取并校验词法规则文件。

    Args:
        rules_path: 规则文件路径（UTF-8）。

    Returns:
        按文件顺序排列的规则列表。

    Raises:
        LexError: 文件不存在、格式错误、非法模式或可空模式。
    """
    path = Path(rules_path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise LexError(f"规则文件不存在：{path}") from exc
    except (OSError, UnicodeError) as exc:
        raise LexError(f"无法读取规则文件 {path}：{exc}") from exc

    rules: list[LexRule] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = _strip_inline_comment(raw).strip()
        if not line:
            continue

        parts = _split_fields(line)
        if len(parts) not in (2, 3):
            raise _rule_error(
                "规则格式应为「<Token 类型> <匹配模式> [优先级]」", line_no
            )

        token_type, pattern = parts[0], parts[1]
        if not _TYPE_NAME_RE.match(token_type):
            raise _rule_error(f"非法的 Token 类型名 {token_type!r}", line_no)

        if token_type == EOF:
            raise _rule_error("EOF 由扫描器自动追加，不能在规则文件中定义", line_no)
        if token_type not in TOKEN_TYPES:
            raise _rule_error(f"未知的 Token 类型 {token_type!r}（见契约 §4）", line_no)

        if len(parts) == 3:
            if not re.fullmatch(r"[0-9]+", parts[2]):
                raise _rule_error("优先级必须是非负十进制整数", line_no)
            try:
                priority = int(parts[2])
            except ValueError as exc:
                raise _rule_error(
                    "优先级超出 Python 的十进制整数转换限制", line_no
                ) from exc
        else:
            priority = 0

        try:
            regex = parse_regex(pattern)
        except RegexError as exc:
            raise _rule_error(
                f"匹配模式 {pattern!r} 语法错误：{exc}", line_no
            ) from exc

        if is_nullable(regex):
            raise _rule_error(
                f"匹配模式 {pattern!r} 可以匹配空串，会导致扫描无法前进",
                line_no,
            )

        rules.append(
            LexRule(
                order=len(rules),
                token_type=token_type,
                pattern=pattern,
                priority=priority,
                regex=regex,
                line=line_no,
            )
        )

    if not rules:
        raise LexError(f"规则文件 {path} 中没有任何规则")
    return rules


def best_rule_key(rule: LexRule) -> tuple[int, int]:
    """同一 DFA 状态接受多条规则时的比较键（越大越优先）。

    先比较优先级，再比较文件中的先后（先出现者优先）。
    """
    return (rule.priority, -rule.order)
