"""Mini-C 编译器统一的错误记录与异常。

契约依据：docs/interface_contract.md v0.3 §3.4。
阶段包只重新导出自己的异常类（如 ``lexer.LexError``），错误记录与基类集中
放在本模块，避免各阶段各自实现导致格式不一致。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

_STAGE_TEXT = {
    "lexer": "词法",
    "parser": "语法",
    "irgen": "中间代码",
    "runtime": "运行时",
}


@dataclass(frozen=True)
class ErrorRecord:
    """一条可序列化的编译/运行错误记录。"""

    stage: str
    message: str
    line: int | None = None
    column: int | None = None
    lexeme: str | None = None
    token_type: str | None = None

    def format(self) -> str:
        """返回形如 ``词法错误 [2:5]：无法识别的字符 '@'`` 的文本。"""
        line = "-" if self.line is None else str(self.line)
        column = "-" if self.column is None else str(self.column)
        stage_text = _STAGE_TEXT.get(self.stage, self.stage)
        return f"{stage_text}错误 [{line}:{column}]：{self.message}"

    def to_dict(self) -> dict:
        """序列化为固定六键的字典。"""
        return {
            "stage": self.stage,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "lexeme": self.lexeme,
            "token_type": self.token_type,
        }


class CompilerError(Exception):
    """各阶段编译错误基类。"""

    stage: ClassVar[str] = ""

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
        super().__init__(self.record.format())

    # 兼容按属性访问错误位置的写法。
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

    @property
    def message(self) -> str:
        return self.record.message

    def to_dict(self) -> dict:
        return self.record.to_dict()


class LexError(CompilerError):
    stage = "lexer"


class ParseError(CompilerError):
    stage = "parser"


class IRError(CompilerError):
    stage = "irgen"


class RuntimeIRError(CompilerError):
    stage = "runtime"
