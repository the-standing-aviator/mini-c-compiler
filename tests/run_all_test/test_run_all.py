"""一键入口 run_all.py 的集成测试。"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_all  # noqa: E402

DEMO = ROOT / "tests" / "contract" / "fixtures" / "demo"
BASIC = ROOT / "tests" / "mini_c_demo" / "basic.minic"


def _visible_files(directory: Path) -> set[str]:
    return {
        path.name
        for path in directory.iterdir()
        if not path.name.startswith(".")
    }


class RunAllTest(unittest.TestCase):
    def call(self, args: list[str]) -> tuple[int, str]:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = run_all.main(args)
        return code, stderr.getvalue()

    def test_full_demo_and_stage_pruning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "result"
            out.mkdir()
            notes = out / "notes.txt"
            notes.write_text("keep me\n", encoding="utf-8")

            code, error = self.call(
                [str(DEMO / "source.minic"), "--out", str(out)]
            )
            self.assertEqual(code, 0, error)
            self.assertEqual(error, "")
            self.assertEqual(
                _visible_files(out),
                {"tokens.json", "ast.json", "ast.dot", "ir.txt", "notes.txt"},
            )
            self.assertEqual(
                json.loads((out / "tokens.json").read_text(encoding="utf-8")),
                json.loads((DEMO / "tokens.json").read_text(encoding="utf-8")),
            )
            self.assertEqual(
                json.loads((out / "ast.json").read_text(encoding="utf-8")),
                json.loads((DEMO / "ast.json").read_text(encoding="utf-8")),
            )
            self.assertEqual(
                (out / "ir.txt").read_text(encoding="utf-8"),
                (DEMO / "ir.txt").read_text(encoding="utf-8"),
            )
            self.assertFalse((out / "run.txt").exists())
            self.assertTrue((out / ".irgen_manifest.json").is_file())

            code, error = self.call(
                [str(DEMO / "source.minic"), "--stage", "parser", "--out", str(out)]
            )
            self.assertEqual(code, 0, error)
            self.assertEqual(
                _visible_files(out),
                {"tokens.json", "ast.json", "ast.dot", "notes.txt"},
            )
            self.assertFalse((out / ".irgen_manifest.json").exists())

            code, error = self.call(
                [str(DEMO / "source.minic"), "--stage", "lexer", "--out", str(out)]
            )
            self.assertEqual(code, 0, error)
            self.assertEqual(_visible_files(out), {"tokens.json", "notes.txt"})
            self.assertTrue(notes.is_file())

    def test_default_basic_exec_uses_basic_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "basic"
            code, error = self.call(["--exec", "--out", str(out)])
            self.assertEqual(code, 0, error)
            report = (out / "run.txt").read_text(encoding="utf-8")
            self.assertIn("# stdin\n5\n# stdout\n14\n", report)
            for name in ("tokens.json", "ast.json", "ast.dot", "ir.txt", "run.txt"):
                self.assertTrue((out / name).is_file(), name)

    def test_explicit_stdin_overrides_default_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "basic"
            stdin = work / "input.txt"
            stdin.write_text("5\n", encoding="utf-8")
            code, error = self.call(
                [str(BASIC), "--exec", "--stdin", str(stdin), "--out", str(out)]
            )
            self.assertEqual(code, 0, error)
            report = (out / "run.txt").read_text(encoding="utf-8")
            self.assertIn("# stdin\n5\n# stdout\n14\n", report)

    def test_explicit_source_exec_defaults_to_empty_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "basic"
            code, error = self.call([str(BASIC), "--exec", "--out", str(out)])
            self.assertEqual(code, 1, error)
            self.assertTrue((out / "ir.txt").is_file())
            report = (out / "run.txt").read_text(encoding="utf-8")
            self.assertIn("# error\n", report)
            self.assertIn("输入数据不足", error)

    def test_lexer_failure_removes_previous_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "result"
            good = work / "good.minic"
            good.write_text("int x;\n", encoding="utf-8")
            bad = work / "bad.minic"
            bad.write_text("int @\n", encoding="utf-8")

            code, error = self.call([str(good), "--out", str(out)])
            self.assertEqual(code, 0, error)
            self.assertTrue((out / "ir.txt").is_file())

            code, error = self.call([str(bad), "--out", str(out)])
            self.assertEqual(code, 1, error)
            self.assertIn("词法错误", error)
            self.assertEqual(_visible_files(out), set())
            self.assertFalse((out / "tokens.json").exists())
            self.assertFalse((out / "ast.json").exists())
            self.assertFalse((out / "ir.txt").exists())

    def test_parser_failure_removes_downstream_but_keeps_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "result"
            good = work / "good.minic"
            good.write_text("int x;\n", encoding="utf-8")
            bad = work / "bad.minic"
            bad.write_text("int x = ;\n", encoding="utf-8")

            code, error = self.call([str(good), "--out", str(out)])
            self.assertEqual(code, 0, error)
            code, error = self.call([str(bad), "--out", str(out)])
            self.assertEqual(code, 1, error)
            self.assertIn("语法错误", error)
            self.assertEqual(_visible_files(out), {"tokens.json"})
            self.assertFalse((out / "ast.json").exists())
            self.assertFalse((out / "ir.txt").exists())

    def test_compile_only_rerun_prunes_previous_run_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "result"
            code, error = self.call(
                [str(BASIC), "--exec", "--out", str(out)]
            )
            self.assertEqual(code, 1, error)
            self.assertTrue((out / "run.txt").is_file())

            code, error = self.call([str(BASIC), "--out", str(out)])
            self.assertEqual(code, 0, error)
            self.assertFalse((out / "run.txt").exists())
            self.assertTrue((out / "ir.txt").is_file())

    def test_unrelated_run_report_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "result"
            out.mkdir()
            run_report = out / "run.txt"
            run_report.write_text("notes\n", encoding="utf-8")

            code, error = self.call(
                [str(DEMO / "source.minic"), "--out", str(out)]
            )
            self.assertEqual(code, 0, error)
            self.assertEqual(run_report.read_text(encoding="utf-8"), "notes\n")

    def test_argument_and_stdin_errors_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "source.minic"
            source.write_text("int x;\n", encoding="utf-8")
            stdin = work / "stdin.txt"
            stdin.write_text("5\n", encoding="utf-8")

            code, _ = self.call(
                [str(source), "--stdin", str(stdin), "--out", str(work / "a")]
            )
            self.assertEqual(code, 2)

            code, _ = self.call(
                [
                    str(source),
                    "--stage",
                    "parser",
                    "--exec",
                    "--out",
                    str(work / "b"),
                ]
            )
            self.assertEqual(code, 2)

            bad_stdin = work / "bad.txt"
            bad_stdin.write_text("5\nhello\n", encoding="utf-8")
            code, _ = self.call(
                [
                    str(source),
                    "--exec",
                    "--stdin",
                    str(bad_stdin),
                    "--out",
                    str(work / "c"),
                ]
            )
            self.assertEqual(code, 2)
            self.assertFalse((work / "c" / "ir.txt").exists())
            self.assertFalse((work / "c" / "run.txt").exists())

    def test_default_output_directory_and_reserved_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "foo.minic"
            source.write_text("int x;\n", encoding="utf-8")
            old_cwd = Path.cwd()
            try:
                os.chdir(work)
                code, error = self.call(
                    [str(source), "--stage", "lexer"]
                )
                self.assertEqual(code, 0, error)
                self.assertTrue((work / "output" / "foo" / "tokens.json").is_file())

                code, error = self.call(["--stage", "lexer"])
                self.assertEqual(code, 0, error)
                self.assertTrue(
                    (work / "output" / "basic" / "tokens.json").is_file()
                )

                reserved = work / "_generated.minic"
                reserved.write_text("int x;\n", encoding="utf-8")
                code, _ = self.call([str(reserved), "--stage", "lexer"])
                self.assertEqual(code, 2)
                self.assertFalse((work / "output" / "_generated").exists())
            finally:
                os.chdir(old_cwd)

    def test_unmanaged_outputs_are_not_overwritten_or_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "result"
            out.mkdir()
            tokens = out / "tokens.json"
            tokens.write_text("user content\n", encoding="utf-8")
            source = work / "source.minic"
            source.write_text("int x;\n", encoding="utf-8")

            code, error = self.call(
                [str(source), "--stage", "lexer", "--out", str(out)]
            )
            self.assertEqual(code, 2)
            self.assertIn("拒绝覆盖", error)
            self.assertEqual(tokens.read_text(encoding="utf-8"), "user content\n")

    def test_input_file_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "result"
            out.mkdir()
            source = out / "ast.json"
            source.write_text("int x;\n", encoding="utf-8")

            code, error = self.call([str(source), "--out", str(out)])
            self.assertEqual(code, 2)
            self.assertIn("拒绝覆盖", error)
            self.assertEqual(source.read_text(encoding="utf-8"), "int x;\n")


if __name__ == "__main__":
    unittest.main()
