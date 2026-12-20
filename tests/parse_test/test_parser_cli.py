"""``python -m parser`` 生成器/分析器命令行自测（使用 mock，不落盘）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import parser.__main__ as cli  # noqa: E402
from parser.errors import ParseError  # noqa: E402


class ParserCliTest(unittest.TestCase):
    def test_gen_writes_four_reports(self) -> None:
        fake_parser = mock.Mock()
        fake_parser.first_follow_text.return_value = "FIRST"
        fake_parser.lr0_items_text.return_value = "LR0"
        fake_parser.parse_table_dict.return_value = {"kind": "SLR(1)"}
        fake_parser.conflicts_text.return_value = "无冲突"
        with (
            mock.patch.object(cli, "build_parser", return_value=fake_parser),
            mock.patch.object(cli, "write_text") as write_text,
            mock.patch.object(cli, "dump_json") as dump_json,
        ):
            rc = cli.main(["gen", "--grammar", "g", "--out", "out"])
        self.assertEqual(rc, 0)
        self.assertEqual(write_text.call_count, 3)
        self.assertEqual(dump_json.call_count, 1)
        written_names = {Path(call.args[1]).name for call in write_text.call_args_list}
        self.assertEqual(
            written_names,
            {"first_follow.txt", "lr0_items.txt", "parse_conflicts.txt"},
        )
        self.assertEqual(Path(dump_json.call_args.args[1]).name, "parse_table.json")

    def test_run_writes_ast_and_dot(self) -> None:
        fake_parser = mock.Mock()
        fake_ast = object()
        fake_parser.parse.return_value = fake_ast
        with (
            mock.patch.object(cli, "read_tokens", return_value=[]),
            mock.patch.object(cli, "build_parser", return_value=fake_parser),
            mock.patch.object(cli, "write_ast") as write_ast,
            mock.patch.object(cli, "write_ast_dot") as write_ast_dot,
        ):
            rc = cli.main(
                ["run", "--grammar", "g", "--tokens", "tokens.json", "--out", "out"]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(write_ast.call_count, 1)
        self.assertEqual(write_ast_dot.call_count, 1)
        self.assertEqual(Path(write_ast.call_args.args[1]).name, "ast.json")
        self.assertEqual(Path(write_ast_dot.call_args.args[1]).name, "ast.dot")

    def test_malformed_json_exits_2(self) -> None:
        with mock.patch.object(cli, "read_tokens", side_effect=ValueError("bad json")):
            rc = cli.main(
                ["run", "--grammar", "g", "--tokens", "tokens.json", "--out", "out"]
            )
        self.assertEqual(rc, 2)

    def test_syntax_error_exits_1(self) -> None:
        fake_parser = mock.Mock()
        fake_parser.parse.side_effect = ParseError("bad", line=1, column=1)
        with (
            mock.patch.object(cli, "read_tokens", return_value=[]),
            mock.patch.object(cli, "build_parser", return_value=fake_parser),
        ):
            rc = cli.main(
                ["run", "--grammar", "g", "--tokens", "tokens.json", "--out", "out"]
            )
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
