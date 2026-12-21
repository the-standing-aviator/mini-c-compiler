"""Mini-C AST → 未优化的三地址代码，见契约 §6。"""

from common.errors import IRError
from common.instruction import BINARY_OPS, Instruction

from .ast_input import ProgramLike, as_program


class IRGenerator:
    def generate(self, ast: dict | ProgramLike) -> list[Instruction]:
        program = as_program(ast)
        # 换新列表，重用生成器时不改变调用方已经拿到的结果。
        self._code: list[Instruction] = []
        self._temps = 0
        self._labels = 0
        for stmt in program["statements"]:
            self._stmt(stmt)
        return self._code

    def _label(self) -> str:
        label = f"L{self._labels}"
        self._labels += 1
        return label

    def _expr(self, node: dict) -> str:
        """返回结果所在的操作数。只有二元运算才需要临时变量。"""
        if node["kind"] == "Number":
            return str(node["value"])
        if node["kind"] == "Identifier":
            return node["name"]

        op = node["op"]
        if op not in BINARY_OPS:
            raise IRError(f"不支持的二元运算符 {op!r}", node["line"], node["column"], op)
        left = self._expr(node["left"])
        right = self._expr(node["right"])
        temp = f"%t{self._temps}"
        self._temps += 1
        self._code.append(Instruction(op, temp, left, right))
        return temp

    def _stmt(self, node: dict) -> None:
        emit = self._code.append
        match node["kind"]:
            case "Block":
                for stmt in node["statements"]:
                    self._stmt(stmt)
            case "VarDecl" | "Assign":
                expr = node["init"] if node["kind"] == "VarDecl" else node["value"]
                if expr is not None:
                    emit(Instruction("=", result=node["name"], arg1=self._expr(expr)))
            case "Read":
                emit(Instruction("read", result=node["name"]))
            case "Write":
                emit(Instruction("write", arg1=self._expr(node["value"])))
            case "If":
                # 外层先占用标签。没有 else 时，假分支直接跳到汇合点。
                other = node["else_branch"]
                false_label = self._label()
                end = self._label() if other is not None else false_label
                condition = self._expr(node["condition"])
                emit(Instruction("ifFalse", arg1=condition, arg2=false_label))
                self._stmt(node["then_branch"])
                if other is not None:
                    emit(Instruction("goto", arg1=end))
                    emit(Instruction("label", arg1=false_label))
                    self._stmt(other)
                emit(Instruction("label", arg1=end))
            case "While":
                head, end = self._label(), self._label()
                # 回跳要重新计算条件，循环头必须位于条件表达式之前。
                emit(Instruction("label", arg1=head))
                condition = self._expr(node["condition"])
                emit(Instruction("ifFalse", arg1=condition, arg2=end))
                self._stmt(node["body"])
                emit(Instruction("goto", arg1=head))
                emit(Instruction("label", arg1=end))


def generate(ast: dict | ProgramLike) -> list[Instruction]:
    return IRGenerator().generate(ast)
