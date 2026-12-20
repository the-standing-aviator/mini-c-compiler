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
                    "lex_nfa.dot",
                    "lex_dfa_raw.json",
                    "lex_dfa.json",
                    "lex_dfa.dot",
                    "lex_report.txt",
                },
            )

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
