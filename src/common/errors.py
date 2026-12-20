"""Mini-C 编译器的统一错误模型（契约 3.4 节）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

__all__ = [
    "ErrorRecord",
    "CompilerError",
    "LexError",
    "ParseError",
    "IRError",
    "RuntimeIRError",
]

_STAGE_TEXT = {
    "lexer": "词法",
    "parser": "语法",
    "irgen": "中间代码",
    "runtime": "运行时",
}


@dataclass(frozen=True)
class ErrorRecord:
    """一条编译器诊断记录。"""

    stage: str
    message: str
    line: int | None = None
    column: int | None = None
    lexeme: str | None = None
    token_type: str | None = None

    def format(self) -> str:
        if self.line is None or self.column is None:
            position = "[-:-]"
        else:
            position = f"[{self.line}:{self.column}]"
        stage_text = _STAGE_TEXT.get(self.stage, self.stage)
        return f"{stage_text}错误 {position}：{self.message}"

    def to_dict(self) -> dict[str, object]:
        return {
            "stage": self.stage,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "lexeme": self.lexeme,
            "token_type": self.token_type,
        }


class CompilerError(Exception):
    """所有编译阶段错误的基类。"""

    stage: ClassVar[str] = ""
    record: ErrorRecord

    def __init__(
        self,
        message: str,
        line: int | None = None,
        column: int | None = None,
        lexeme: str | None = None,
        token_type: str | None = None,
    ) -> None:
        self.record = ErrorRecord(
            stage=self.stage,
            message=message,
            line=line,
            column=column,
            lexeme=lexeme,
            token_type=token_type,
        )
        super().__init__(message)

    @property
    def message(self) -> str:
        return self.record.message

    @property
    def line(self) -> int | None:
        return self.record.line

    @property
    def column(self) -> int | None:
        return self.record.column

    @property
    def lexeme(self) -> str | None:
        return self.record.lexeme

    @property
    def token_type(self) -> str | None:
        return self.record.token_type

    def format(self) -> str:
        return self.record.format()

    def to_dict(self) -> dict[str, object]:
        return self.record.to_dict()

    def __str__(self) -> str:
        return self.record.format()


class LexError(CompilerError):
    stage = "lexer"


class ParseError(CompilerError):
    stage = "parser"


class IRError(CompilerError):
    stage = "irgen"


class RuntimeIRError(CompilerError):
    stage = "runtime"
