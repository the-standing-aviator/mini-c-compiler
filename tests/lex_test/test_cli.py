"""词法阶段独立入口（python -m lexer）测试。"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from lexer.__main__ import _derive_run_out, main  # noqa: E402

RULES = ROOT / "rules" / "lex_rules.txt"
DEMO = ROOT / "tests" / "contract" / "fixtures" / "demo"


class LexerCliTest(unittest.TestCase):
    def test_gen_writes_reports(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            code = main(
                ["gen", "--rules", str(RULES), "--out", directory]
            )
            self.assertEqual(code, 0)
            names = {path.name for path in Path(directory).iterdir()}
            self.assertEqual(
                names,
                {
                    ".run_all_lexer_manifest.json",
                    "lex_nfa.dot",
                    "lex_dfa_raw.json",
                    "lex_dfa.json",
                    "lex_dfa.dot",
                    "lex_report.txt",
                },
            )

    def test_invalid_rules_invalidate_only_managed_reports(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            rules = out / "rules.txt"
            rules.write_bytes(RULES.read_bytes())
            args = ["gen", "--rules", str(rules), "--out", directory]
            self.assertEqual(main(args), 0)
            (out / "lex_report.txt").write_bytes(b"keep")
            rules.write_bytes(b"EOF x")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 1)
            self.assertEqual({p.name for p in out.iterdir()}, {"rules.txt", "lex_report.txt"})
            self.assertEqual((out / "lex_report.txt").read_bytes(), b"keep")

    def test_run_writes_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            code = main(
                [
                    "run",
                    "--rules",
                    str(RULES),
                    "--source",
                    str(DEMO / "source.minic"),
                    "--out",
                    directory,
                ]
            )
            self.assertEqual(code, 0)
            actual = json.loads(
                (Path(directory) / "tokens.json").read_text(encoding="utf-8")
            )
            expected = json.loads(
                (DEMO / "tokens.json").read_text(encoding="utf-8")
            )
            self.assertEqual(actual, expected)

    def test_run_lex_error_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "bad.minic"
            source.write_text("int @\n", encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(source),
                        "--out",
                        directory,
                    ]
                )
            self.assertEqual(code, 1)
            self.assertIn("词法错误 [1:5]", err.getvalue())

    def test_run_io_error_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(Path(directory) / "missing.minic"),
                        "--out",
                        directory,
                    ]
                )
            self.assertEqual(code, 2)

    def test_failed_rerun_removes_managed_tokens_and_success_recreates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            out = work / "out"
            good = work / "good.minic"
            good.write_text("int x;\n", encoding="utf-8")
            bad = work / "bad.minic"
            bad.write_text("int @\n", encoding="utf-8")

            self.assertEqual(
                main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(good),
                        "--out",
                        str(out),
                    ]
                ),
                0,
            )
            tokens = out / "tokens.json"
            manifest = out / ".lexer_manifest.json"
            self.assertTrue(tokens.exists())
            self.assertTrue(manifest.exists())
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(data["tool"], "mini-c-lexer")
            self.assertEqual(set(data["files"]), {"tokens.json"})

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(bad),
                        "--out",
                        str(out),
                    ]
                )
            self.assertEqual(code, 1)
            self.assertFalse(tokens.exists())
            self.assertFalse(manifest.exists())
            self.assertIn("词法错误 [1:5]", err.getvalue())

            self.assertEqual(
                main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(good),
                        "--out",
                        str(out),
                    ]
                ),
                0,
            )
            self.assertTrue(tokens.exists())
            self.assertTrue(manifest.exists())

    def test_failed_run_preserves_unmanaged_user_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            out = work / "out"
            out.mkdir()
            user_tokens = out / "tokens.json"
            user_tokens.write_text('{"user": true}\n', encoding="utf-8")
            bad = work / "bad.minic"
            bad.write_text("int @\n", encoding="utf-8")

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(bad),
                        "--out",
                        str(out),
                    ]
                )
            self.assertEqual(code, 1)
            self.assertEqual(
                user_tokens.read_text(encoding="utf-8"), '{"user": true}\n'
            )
            self.assertFalse((out / ".lexer_manifest.json").exists())

    def test_failed_run_preserves_modified_managed_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            out = work / "out"
            good = work / "good.minic"
            good.write_text("int x;\n", encoding="utf-8")
            bad = work / "bad.minic"
            bad.write_text("int @\n", encoding="utf-8")

            self.assertEqual(
                main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(good),
                        "--out",
                        str(out),
                    ]
                ),
                0,
            )
            tokens = out / "tokens.json"
            tokens.write_text("user modified\n", encoding="utf-8")

            with contextlib.redirect_stderr(io.StringIO()):
                code = main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(bad),
                        "--out",
                        str(out),
                    ]
                )
            self.assertEqual(code, 1)
            self.assertEqual(
                tokens.read_text(encoding="utf-8"), "user modified\n"
            )

    def test_run_refuses_to_overwrite_source_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "tokens.json"
            source.write_text("int x;\n", encoding="utf-8")

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = main(
                    [
                        "run",
                        "--rules",
                        str(RULES),
                        "--source",
                        str(source),
                        "--out",
                        str(work),
                    ]
                )
            self.assertEqual(code, 2)
            self.assertEqual(source.read_text(encoding="utf-8"), "int x;\n")
            self.assertIn("拒绝覆盖", err.getvalue())

    def test_run_refuses_to_overwrite_rules_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            out = work / "out"
            out.mkdir()
            rules = out / "tokens.json"
            rules.write_text(RULES.read_text(encoding="utf-8"), encoding="utf-8")
            before = rules.read_text(encoding="utf-8")
            source = work / "source.minic"
            source.write_text("int x;\n", encoding="utf-8")

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = main(
                    [
                        "run",
                        "--rules",
                        str(rules),
                        "--source",
                        str(source),
                        "--out",
                        str(out),
                    ]
                )
            self.assertEqual(code, 2)
            self.assertEqual(rules.read_text(encoding="utf-8"), before)
            self.assertIn("拒绝覆盖", err.getvalue())

    def test_gen_refuses_to_overwrite_rules_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            out = work / "out"
            out.mkdir()
            rules = out / "lex_report.txt"
            rules.write_text(RULES.read_text(encoding="utf-8"), encoding="utf-8")
            before = rules.read_text(encoding="utf-8")

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = main(
                    [
                        "gen",
                        "--rules",
                        str(rules),
                        "--out",
                        str(out),
                    ]
                )
            self.assertEqual(code, 2)
            self.assertEqual(rules.read_text(encoding="utf-8"), before)
            self.assertEqual({path.name for path in out.iterdir()}, {"lex_report.txt"})
            self.assertIn("拒绝覆盖", err.getvalue())

    def test_derive_out_dir(self) -> None:
        self.assertEqual(
            _derive_run_out("tests/mini_c_demo/basic.minic"),
            Path("output") / "basic",
        )
        self.assertEqual(
            _derive_run_out("dir/My Program!.minic"),
            Path("output") / "My_Program_",
        )
        for name in ["_generated.minic", ".minic"]:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    _derive_run_out(name)

    def test_generated_dfa_json_shape(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(
                main(["gen", "--rules", str(RULES), "--out", directory]), 0
            )
            raw = json.loads(
                (Path(directory) / "lex_dfa_raw.json").read_text(encoding="utf-8")
            )
            minimized = json.loads(
                (Path(directory) / "lex_dfa.json").read_text(encoding="utf-8")
            )
            self.assertFalse(raw["minimized"])
            self.assertTrue(minimized["minimized"])
            self.assertEqual(raw["kind"], "DFA")
            self.assertLess(len(minimized["states"]), len(raw["states"]))


if __name__ == "__main__":
    unittest.main()
