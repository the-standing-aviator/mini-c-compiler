"""从仓库根目录运行 python -m unittest discover -s tests/ir_test -v。"""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import common
from common import serialize
from irgen import IRError, IRGenerator, Instruction, generate
from irgen.interp import execute

DEMO = ROOT / "tests/contract/fixtures/demo"
BASIC = ROOT / "tests/ir_test/fixtures/basic"
EXAMPLES = ROOT / "tests/mini_c_demo"


def read_ast(folder):
    return json.loads((folder / "ast.json").read_text(encoding="utf-8"))


def node(kind, **fields):
    return {"kind": kind, "line": 1, "column": 1, **fields}


def program(*stmts):
    return node("Program", statements=list(stmts))


def number(value):
    return node("Number", value=value)


def identifier(name):
    return node("Identifier", name=name)


def binary(left, op, right):
    return node("BinaryOp", left=left, op=op, right=right)


def write(expr):
    return node("Write", value=expr)


class CodegenTests(unittest.TestCase):
    def test_shared_program_produces_shared_instructions(self):
        ast = serialize.read_ast(DEMO / "ast.json")
        code = generate(ast)
        self.assertEqual(code, generate(ast.to_dict()))
        self.assertEqual(code[0], common.Instruction("=", result="x", arg1="1"))
        self.assertIs(Instruction, common.Instruction)

    def test_generation_errors_are_shared_compiler_errors(self):
        bad_op = binary(number(1), "^", number(2))
        for ast in (number(1), program(write(bad_op))):
            with self.subTest(ast=ast):
                with self.assertRaises(common.CompilerError) as ctx:
                    generate(ast)
                self.assertIsInstance(ctx.exception, common.IRError)
                self.assertIsInstance(ctx.exception.record, common.ErrorRecord)
                self.assertEqual(ctx.exception.stage, "irgen")
        self.assertIs(IRError, common.IRError)

    def test_program_object_uses_contract_serialization(self):
        class Program:
            def to_dict(self):
                return program(write(number(12)))

        self.assertEqual(generate(Program()), [Instruction("write", arg1="12")])

    def test_demo_and_reuse(self):
        ast = read_ast(DEMO)
        original = deepcopy(ast)
        generator = IRGenerator()
        first = generator.generate(ast)
        self.assertEqual(generator.generate(program()), [])
        self.assertEqual(first, generator.generate(ast))
        self.assertEqual(first, generate(ast))
        self.assertEqual(ast, original)
        self.assertEqual(
            [inst.format() for inst in first],
            (DEMO / "ir.txt").read_text(encoding="utf-8").splitlines(),
        )
        self.assertEqual(first[3].to_dict(), {
            "op": "ifFalse", "result": None, "arg1": "%t0", "arg2": "L1",
        })

    def test_postorder_and_direct_write(self):
        left = binary(number(8), "-", number(2))
        right = binary(number(3), "*", number(4))
        code = generate(program(write(binary(left, "+", right)), write(number(0))))
        self.assertEqual([i.format() for i in code], [
            "%t0 = 8 - 2", "%t1 = 3 * 4", "%t2 = %t0 + %t1", "write %t2", "write 0",
        ])
        self.assertEqual(execute(code).outputs, [18, 0])

    def test_deep_left_and_right_expressions(self):
        depth = 2000
        left = number(1)
        right = number(7)
        for _ in range(depth):
            left = binary(left, "+", number(1))
            right = binary(number(10), "-", right)
        code = generate(program(write(left), write(right)))
        self.assertEqual(code[depth - 1].format(), "%t1999 = %t1998 + 1")
        self.assertEqual(code[depth + 1].format(), "%t2000 = 10 - 7")
        self.assertEqual(code[-2].format(), "%t3999 = 10 - %t3998")
        self.assertEqual(execute(code).outputs, [2001, 7])

    def test_deep_blocks_and_conditionals(self):
        stmt = write(number(7))
        for _ in range(1200):
            stmt = node("If", condition=number(1), then_branch=stmt,
                        else_branch=write(number(0)))
            stmt = node("Block", statements=[stmt])
        code = generate(program(stmt, write(number(8))))
        self.assertEqual(code[0].format(), "ifFalse 1 goto L0")
        self.assertEqual(code[-2].format(), "L1:")
        result = execute(code)
        self.assertIsNone(result.error)
        self.assertEqual(result.outputs, [7, 8])

    def test_deep_while_labels_and_exits(self):
        stmt = write(number(0))
        for _ in range(1200):
            stmt = node("While", condition=number(0), body=stmt)
        code = generate(program(stmt, write(number(9))))
        self.assertEqual([i.format() for i in code[-3:]], ["goto L0", "L1:", "write 9"])
        self.assertEqual(execute(code).outputs, [9])

    def test_deep_validation_preserves_first_error_and_reuse(self):
        first = node("Read", name="x", line=7, column=4)
        expr = binary(first, "+", node("Return", line=8, column=2))
        for _ in range(1500):
            expr = binary(expr, "+", number(1))
        generator = IRGenerator()
        with self.assertRaises(IRError) as ctx:
            generator.generate(program(write(expr)))
        self.assertEqual((ctx.exception.line, ctx.exception.column), (7, 4))
        self.assertEqual(generator.generate(program(write(number(1))))[0].format(), "write 1")

    def test_shared_subtree_is_valid_but_cycle_is_rejected(self):
        expr = binary(number(3), "-", number(1))
        tree = program(write(binary(expr, "+", expr)))
        self.assertEqual(execute(generate(tree)).outputs, [4])
        expr["left"] = expr
        with self.assertRaisesRegex(IRError, "循环引用"):
            generate(tree)

    def test_iterative_json_decoder_handles_strings_and_rejects_bad_syntax(self):
        data = {"name": '括号 []{}、引号 "、换行\n', "values": [1, None, {}, [], False]}
        self.assertEqual(serialize.decode_deep_json(json.dumps(data, indent=2)), data)
        for text in ('{"key" 1}', '{"key":1,}', '[1,]', '[1 2]', '{"x":[]', '{}[]', '[}'):
            with self.subTest(text=text), self.assertRaises(json.JSONDecodeError):
                serialize.decode_deep_json(text)

    def test_nested_control_flow_and_namespaces(self):
        # 外层 if 的标签先分配，内层 while 的标签先定义。
        loop = node("While", condition=identifier("L0"),
                    body=node("Assign", name="L0", value=number(0)))
        ast = program(
            node("VarDecl", name="t0", init=None),
            node("Read", name="L0"),
            node("Read", name="t0"),
            node("Assign", name="u_t0", value=number(2)),
            node("If", condition=identifier("L0"), then_branch=loop,
                 else_branch=write(number(42))),
            write(binary(identifier("t0"), "+", identifier("u_t0"))),
        )
        code = generate(ast)
        self.assertEqual([i.arg1 for i in code if i.op == "label"], ["L2", "L3", "L0", "L1"])
        result = execute(code, [1, 9])
        self.assertIsNone(result.error)
        self.assertEqual(result.variables, {"t0": 9, "u_t0": 2, "L0": 0})
        self.assertEqual(result.outputs, [11])
        self.assertEqual(execute(code, [0, 9]).outputs, [42, 11])

    def test_if_without_else_and_negative_truth(self):
        ast = program(node("Read", name="x"),
                      node("If", condition=identifier("x"),
                           then_branch=write(number(1)), else_branch=None))
        code = generate(ast)
        self.assertEqual([i.format() for i in code], ["read x", "ifFalse x goto L0", "write 1", "L0:"])
        self.assertEqual(execute(code, [-1]).outputs, [1])
        result = execute(code, [0], max_steps=2)
        self.assertEqual((result.outputs, result.steps, result.error), ([], 2, None))

    def test_nested_loops_recompute_both_conditions(self):
        def countdown(name, body):
            decrement = node("Assign", name=name,
                             value=binary(identifier(name), "-", number(1)))
            return node("While", condition=binary(identifier(name), ">", number(0)),
                        body=node("Block", statements=[*body, decrement]))

        tree = program(
            node("Assign", name="x", value=number(2)),
            countdown("x", [
                node("Assign", name="y", value=number(2)),
                countdown("y", [write(identifier("x")), write(identifier("y"))]),
            ]),
        )
        result = execute(generate(tree), max_steps=100)
        self.assertIsNone(result.error)
        self.assertEqual(result.outputs, [2, 2, 2, 1, 1, 2, 1, 1])
        self.assertEqual(result.variables, {"x": 0, "y": 0})

    def test_invalid_nodes_and_error_recovery(self):
        generator = IRGenerator()
        for ast in (None, number(1), program(node("Return")), program(write(number(True))),
                    program(write(number(-1))), program(node("Read", name="if")),
                    program(node("Read", name="a.b")), program(node("Read", name="x", line=0)),
                    program(write(node("Read", name="x"))), program(node("Read", name="%t0"))):
            with self.subTest(ast=ast), self.assertRaises(IRError):
                generator.generate(ast)
        bad = binary(number(1), "^", number(2))
        bad.update(line=7, column=12)
        with self.assertRaises(IRError) as ctx:
            generator.generate(program(write(number(3)), write(bad)))
        error = ctx.exception.record
        self.assertEqual((error.stage, error.line, error.column, error.lexeme), ("irgen", 7, 12, "^"))
        self.assertEqual(generator.generate(program()), [])


class InterpreterTests(unittest.TestCase):
    def test_execute_shared_instructions(self):
        result = execute([common.Instruction("write", arg1="7")])
        self.assertIsNone(result.error)
        self.assertEqual((result.outputs, result.steps), ([7], 1))

    def test_basic_sample(self):
        code = generate(read_ast(BASIC))
        inputs = (EXAMPLES / "basic.in").read_text().splitlines()
        expected = (EXAMPLES / "basic.out").read_text().splitlines()
        result = execute(code, map(int, inputs))
        self.assertIsNone(result.error)
        self.assertEqual(result.outputs, list(map(int, expected)))
        self.assertEqual(result.variables, {"sum": 14, "x": 0})

    def test_exact_step_limit(self):
        code = generate(read_ast(DEMO))
        ok = execute(code, max_steps=49)
        self.assertEqual((ok.outputs, ok.steps, ok.error), ([10], 49, None))
        fail = execute(code, max_steps=48)
        self.assertEqual((fail.steps, fail.outputs, fail.variables), (48, [], {"x": 10}))
        self.assertEqual(fail.error.message, "执行步数超限")
        self.assertIsNone(execute([], max_steps=0).error)

    def test_comparisons_return_integers(self):
        for op, expected in {"<": 1, ">": 0, "==": 0, "!=": 1, "<=": 1, ">=": 0}.items():
            with self.subTest(op=op):
                code = generate(program(write(binary(number(1), op, number(2)))))
                values = execute(code).outputs
                self.assertEqual(values, [expected])
                self.assertIs(type(values[0]), int)

    def test_truncating_division(self):
        code = generate(program(node("Read", name="x"), node("Read", name="y"),
                                write(binary(identifier("x"), "/", identifier("y")))))
        for x, y, expected in [(-7, 2, -3), (7, -2, -3), (-7, -2, 3), (10**60 + 1, 2, 5 * 10**59)]:
            with self.subTest(x=x, y=y):
                self.assertEqual(execute(code, [x, y]).outputs, [expected])

    def test_runtime_errors_keep_partial_results(self):
        for last, message in [
            (node("Read", name="x"), "输入数据不足"),
            (write(identifier("y")), "变量 y 未初始化"),
            (write(binary(number(3), "/", number(0))), "除数为 0"),
        ]:
            with self.subTest(message=message):
                code = generate(program(node("Assign", name="x", value=number(7)),
                                        write(identifier("x")), last))
                result = execute(code)
                self.assertEqual((result.steps, result.outputs, result.variables), (2, [7], {"x": 7}))
                self.assertIsInstance(result.error, common.ErrorRecord)
                self.assertEqual(result.error.format(), f"运行时错误 [-:-]：{message}")

    def test_invalid_jump(self):
        result = execute([Instruction("goto", arg1="L9")])
        self.assertEqual(result.steps, 0)
        self.assertEqual(result.error.stage, "runtime")
