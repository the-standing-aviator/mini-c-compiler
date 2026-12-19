"""
文件名：error.py
功能：异常与错误处理
"""

from __future__ import annotations

__all__ = ["ParseError", "ParserConfigError"]

# 源代码的语法错误
class ParseError(Exception):
    """
    Attributes:
        message: 中文错误描述（不含位置前缀）。
        line: 出错行号，从 1 开始。
        column: 出错列号，从 1 开始。
        token_type: 出错位置的 Token 类型，未知时为空串。
        lexeme: 出错位置的原始词素，未知时为 ``None``。
    """

    stage: str = "语法"

    def __init__(
        self,
        message: str,
        line: int,
        column: int,
        token_type: str = "",
        lexeme: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column
        self.token_type = token_type
        self.lexeme = lexeme

    def to_dict(self) -> dict[str, object]:
        return {
            "stage": self.stage,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "lexeme": self.lexeme,
        }

    def __str__(self) -> str:
        return f"{self.stage}错误 [{self.line}:{self.column}]：{self.message}"

# 语法分析器自身的配置问题（文法文件非法、语义动作缺失等）。
class ParserConfigError(Exception):
    pass
