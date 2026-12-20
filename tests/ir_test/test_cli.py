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
        path.write_bytes(b"notes")
        self.cli(BASIC, "--out", self.cwd)
        self.assertEqual(path.read_bytes(), b"notes")

    def test_failed_rerun_clears_previous_execution(self):
        self.cli(DEMO / "ast.json", "--exec", "--out", self.out)
        self.cli(self.cwd / "missing.json", "--out", self.out, status=2)
        self.assertFalse((self.out / "run.txt").exists())
