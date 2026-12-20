"""Mini-C 词法分析器（生成器）对外接口。

使用方式::

    from lexer import LexError, Lexer, build_lexer

    lexer = build_lexer("rules/lex_rules.txt")
    tokens = lexer.tokenize(source)

模块划分::

    lexer.errors        LexError（重新导出 common.errors.LexError）
    lexer.regex         正规式解析、字母表与字符集工具
    lexer.rules         规则文件读取与校验
    lexer.nfa           Thompson 构造（正规式 → NFA）
    lexer.dfa           子集构造（NFA → DFA）与 Hopcroft 最小化
    lexer.engine        Lexer / build_lexer，扫描器与位置跟踪
    lexer.report        DFA JSON / 生成器报告
    lexer.visualize     NFA / DFA 的 Graphviz DOT 可视化

契约依据：docs/interface_contract.md v0.3 §3.4、§4。
"""

from __future__ import annotations

from .engine import Lexer, build_lexer
from .errors import LexError
from .report import write_generator_report

__all__ = [
    "LexError",
    "Lexer",
    "build_lexer",
    "write_generator_report",
]
