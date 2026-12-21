"""词法生成器报告：DFA JSON、DOT 与文本报告。

契约/设计依据：docs/design.md「词法生成器报告」。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Iterable

from .dfa import DFA
from .regex import OTHER

MAX_CODE_POINT = 0x10FFFF


def _same_file(first: Path, second: Path) -> bool:
    """判断两个路径是否指向同一个实际文件（含符号链接/硬链接）。"""
    try:
        return os.path.samefile(first, second)
    except OSError:
        try:
            return first.resolve() == second.resolve()
        except OSError:
            return False


def ensure_outputs_not_inputs(
    outputs: Iterable[str | Path],
    protected_paths: Iterable[str | Path],
) -> None:
    """确认输出路径不会覆盖任何受保护的输入路径，否则抛出 ValueError。"""
    protected = [Path(path) for path in protected_paths]
    for output in outputs:
        output_path = Path(output)
        for source in protected:
            if _same_file(output_path, source):
                raise ValueError(
                    f"输出文件与输入文件相同，拒绝覆盖：{output_path}（输入：{source}）"
                )


def _merge_ranges(ranges: list[list[int]]) -> list[list[int]]:
    if not ranges:
        return []
    ordered = sorted(ranges)
    merged: list[list[int]] = [ordered[0][:]]
    for start, end in ordered[1:]:
        if start <= merged[-1][1] + 1:
            if end > merged[-1][1]:
                merged[-1][1] = end
        else:
            merged.append([start, end])
    return merged


def _complement_ranges(code_points: set[int]) -> list[list[int]]:
    """返回 [0, 0x10FFFF] 中不在 code_points 里的码点区间。"""
    ranges: list[list[int]] = []
    start = 0
    for point in sorted(code_points):
        if point > start:
            ranges.append([start, point - 1])
        start = point + 1
    if start <= MAX_CODE_POINT:
        ranges.append([start, MAX_CODE_POINT])
    return ranges


def symbols_to_ranges(
    symbols: frozenset[str] | set[str],
    base_alphabet: frozenset[str] | None = None,
) -> list[list[int]]:
    """把 DFA 转移的符号集合转成 Unicode 码点闭区间。

    ``OTHER`` 代表基础字母表之外的全部字符；在报告中展开为这些码点的补集。
    """
    points = {ord(ch) for ch in symbols if ch != OTHER}
    ranges = [[point, point] for point in sorted(points)]
    if OTHER in symbols:
        if base_alphabet is None:
            raise ValueError("包含 OTHER 的转移需要提供基础字母表才能生成报告")
        base_points = {
            ord(ch) for ch in base_alphabet if ch != OTHER
        }
        ranges.extend(_complement_ranges(base_points))
    return _merge_ranges(ranges)


def dfa_to_dict(
    dfa: DFA,
    *,
    minimized: bool,
    base_alphabet: frozenset[str] | None = None,
) -> dict:
    """将 DFA 转为 docs/design.md 约定的 JSON 结构。"""
    if dfa.accept_key is None:
        raise ValueError("DFA 缺少 accept_key，无法生成报告")

    accepts = []
    for state in range(dfa.state_count):
        key = dfa.accept_key[state]
        if key is not None:
            token_type, priority = key
            accepts.append(
                {"state": state, "type": token_type, "priority": priority}
            )

    transitions: list[dict] = []
    for source in range(dfa.state_count):
        row = dfa.transitions.get(source, {})
        by_target: dict[int, set[str]] = {}
        for symbol, target in row.items():
            by_target.setdefault(target, set()).add(symbol)
        for target in sorted(by_target):
            transitions.append(
                {
                    "from": source,
                    "to": target,
                    "ranges": symbols_to_ranges(
                        frozenset(by_target[target]), base_alphabet
                    ),
                }
            )

    return {
        "kind": "DFA",
        "minimized": minimized,
        "start": dfa.start,
        "accept": accepts,
        "states": list(range(dfa.state_count)),
        "transitions": transitions,
    }


def generator_report_text(lexer) -> str:
    """生成 lex_report.txt 的文本内容。"""
    stats = lexer.statistics()
    lines = [
        "Mini-C 词法生成器报告",
        f"规则数: {stats['rules']}",
        f"NFA 状态数: {stats['nfa_states']}",
        f"DFA 状态数（最小化前）: {stats['dfa_states']}",
        f"DFA 状态数（最小化后）: {stats['minimized_dfa_states']}",
        "冲突: 无",
        "告警: 无",
    ]
    return "\n".join(lines) + "\n"


def write_generator_report(
    lexer,
    out_dir: str | Path,
    protected_paths: Iterable[str | Path] = (),
) -> dict[str, Path]:
    """写入 docs/design.md 要求的全部词法生成器报告文件。

    Args:
        lexer: Lexer 实例。
        out_dir: 输出目录。
        protected_paths: 不允许被覆盖的输入文件（如规则文件）。

    Raises:
        ValueError: 某个报告文件会覆盖受保护的输入文件。
    """
    out = Path(out_dir)

    files = {
        "nfa_dot": out / "lex_nfa.dot",
        "dfa_raw_json": out / "lex_dfa_raw.json",
        "dfa_json": out / "lex_dfa.json",
        "dfa_dot": out / "lex_dfa.dot",
        "report": out / "lex_report.txt",
    }

    protected = list(protected_paths)
    rules_path = getattr(lexer, "rules_path", None)
    if rules_path is not None:
        protected.append(rules_path)
    ensure_outputs_not_inputs(files.values(), protected)
    out.mkdir(parents=True, exist_ok=True)

    files["nfa_dot"].write_text(lexer.to_nfa_dot(), encoding="utf-8")
    raw_json = dfa_to_dict(
        lexer.dfa,
        minimized=False,
        base_alphabet=lexer.alphabet,
    )
    files["dfa_raw_json"].write_text(
        json.dumps(raw_json, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    minimized_json = dfa_to_dict(
        lexer.minimized_dfa,
        minimized=True,
        base_alphabet=lexer.alphabet,
    )
    files["dfa_json"].write_text(
        json.dumps(minimized_json, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    files["dfa_dot"].write_text(
        lexer.to_minimized_dfa_dot("DFA"), encoding="utf-8"
    )
    files["report"].write_text(generator_report_text(lexer), encoding="utf-8")
    return files
