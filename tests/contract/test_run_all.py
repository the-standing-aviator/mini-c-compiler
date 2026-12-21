"""从干净的工作目录运行统一入口，不依赖 PYTHONPATH 或已有的输出文件。"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "tests/mini_c_demo"
FIXTURE = ROOT / "tests/contract/fixtures/demo"


class RunAllTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd = Path(temp.name)
        self.out = self.cwd / "output/basic"

    def cli(self, *args, status=0):
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "run_all.py"), *map(str, args)],
            cwd=self.cwd, env=env, capture_output=True, text=True, encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(bool(result.stderr), bool(status), result.stderr)
        return result

    def products(self):
        return {p.name for p in self.out.iterdir() if not p.name.startswith(".")}

    def test_basic_compile_and_execute(self):
        self.cli()
        self.assertEqual(self.products(), {"tokens.json", "ast.json", "ast.dot", "ir.txt"})
        result = self.cli("--exec")
        self.assertEqual(result.stdout, (SAMPLES / "basic.out").read_text(encoding="utf-8"))
        self.assertEqual(
            (self.out / "run.txt").read_text(encoding="utf-8"),
            "# stdin\n5\n# stdout\n14\n# variables\nsum=14\nx=0\n# steps\n53\n",
        )

    def test_pipeline_matches_contract_fixture(self):
        self.cli(FIXTURE / "source.minic", "--out", self.out, "--exec")
        for name in ("tokens.json", "ast.json"):
            self.assertEqual(
                json.loads((self.out / name).read_text(encoding="utf-8")),
                json.loads((FIXTURE / name).read_text(encoding="utf-8")),
            )
        for name in ("ir.txt", "run.txt"):
            self.assertEqual(
                (self.out / name).read_bytes(),
                (FIXTURE / name).read_text(encoding="utf-8").encode("utf-8"),
            )
        self.assertIn("digraph", (self.out / "ast.dot").read_text(encoding="utf-8"))

    def test_shorter_reruns_remove_only_managed_files(self):
        self.cli("--exec")
        notes = self.out / "notes.txt"
        notes.write_bytes(b"keep")
        self.cli("--stage", "irgen")
        self.assertNotIn("run.txt", self.products())
        self.cli("--stage", "parser")
        self.assertEqual(self.products(), {"tokens.json", "ast.json", "ast.dot", "notes.txt"})
        result = self.cli("--stage", "lexer")
        self.assertIn("tokens.json", result.stdout)
        self.assertEqual(self.products(), {"tokens.json", "notes.txt"})
        self.assertEqual(notes.read_bytes(), b"keep")

    def test_nested_if_and_failed_reruns(self):
        result = self.cli(SAMPLES / "nested.minic", "--exec", "--out", self.out)
        self.assertEqual(result.stdout, "11\n22\n")
        result = self.cli(SAMPLES / "error_parse.minic", "--out", self.out, status=1)
        self.assertIn("语法错误 [1:9]", result.stderr)
        self.assertEqual(self.products(), {"tokens.json"})
        result = self.cli(SAMPLES / "error_lex.minic", "--out", self.out, status=1)
        self.assertIn("词法错误 [1:9]", result.stderr)
        self.assertEqual(self.products(), set())

    def test_explicit_source_does_not_inherit_demo_input(self):
        result = self.cli(SAMPLES / "basic.minic", "--exec", status=1)
        self.assertIn("输入数据不足", result.stderr)
        report = (self.out / "run.txt").read_text(encoding="utf-8")
        self.assertIn("# error\n" + result.stderr, report)
        self.assertTrue((self.out / "ir.txt").is_file())

    def test_custom_stdin_and_invalid_line(self):
        inputs = self.cwd / "data.in"
        inputs.write_text("# 输入\n\n +3\n-2\n", encoding="utf-8")
        result = self.cli("--exec", "--stdin", inputs)
        self.assertEqual(result.stdout, "5\n")
        inputs.write_text("1\n2.0\n", encoding="utf-8")
        result = self.cli("--exec", "--stdin", inputs, status=2)
        self.assertIn("第 2 行", result.stderr)
        self.assertEqual(self.products(), set())

    def test_runtime_error_preserves_partial_output(self):
        source = self.cwd / "part one.minic"
        source.write_text("write(42); write(1/0);", encoding="utf-8")
        result = self.cli(source, "--exec", status=1)
        self.assertIn("除数为 0", result.stderr)
        report = (self.cwd / "output/part_one/run.txt").read_text(encoding="utf-8")
        self.assertIn("# stdout\n42\n", report)
        self.assertIn("# error\n" + result.stderr, report)

    def test_generator_reports_can_coexist(self):
        out = self.cwd / "output/_generated"
        self.cli("--gen", "lexer")
        self.cli("--gen", "parser")
        self.cli("--gen", "lexer")
        self.assertFalse(self.out.exists())
        self.assertEqual({p.name for p in out.iterdir() if not p.name.startswith(".")}, {
            "lex_nfa.dot", "lex_dfa_raw.json", "lex_dfa.json", "lex_dfa.dot", "lex_report.txt",
            "first_follow.txt", "lr0_items.txt", "parse_table.json", "parse_conflicts.txt",
        })
        self.assertIn("else", (out / "parse_conflicts.txt").read_text(encoding="utf-8"))

    def test_invalid_flags_and_missing_files(self):
        for args in [
            ("--stage", "lexer", "--exec"), ("--stdin", "data.in"),
            ("--gen", "parser", "--exec"), ("--gen", "lexer", "--stage", "parser"),
            ("--gen", "lexer", "a.minic"), ("missing.minic",),
            ("--exec", "--stdin", "missing.in"),
        ]:
            with self.subTest(args=args):
                self.cli(*args, status=2)
        self.assertFalse(self.out.exists())

    def test_reserved_name_needs_explicit_out(self):
        source = self.cwd / "_generated.minic"
        source.write_bytes(b"")
        self.cli(source, status=2)
        self.cli(source, "--out", self.out)
        self.assertEqual((self.out / "ir.txt").read_bytes(), b"")

    def test_protect_inputs_before_cleanup(self):
        self.cli("--exec")
        before = {p.name: p.read_bytes() for p in self.out.iterdir()}
        self.cli(self.out / "tokens.json", "--out", self.out, status=2)
        self.cli("--exec", "--stdin", self.out / "run.txt", status=2)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, before)

    def test_protect_edited_and_unmanaged_files(self):
        for name in ("ast.json", "run.txt"):
            with self.subTest(name=name):
                out = self.cwd / Path(name).stem
                self.cli("--out", out)
                path = out / name
                path.write_bytes(b"keep")
                result = self.cli("--out", out, "--exec", status=2)
                self.assertIn(name, result.stderr)
                self.assertEqual(path.read_bytes(), b"keep")

    def test_custom_report_directory_preserves_edits(self):
        self.cli("--gen", "parser", "--out", self.out)
        path = self.out / "first_follow.txt"
        path.write_bytes(b"keep")
        self.cli("--gen", "parser", "--out", self.out, status=2)
        self.assertEqual(path.read_bytes(), b"keep")
        self.assertFalse((self.cwd / "output/_generated").exists())

    def test_invalid_manifest_cannot_authorize_deletion(self):
        self.cli()
        manifest = self.out / ".run_all_manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["files"]["notes"] = data["files"]["ir.txt"]
        (self.out / "notes").write_bytes((self.out / "ir.txt").read_bytes())
        manifest.write_text(json.dumps(data), encoding="utf-8")
        before = {p.name: p.read_bytes() for p in self.out.iterdir()}
        self.cli(status=2)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, before)
