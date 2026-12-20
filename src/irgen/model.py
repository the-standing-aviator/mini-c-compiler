"""共享模块到位前，集中定义契约 §3.3、§3.4 中 IR 所需的类型。"""

from dataclasses import asdict, dataclass


BINARY_OPS = frozenset({"+", "-", "*", "/", "<", ">", "==", "!=", "<=", ">="})


@dataclass(frozen=True)
class Instruction:
    op: str
    result: str | None = None
    arg1: str | None = None
    arg2: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    def format(self) -> str:
        match self.op:
            case "=":
                return f"{self.result} = {self.arg1}"
            case "read":
                return f"read {self.result}"
            case "write" | "goto":
                return f"{self.op} {self.arg1}"
            case "label":
                return f"{self.arg1}:"
            case "ifFalse":
                return f"ifFalse {self.arg1} goto {self.arg2}"
            case op if op in BINARY_OPS:
                return f"{self.result} = {self.arg1} {op} {self.arg2}"
            case _:
                raise ValueError(f"未知指令 {self.op!r}")


@dataclass(frozen=True)
class ErrorRecord:
    stage: str
    message: str
    line: int | None = None
    column: int | None = None
    lexeme: str | None = None
    token_type: str | None = None

    def format(self) -> str:
        stage = "中间代码" if self.stage == "irgen" else "运行时"
        pos = f"{self.line}:{self.column}" if self.line is not None else "-:-"
        return f"{stage}错误 [{pos}]：{self.message}"

    def to_dict(self) -> dict:
        return asdict(self)


class IRError(Exception):
    stage = "irgen"

    def __init__(
        self,
        message: str,
        line: int | None = None,
        column: int | None = None,
        lexeme: str | None = None,
        token_type: str | None = None,
    ) -> None:
        self.record = ErrorRecord(self.stage, message, line, column, lexeme, token_type)
        super().__init__(self.record.format())
