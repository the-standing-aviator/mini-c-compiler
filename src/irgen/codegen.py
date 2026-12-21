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
        """后序遍历表达式，返回常量、变量名或临时变量名。"""
        stack = [(node, False)]
        operands: list[str] = []

        while stack:
            current, visited = stack.pop()
            if current["kind"] == "Number":
                operands.append(str(current["value"]))
                continue
            if current["kind"] == "Identifier":
                operands.append(current["name"])
                continue

            op = current["op"]
            if not visited:
                if op not in BINARY_OPS:
                    raise IRError(f"不支持的二元运算符 {op!r}",
                                  current["line"], current["column"], op)
                # 后进先出：先处理左子树，再处理右子树，最后回到当前运算符。
                stack.append((current, True))
                stack.append((current["right"], False))
                stack.append((current["left"], False))
                continue

            # 右操作数最后入栈，减法和除法尤其要注意取值顺序。
            right = operands.pop()
            left = operands.pop()
            temp = f"%t{self._temps}"
            self._temps += 1
            self._code.append(Instruction(op, temp, left, right))
            operands.append(temp)

        return operands.pop()

    def _stmt(self, node: dict) -> None:
        """栈里保存待翻译的语句，以及必须等子语句结束后才能追加的指令。"""
        stack: list[dict | Instruction] = [node]
        emit = self._code.append
        while stack:
            current = stack.pop()
            if isinstance(current, Instruction):
                emit(current)
                continue

            match current["kind"]:
                case "Block":
                    stack.extend(reversed(current["statements"]))
                case "VarDecl" | "Assign":
                    expr = current["init"] if current["kind"] == "VarDecl" else current["value"]
                    if expr is not None:
                        emit(Instruction("=", result=current["name"], arg1=self._expr(expr)))
                case "Read":
                    emit(Instruction("read", result=current["name"]))
                case "Write":
                    emit(Instruction("write", arg1=self._expr(current["value"])))
                case "If":
                    other = current["else_branch"]
                    false_label = self._label()
                    end = self._label() if other is not None else false_label
                    condition = self._expr(current["condition"])
                    emit(Instruction("ifFalse", arg1=condition, arg2=false_label))

                    # 倒序压栈，让真分支最先处理，汇合标签最后输出。
                    stack.append(Instruction("label", arg1=end))
                    if other is not None:
                        stack.append(other)
                        stack.append(Instruction("label", arg1=false_label))
                        stack.append(Instruction("goto", arg1=end))
                    stack.append(current["then_branch"])
                case "While":
                    head, end = self._label(), self._label()
                    # 回跳到条件计算之前，每次迭代都会重新求值。
                    emit(Instruction("label", arg1=head))
                    condition = self._expr(current["condition"])
                    emit(Instruction("ifFalse", arg1=condition, arg2=end))
                    stack.append(Instruction("label", arg1=end))
                    stack.append(Instruction("goto", arg1=head))
                    stack.append(current["body"])


def generate(ast: dict | ProgramLike) -> list[Instruction]:
    return IRGenerator().generate(ast)
