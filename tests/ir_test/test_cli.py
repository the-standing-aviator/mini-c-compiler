"""在临时目录中运行真实的 python -m irgen 命令。"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "tests/contract/fixtures/demo"
BASIC = ROOT / "tests/ir_test/fixtures/basic/ast.json"


class CommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd = Path(temp.name)
        self.out = self.cwd / "result"

    def cli(self, ast, *flags, status=0):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "irgen", "run", "--ast", str(ast), *flags],
            cwd=self.cwd,
            env=dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONIOENCODING="utf-8"),
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(bool(result.stderr), bool(status))
        return result.stderr

    def test_defaults_and_demo_files(self):
        self.cli(DEMO / "ast.json", "--exec")
        out = self.cwd / "output/demo"
        for name in ("ir.txt", "run.txt"):
            expected = (DEMO / name).read_text(encoding="utf-8").encode("utf-8")
            self.assertEqual((out / name).read_bytes(), expected)

    def test_deep_ast_json(self):
        # 直接拼接 3000 层加法，避免测试数据本身受 json.dumps 递归深度限制。
        one = '{"kind":"Number","value":1,"line":1,"column":1}'
        add = '{"kind":"BinaryOp","op":"+","line":1,"column":1,"left":'
        expr = add * 3000 + one + (',"right":' + one + '}') * 3000
        source = ('{"kind":"Program","line":1,"column":1,"statements":['
                  '{"kind":"Write","line":1,"column":1,"value":' + expr + '}]}')
        ast = self.cwd / "deep.json"
        ast.write_text(source, encoding="utf-8")
        self.cli(ast, "--exec", "--out", self.out)
        report = (self.out / "run.txt").read_text(encoding="utf-8")
        self.assertIn("# stdout\n3001\n", report)
        self.assertIn("# steps\n3001\n", report)

        ast.write_text(source[:-1], encoding="utf-8")
        self.cli(ast, "--out", self.out, status=2)
        self.assertFalse((self.out / "ir.txt").exists())

    def test_stdin_and_compile_only(self):
        inputs = self.cwd / "inputs.txt"
        inputs.write_text(" # 输入\n\n+5\n-2\n", encoding="utf-8")
        self.cli(BASIC, "--exec", "--stdin", inputs, "--out", self.out)
        report = (self.out / "run.txt").read_text(encoding="utf-8")
        self.assertEqual(report, "# stdin\n5\n-2\n# stdout\n14\n# variables\nsum=14\nx=0\n# steps\n53\n")
        ast = self.cwd / "empty.json"
        ast.write_text('{"kind":"Program","line":1,"column":1,"statements":[]}', encoding="utf-8")
        self.cli(ast, "--out", self.out)
        self.assertEqual((self.out / "ir.txt").read_bytes(), b"")
        self.assertFalse((self.out / "run.txt").exists())

    def test_runtime_failure_writes_report(self):
        self.cli(DEMO / "ast.json", "--exec", "--out", self.out)
        error = self.cli(BASIC, "--exec", "--out", self.out, status=1)
        self.assertIn("输入数据不足", error)
        self.assertTrue((self.out / "ir.txt").is_file())
        report = (self.out / "run.txt").read_text(encoding="utf-8")
        self.assertIn("# variables\nsum=0\n# steps\n1\n# error\n" + error, report)

    def test_bad_inputs(self):
        path = self.cwd / "bad.json"
        self.cli(path, "--out", self.out, status=2)
        for text in ("{", "[]", '{"kind":"Program","line":1,"column":1}'):
            path.write_text(text, encoding="utf-8")
            self.cli(path, "--out", self.out, status=2)
        path.write_text("5\n3_0\n", encoding="utf-8")
        self.cli(BASIC, "--out", self.out, "--stdin", path, status=2)
        self.cli(BASIC, "--out", self.out, "--exec", "--stdin", path, status=2)
        self.assertFalse(self.out.exists())

    def test_unknown_operator_is_ir_error(self):
        data = json.loads((DEMO / "ast.json").read_text(encoding="utf-8"))
        data["statements"][1]["condition"]["op"] = "^"
        path = self.cwd / "unsupported.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        error = self.cli(path, "--out", self.out, status=1)
        self.assertIn("中间代码错误 [2:8]", error)
        self.assertFalse(self.out.exists())

    def test_input_path_is_protected(self):
        path = self.cwd / "ir.txt"
        source = (DEMO / "ast.json").read_bytes()
        path.write_bytes(source)
        self.cli(path, "--out", self.cwd, status=2)
        self.assertEqual(path.read_bytes(), source)

    def test_unrelated_report_is_not_removed(self):
        path = self.cwd / "run.txt"
        notes = b"# stdin\nmy notes\n"
        path.write_bytes(notes)
        self.cli(self.cwd / "missing.json", "--out", self.cwd, status=2)
        self.assertEqual(path.read_bytes(), notes)
        self.cli(BASIC, "--out", self.cwd)
        self.assertEqual(path.read_bytes(), notes)
        self.cli(BASIC, "--exec", "--out", self.cwd, status=2)
        self.assertEqual(path.read_bytes(), notes)

    def test_failed_rerun_clears_only_irgen_outputs(self):
        self.cli(DEMO / "ast.json", "--exec", "--out", self.out)
        ast = self.out / "ast.json"
        ast.write_bytes(b"{")
        self.cli(ast, "--out", self.out, status=2)
        self.assertEqual(list(self.out.iterdir()), [ast])
        self.assertEqual(ast.read_bytes(), b"{")
        self.cli(DEMO / "ast.json", "--out", self.out)
        self.assertTrue((self.out / "ir.txt").is_file())
        self.cli(self.cwd / "missing.json", "--out", self.out, status=2)
        self.assertEqual(list(self.out.iterdir()), [ast])

    def test_unmanaged_ir_is_not_overwritten(self):
        self.out.mkdir()
        ir = self.out / "ir.txt"
        ir.write_bytes(b"write 42\n")
        self.cli(DEMO / "ast.json", "--out", self.out, status=2)
        self.assertEqual(ir.read_bytes(), b"write 42\n")

    def test_edited_output_is_preserved(self):
        for name in ("ir.txt", "run.txt"):
            with self.subTest(name=name):
                out = self.cwd / Path(name).stem
                self.cli(DEMO / "ast.json", "--exec", "--out", out)
                path = out / name
                edited = path.read_bytes() + b"my notes\n"
                path.write_bytes(edited)
                self.cli(DEMO / "ast.json", "--exec", "--out", out, status=2)
                self.assertEqual(path.read_bytes(), edited)

    def test_manifest_is_protected_as_input(self):
        self.cli(DEMO / "ast.json", "--exec", "--out", self.out)
        before = {p.name: p.read_bytes() for p in self.out.iterdir()}
        self.assertIn(".irgen_manifest.json", before)
        self.cli(self.out / ".irgen_manifest.json", "--out", self.out, status=2)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, before)

    def test_corrupt_manifest_does_not_authorize_cleanup(self):
        self.cli(DEMO / "ast.json", "--exec", "--out", self.out)
        manifest = self.out / ".irgen_manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["files"]["ast.json"] = data["files"]["ir.txt"]
        (self.out / "ast.json").write_bytes((self.out / "ir.txt").read_bytes())
        for invalid in ("{", json.dumps(data)):
            with self.subTest(invalid=invalid):
                manifest.write_text(invalid, encoding="utf-8")
                before = {p.name: p.read_bytes() for p in self.out.iterdir()}
                error = self.cli(DEMO / "ast.json", "--out", self.out, status=2)
                self.assertIn(manifest.name, error)
                self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, before)
