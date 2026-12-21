"""手搓 Token 流的辅助工具。

词法分析器（``src/lexer``，成员 A）尚未落地，本文件让 parser 可以脱离上游自测：
直接按契约 3.2 节手工构造 ``Token``，位置信息也手写，避免「自测依赖另一个未完成模块」。

用法::

    from mini_c_tokens import eof, t

    tokens = [
        t("KW_INT", "int", 1, 1),
        t("IDENT", "x", 1, 5),
        t("SEMI", ";", 1, 6),
        eof(1, 7),
    ]
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from common.token import Token  # noqa: E402


def t(token_type: str, value: str | None, line: int, column: int) -> Token:
    """构造一个普通 Token。"""
    return Token(token_type, value, line, column)


def eof(line: int, column: int) -> Token:
    """构造结束符：契约 3.1 节要求 Token 流最后一个元素是 EOF。"""
    return Token("EOF", None, line, column)


def check_stream(tokens: list[Token]) -> list[Token]:
    """自测用断言：Token 流必须以 EOF 结尾（契约 3.1 节）。"""
    assert tokens, "Token 流不能为空"
    assert tokens[-1].type == "EOF", "Token 流必须以 EOF 结尾"
    return tokens
