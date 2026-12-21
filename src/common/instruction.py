"""三地址代码的四元式表示（契约 3.3 节）。"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Instruction", "BINARY_OPS"]


BINARY_OPS = frozenset({"+", "-", "*", "/", "<", ">", "==", "!=", "<=", ">="})


@dataclass(frozen=True)
class Instruction:
    """一条四元式。

    ``op`` 取 ``= + - * / < > == != <= >= read write label goto ifFalse``。
    """

    op: str
    result: str | None = None
    arg1: str | None = None
    arg2: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "op": self.op,
            "result": self.result,
            "arg1": self.arg1,
            "arg2": self.arg2,
        }

    def format(self) -> str:
        """返回 ``ir.txt`` 中一行的文本（不含换行）。"""
        if self.op == "=":
            return f"{self.result} = {self.arg1}"
        if self.op in BINARY_OPS:
            return f"{self.result} = {self.arg1} {self.op} {self.arg2}"
        if self.op == "read":
            return f"read {self.result}"
        if self.op == "write":
            return f"write {self.arg1}"
        if self.op == "label":
            return f"{self.arg1}:"
        if self.op == "goto":
            return f"goto {self.arg1}"
        if self.op == "ifFalse":
            return f"ifFalse {self.arg1} goto {self.arg2}"
        return " ".join(
            part for part in (self.op, self.result, self.arg1, self.arg2) if part is not None
        )
