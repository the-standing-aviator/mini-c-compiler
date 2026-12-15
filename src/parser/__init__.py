"""
文件名：__init__.py
功能：语法分析器/生成器对外接口
使用方式：

    from parser import ParseError, Parser, build_parser
    parser = build_parser("rules/grammar.txt")
    ast = parser.parse(tokens)

模块划分：

============================  ==========================================
parser.errors                 异常处理：ParseError / ParserConfigError
parser.grammar                文法构建：BNF文法读取、终结符与Token的对接
parser.transform              消除左递归、提取左公因子
parser.first_follow           nullable / FIRST / FOLLOW集合构建
parser.table                  LL(1) 预测分析表与FIRST-FOLLOW/FIRST-FIRST冲突处理
parser.engine                 语法分析器，产出语法树
parser.actions                语义动作：语法树 → AST
parser.ast_dot                AST → Graphviz DOT
parser.parser                 Parser / build_parser 接口
============================  ==========================================

"""

from __future__ import annotations

from parser.errors import ParseError, ParserConfigError
from parser.parser import DEFAULT_GRAMMAR, PROJECT_ROOT, Parser, build_parser

__all__ = [
    "ParseError",
    "ParserConfigError",
    "Parser",
    "build_parser",
    "DEFAULT_GRAMMAR",
    "PROJECT_ROOT",
]
