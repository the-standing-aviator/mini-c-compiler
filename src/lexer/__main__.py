"""词法阶段独立入口。

契约/设计依据：docs/interface_contract.md v0.3 §8、docs/design.md「词法生成器报告」。

用法::

    python -m lexer gen --rules rules/lex_rules.txt --out output/_generated
    python -m lexer run --rules rules/lex_rules.txt --source tests/mini_c_demo/basic.minic --out output/basic

``run`` 在输出目录维护隐藏清单 ``.lexer_manifest.json``（记录 tokens.json 的
SHA-256），失败时仅清理清单中仍匹配的旧 Token 产物，不删除用户文件。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Iterable

from .engine import build_lexer
from .errors import LexError
from .report import ensure_outputs_not_inputs, write_generator_report

_PROGRAM_RE = re.compile(r"[^0-9A-Za-z_.-]")
_RESERVED_PROGRAMS = {"", ".", "..", "_generated"}
_MANIFEST_NAME = ".lexer_manifest.json"


def _derive_run_out(source: str) -> Path:
    """按契约 §8 从源文件名推导 output/<program>。"""
    name = Path(source).name
    stem = name.rsplit(".", 1)[0] if "." in name else name
    program = _PROGRAM_RE.sub("_", stem)
    if program in _RESERVED_PROGRAMS:
        raise ValueError("无法从源文件名推导输出目录，请使用 --out 指定")
    return Path("output") / program


def _manifest_path(out_dir: Path) -> Path:
    return out_dir / _MANIFEST_NAME


def _cleanup_managed_tokens(out_dir: Path) -> None:
    """删除本工具上一次成功写入的 tokens.json。

    只有清单中的哈希与当前 tokens.json 一致时才删除；用户自行创建或修改
    过的同名文件保持不动。
    """
    manifest = _manifest_path(out_dir)
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return
    if not isinstance(data, dict) or data.get("tool") != "mini-c-lexer":
        return
    files = data.get("files")
    if not isinstance(files, dict):
        return
    expected = files.get("tokens.json")
    if not isinstance(expected, str):
        return
    tokens_path = out_dir / "tokens.json"
    try:
        actual = hashlib.sha256(tokens_path.read_bytes()).hexdigest()
    except OSError:
        return
    if actual != expected:
        return
    try:
        tokens_path.unlink()
    except OSError:
        return
    try:
        manifest.unlink()
    except OSError:
        pass


def _write_tokens(
    tokens,
    out_dir: Path,
    protected_paths: Iterable[str | Path] = (),
) -> Path:
    path = out_dir / "tokens.json"
    manifest = _manifest_path(out_dir)
    ensure_outputs_not_inputs([path, manifest], protected_paths)
    out_dir.mkdir(parents=True, exist_ok=True)

    payload = [token.to_dict() for token in tokens]
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    manifest.write_text(
        json.dumps(
            {
                "tool": "mini-c-lexer",
                "files": {
                    "tokens.json": hashlib.sha256(path.read_bytes()).hexdigest()
                },
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m lexer")
    subparsers = parser.add_subparsers(dest="command", required=True)

    gen = subparsers.add_parser("gen", help="生成词法生成器报告")
    gen.add_argument("--rules", default="rules/lex_rules.txt", help="词法规则文件")
    gen.add_argument("--out", default="output/_generated", help="输出目录")

    run = subparsers.add_parser("run", help="运行词法分析")
    run.add_argument("--rules", default="rules/lex_rules.txt", help="词法规则文件")
    run.add_argument("--source", required=True, help="Mini-C 源程序")
    run.add_argument("--out", default=None, help="输出目录")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    rules_path = Path(args.rules)

    out_dir: Path | None = None
    source_path: Path | None = None

    if args.command == "run":
        source_path = Path(args.source)
        try:
            out_dir = (
                Path(args.out) if args.out is not None else _derive_run_out(args.source)
            )
        except ValueError as exc:
            print(f"词法错误：{exc}", file=sys.stderr)
            return 2
        # 先检查输出路径，避免后续任何清理动作误删输入文件
        tokens_path = out_dir / "tokens.json"
        try:
            ensure_outputs_not_inputs(
                [tokens_path, _manifest_path(out_dir)],
                [source_path, rules_path],
            )
        except ValueError as exc:
            print(f"词法错误：{exc}", file=sys.stderr)
            return 2

    def fail(message: str, code: int, *, cleanup_run: bool = True) -> int:
        print(message, file=sys.stderr)
        if cleanup_run and args.command == "run" and out_dir is not None:
            _cleanup_managed_tokens(out_dir)
        return code

    # 先区分 I/O/编码错误（退出码 2）与规则内容错误（退出码 1）
    try:
        rules_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return fail(
            f"词法错误：无法读取规则文件 {rules_path}：{exc}", 2
        )

    try:
        lexer = build_lexer(rules_path)
    except LexError as error:
        return fail(error.record.format(), 1)
    except (OSError, UnicodeError) as exc:
        return fail(
            f"词法错误：无法读取规则文件 {rules_path}：{exc}", 2
        )

    if args.command == "gen":
        try:
            write_generator_report(lexer, args.out, protected_paths=[rules_path])
        except ValueError as exc:
            return fail(f"词法错误：{exc}", 2)
        except OSError as exc:
            return fail(
                f"词法错误：无法写入输出目录 {args.out}：{exc}", 2
            )
        return 0

    assert source_path is not None
    try:
        source = source_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return fail(
            f"词法错误：无法读取源文件 {source_path}：{exc}", 2
        )

    try:
        tokens = lexer.tokenize(source, source_name=str(source_path))
    except LexError as error:
        return fail(error.record.format(), 1)

    assert out_dir is not None
    try:
        _write_tokens(
            tokens,
            out_dir,
            protected_paths=[source_path, rules_path],
        )
    except ValueError as exc:
        # 输出路径与输入文件冲突：不清理，避免误删输入
        return fail(f"词法错误：{exc}", 2, cleanup_run=False)
    except OSError as exc:
        return fail(
            f"词法错误：无法写入输出目录 {out_dir}：{exc}", 2
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
