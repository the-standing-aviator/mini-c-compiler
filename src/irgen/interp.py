"""解释执行内存中的四元式，不需要重新解析 ir.txt。"""

import operator
from collections.abc import Iterable
from dataclasses import dataclass

from .model import BINARY_OPS, ErrorRecord, Instruction


@dataclass
class RunResult:
    outputs: list[int]
    variables: dict[str, int]
    steps: int
    error: ErrorRecord | None


class _RuntimeFault(Exception):
    pass


_OPERATIONS = {
    "+": operator.add, "-": operator.sub, "*": operator.mul,
    "==": operator.eq, "!=": operator.ne, "<": operator.lt,
    ">": operator.gt, "<=": operator.le, ">=": operator.ge,
}


def _binary(op: str, left: int, right: int) -> int:
    if op == "/":
        if right == 0:
            raise _RuntimeFault("除数为 0")
        # 负数 // 会向下取整。先除绝对值再恢复符号，避免大整数经过浮点数。
        quotient = abs(left) // abs(right)
        return -quotient if (left < 0) != (right < 0) else quotient
    return int(_OPERATIONS[op](left, right))


def execute(
    code: list[Instruction],
    stdin_values: Iterable[int] = (),
    max_steps: int = 100000,
) -> RunResult:
    inputs = iter(stdin_values)
    outputs: list[int] = []
    values: dict[str, int] = {}
    labels: dict[str, int] = {}
    steps = 0
    pc = 0

    def operand(name: str) -> int:
        if name.isdecimal():
            return int(name)
        if name not in values:
            raise _RuntimeFault(f"变量 {name} 未初始化")
        return values[name]

    def target(label: str) -> int:
        if label not in labels:
            raise _RuntimeFault(f"未定义的标签 {label}")
        return labels[label]

    error = None
    try:
        # 标签指向它后面的指令。独立的标签表允许源码中出现名为 L0 的变量。
        for index, inst in enumerate(code):
            if inst.op == "label":
                if not inst.arg1 or inst.arg1 in labels:
                    raise _RuntimeFault(f"无效或重复的标签 {inst.arg1!r}")
                labels[inst.arg1] = index + 1

        while pc < len(code):
            inst = code[pc]
            pc += 1
            if inst.op == "label":
                continue
            if steps >= max_steps:
                raise _RuntimeFault("执行步数超限")

            match inst:
                case Instruction("=", str(dest), str(src), None):
                    values[dest] = operand(src)
                case Instruction("read", str(dest), None, None):
                    try:
                        values[dest] = next(inputs)
                    except StopIteration:
                        raise _RuntimeFault("输入数据不足") from None
                case Instruction("write", None, str(src), None):
                    outputs.append(operand(src))
                case Instruction("goto", None, str(label), None):
                    pc = target(label)
                case Instruction("ifFalse", None, str(condition), str(label)):
                    if operand(condition) == 0:
                        pc = target(label)
                case Instruction(op, str(dest), str(left), str(right)) if op in BINARY_OPS:
                    values[dest] = _binary(op, operand(left), operand(right))
                case _:
                    raise _RuntimeFault(f"无效的指令 {inst!r}")
            steps += 1
    except _RuntimeFault as exc:
        error = ErrorRecord("runtime", str(exc))

    variables = {k: v for k, v in values.items() if not k.startswith("%")}
    return RunResult(outputs, variables, steps, error)
