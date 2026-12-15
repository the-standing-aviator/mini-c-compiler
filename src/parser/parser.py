"""
文件名：parser.py
功能：语法分析器的主对外接口，用于文法规则构建+跟据构建的文法进行语法分析

用法:
    from parser import build_parser
    parser = build_parser("rules/grammar.txt")    # 构造文法、算 FIRST/FOLLOW、建预测表
    ast = parser.parse(tokens)                    # 读入token流，进行语法分析

	parse()返回:
	    正常：class:common.ast.Program；
	    语法错误: class:ParseError
	    文法/配置问题: class:`ParserConfigError`。
"""

from __future__ import annotations

from pathlib import Path

from common.ast import ASTNode
from parser.actions import resolve_action
from parser.ast_dot import to_dot, write_dot
from parser.engine import ParseEngine, ParseNode
from parser.errors import ParseError, ParserConfigError
from parser.first_follow import (
    first_sets,
    follow_sets,
    format_first_follow,
    nullable_set,
)
from parser.grammar import Grammar, parse_grammar_file
from parser.table import Conflict, build_table, format_table
from parser.transform import transform


__all__ = ["Parser", "build_parser", "DEFAULT_GRAMMAR", "PROJECT_ROOT"]

#: 仓库内 ``mini-c-compiler/`` 目录
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GRAMMAR = PROJECT_ROOT / "rules" / "grammar.txt"
DEFAULT_LEX_RULES = PROJECT_ROOT / "rules" / "lex_rules.txt"

# LL(1) 表驱动语法分析器（从文法文件生成）
class Parser:
    

    def __init__(
        self,
        grammar_path: str | Path,
        *,
        lex_rules_path: str | Path | None = None,
    ) -> None:
        self.grammar_path = Path(grammar_path)
        base = parse_grammar_file(self.grammar_path)

        result = transform(base)
        self.grammar: Grammar = result.grammar
        self.transform_steps: list[str] = result.steps

        self.nullable = nullable_set(self.grammar)
        self.first = first_sets(self.grammar, self.nullable)
        self.follow = follow_sets(self.grammar, self.first, self.nullable)
        self.table, self.conflicts = build_table(
            self.grammar, self.first, self.nullable, self.follow
        )

        self._engine = ParseEngine(
            self.grammar, self.table, self.first, self.nullable, self.follow
        )
        self.lex_rules_path = (
            Path(lex_rules_path)
            if lex_rules_path is not None
            else self.grammar_path.parent / "lex_rules.txt"
        )

    # 语法分析主流程
    def parse(self, tokens: list) -> ASTNode:
        # Token 流 → AST，返回值为语法树根节点
        root = self._engine.parse(tokens, resolve_action)
        value = root.value
        if not isinstance(value, ASTNode):
            raise ParserConfigError(
                "语法分析没有产出 AST 节点；请检查 src/parser/actions.py 的语义动作"
                f"（当前根节点 {root.symbol} 的值类型为 {type(value).__name__}）"
            )
        return value

    def analyze(self, tokens: list) -> ParseNode:
        # 返回语法树
        return self._engine.parse(tokens)

    def parse_file(self, source: str, source_name: str = "<input>") -> ASTNode:
        try:
            from lexer import build_lexer  # 延迟导入，避免上游未实现时无法 import parser
        except ImportError as exc:
            raise ParserConfigError(
                "词法分析器（src/lexer）尚不可用，无法从源码文本直接解析；"
                "联调前请先用 tests/parse_test 手工构造的 Token 流自测"
            ) from exc

        lexer = build_lexer(self.lex_rules_path)
        tokens = lexer.tokenize(source, source_name)
        return self.parse(tokens)

    # 诊断与展示
    
    # FIRST/FOLLOW/nullable 文本渲染
    def first_follow_text(self) -> str:
        return format_first_follow(
            self.grammar, self.first, self.follow, self.nullable
        )
    # LL(1) 预测分析表文本
    def prediction_table_text(self) -> str:
        return format_table(self.grammar, self.table)
    # 分析表的冲突日志
    def conflicts_text(self) -> str:
        return "\n".join(str(conflict) for conflict in self.conflicts)
    # AST → Graphviz DOT 文本
    def to_dot(self, ast: ASTNode, *, graph_name: str = "ast") -> str:
        return to_dot(ast, graph_name=graph_name)
    # AST → ast.dot。
    def write_dot(self, ast: ASTNode, path: str | Path) -> Path:
        return write_dot(ast, path)

# 读取 rules/grammar.txt 构造语法分析器
def build_parser(grammar_path: str | Path) -> Parser:
    return Parser(grammar_path)
