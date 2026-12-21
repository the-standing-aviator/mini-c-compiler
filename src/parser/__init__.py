"""Mini-C 语法分析阶段（SLR(1) 分析器生成与语法分析）。

对外接口（契约 5 节）::

    from parser import ParseError, Parser, build_parser

    parser = build_parser("rules/grammar.txt")
    ast = parser.parse(tokens)

模块划分：

- :mod:`parser.grammar`       文法文件读取、符号校验与 Token 匹配
- :mod:`parser.first_follow`  nullable / FIRST / FOLLOW
- :mod:`parser.table`         SLR(1) 项目集、ACTION/GOTO 与冲突处理
- :mod:`parser.engine`        LR 移进-归约引擎
- :mod:`parser.actions`       语义动作：归约时构造 AST
- :mod:`parser.parser`        Parser / build_parser 门面接口
- :mod:`parser.errors`        重新导出 common.errors.ParseError
"""

from __future__ import annotations

from .errors import ParseError
from .parser import Parser, build_parser

__all__ = ["ParseError", "Parser", "build_parser"]
