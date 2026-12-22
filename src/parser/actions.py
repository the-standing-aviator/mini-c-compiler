"""Mini-C 的语义动作：归约时把产生式右部的语义值合成 AST 节点。

动作按任务书产生式编号（1..37，见 docs/design.md「归约动作」）注册。
"""

from __future__ import annotations

from typing import Any, Callable

from common.ast import (
    ASTNode,
    Assign,
    BinaryOp,
    Block,
    Identifier,
    If,
    Number,
    Program,
    Read,
    VarDecl,
    While,
    Write,
)
from common.token import Token

from .engine import Action, ActionContext
from .errors import ParseError
from .grammar import Grammar, Production

__all__ = ["resolve_action", "registered_productions", "validate_grammar"]


EXPECTED_PRODUCTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("S", ("Program",)),
    ("Program", ("StatementList",)),
    ("StatementList", ("Statement", "StatementList")),
    ("StatementList", ()),
    ("Statement", ("VarDecl",)),
    ("Statement", ("AssignStmt",)),
    ("Statement", ("IfStmt",)),
    ("Statement", ("WhileStmt",)),
    ("Statement", ("ReadStmt",)),
    ("Statement", ("WriteStmt",)),
    ("Statement", ("CompoundStmt",)),
    ("VarDecl", ("int", "IDENT", ";")),
    ("VarDecl", ("int", "IDENT", "=", "Expr", ";")),
    ("AssignStmt", ("IDENT", "=", "Expr", ";")),
    ("CompoundStmt", ("{", "StatementList", "}")),
    ("IfStmt", ("if", "(", "Expr", ")", "Statement")),
    ("IfStmt", ("if", "(", "Expr", ")", "Statement", "else", "Statement")),
    ("WhileStmt", ("while", "(", "Expr", ")", "Statement")),
    ("ReadStmt", ("read", "(", "IDENT", ")", ";")),
    ("WriteStmt", ("write", "(", "Expr", ")", ";")),
    ("Expr", ("RelExpr",)),
    ("RelExpr", ("AddExpr", "<", "AddExpr")),
    ("RelExpr", ("AddExpr", ">", "AddExpr")),
    ("RelExpr", ("AddExpr", "==", "AddExpr")),
    ("RelExpr", ("AddExpr", "!=", "AddExpr")),
    ("RelExpr", ("AddExpr", "<=", "AddExpr")),
    ("RelExpr", ("AddExpr", ">=", "AddExpr")),
    ("RelExpr", ("AddExpr",)),
    ("AddExpr", ("AddExpr", "+", "Term")),
    ("AddExpr", ("AddExpr", "-", "Term")),
    ("AddExpr", ("Term",)),
    ("Term", ("Term", "*", "Factor")),
    ("Term", ("Term", "/", "Factor")),
    ("Term", ("Factor",)),
    ("Factor", ("IDENT",)),
    ("Factor", ("NUMBER",)),
    ("Factor", ("(", "Expr", ")")),
)


_ACTIONS: dict[int, Action] = {}


def action(production_id: int) -> Callable[[Action], Action]:
    def decorator(function: Action) -> Action:
        _ACTIONS[production_id] = function
        return function

    return decorator


def registered_productions() -> list[int]:
    return sorted(_ACTIONS)


def _passthrough(children: list[Any], ctx: ActionContext) -> Any:
    return children[0]


def _token_position(token: Token) -> tuple[int, int]:
    return token.line, token.column


def _binary_op(children: list[Any], ctx: ActionContext) -> BinaryOp:
    left: ASTNode = children[0]
    operator: Token = children[1]
    right: ASTNode = children[2]
    return BinaryOp(
        line=left.line,
        column=left.column,
        op=operator.value or "",
        left=left,
        right=right,
    )


# ---------------------------------------------------------------------------
# S、Program、StatementList
# ---------------------------------------------------------------------------


@action(1)
def _start(children: list[Any], ctx: ActionContext) -> Any:
    return _passthrough(children, ctx)


@action(2)
def _program(children: list[Any], ctx: ActionContext) -> Program:
    statements: list[ASTNode] = list(children[0])
    if statements:
        line, column = statements[0].line, statements[0].column
    else:
        line, column = _token_position(ctx.eof_token)
    return Program(line=line, column=column, statements=statements)


@action(3)
def _statement_list_step(children: list[Any], ctx: ActionContext) -> list[ASTNode]:
    return [children[0], *children[1]]


@action(4)
def _statement_list_empty(children: list[Any], ctx: ActionContext) -> list[ASTNode]:
    return []


# ---------------------------------------------------------------------------
# Statement 及其子类
# ---------------------------------------------------------------------------


@action(12)
def _var_decl_plain(children: list[Any], ctx: ActionContext) -> VarDecl:
    int_token: Token = children[0]
    name_token: Token = children[1]
    line, column = _token_position(int_token)
    return VarDecl(
        line=line,
        column=column,
        name=name_token.value or "",
        init=None,
    )


@action(13)
def _var_decl_init(children: list[Any], ctx: ActionContext) -> VarDecl:
    int_token: Token = children[0]
    name_token: Token = children[1]
    line, column = _token_position(int_token)
    return VarDecl(
        line=line,
        column=column,
        name=name_token.value or "",
        init=children[3],
    )


@action(14)
def _assign(children: list[Any], ctx: ActionContext) -> Assign:
    name_token: Token = children[0]
    line, column = _token_position(name_token)
    return Assign(
        line=line,
        column=column,
        name=name_token.value or "",
        value=children[2],
    )


@action(15)
def _compound(children: list[Any], ctx: ActionContext) -> Block:
    brace_token: Token = children[0]
    line, column = _token_position(brace_token)
    return Block(line=line, column=column, statements=list(children[1]))


@action(16)
def _if_without_else(children: list[Any], ctx: ActionContext) -> If:
    keyword_token: Token = children[0]
    line, column = _token_position(keyword_token)
    return If(
        line=line,
        column=column,
        condition=children[2],
        then_branch=children[4],
        else_branch=None,
    )


@action(17)
def _if_with_else(children: list[Any], ctx: ActionContext) -> If:
    keyword_token: Token = children[0]
    line, column = _token_position(keyword_token)
    return If(
        line=line,
        column=column,
        condition=children[2],
        then_branch=children[4],
        else_branch=children[6],
    )


@action(18)
def _while(children: list[Any], ctx: ActionContext) -> While:
    keyword_token: Token = children[0]
    line, column = _token_position(keyword_token)
    return While(
        line=line,
        column=column,
        condition=children[2],
        body=children[4],
    )


@action(19)
def _read(children: list[Any], ctx: ActionContext) -> Read:
    keyword_token: Token = children[0]
    name_token: Token = children[2]
    line, column = _token_position(keyword_token)
    return Read(
        line=line,
        column=column,
        name=name_token.value or "",
    )


@action(20)
def _write(children: list[Any], ctx: ActionContext) -> Write:
    keyword_token: Token = children[0]
    line, column = _token_position(keyword_token)
    return Write(
        line=line,
        column=column,
        value=children[2],
    )


# ---------------------------------------------------------------------------
# 表达式
# ---------------------------------------------------------------------------


@action(22)
@action(23)
@action(24)
@action(25)
@action(26)
@action(27)
@action(29)
@action(30)
@action(32)
@action(33)
def _binary(children: list[Any], ctx: ActionContext) -> BinaryOp:
    return _binary_op(children, ctx)


@action(35)
def _identifier(children: list[Any], ctx: ActionContext) -> Identifier:
    token: Token = children[0]
    line, column = _token_position(token)
    return Identifier(line=line, column=column, name=token.value or "")


@action(36)
def _number(children: list[Any], ctx: ActionContext) -> Number:
    token: Token = children[0]
    literal = token.value or ""
    try:
        value = int(literal, 10)
    except (TypeError, ValueError) as exc:
        if isinstance(literal, str) and literal.isascii() and literal.isdecimal():
            message = f"整数字面量过长（{len(literal)} 位），无法转换为十进制整数"
        else:
            message = f"整数字面量 {token.value!r} 无法转换为十进制整数"
        raise ParseError(
            message,
            line=token.line,
            column=token.column,
            lexeme=token.value,
            token_type=token.type,
        ) from exc
    line, column = _token_position(token)
    return Number(line=line, column=column, value=value)


@action(37)
def _parenthesized(children: list[Any], ctx: ActionContext) -> ASTNode:
    return children[1]


# ---------------------------------------------------------------------------
# 折叠类产生式（1、5-11、21、28、31、34）
# ---------------------------------------------------------------------------


def _register_fold(production_id: int, function: Action) -> None:
    _ACTIONS[production_id] = function


for _fold_id in (1, 5, 6, 7, 8, 9, 10, 11, 21, 28, 31, 34):
    _register_fold(_fold_id, _passthrough)


def resolve_action(production: Production) -> Action:
    try:
        return _ACTIONS[production.index]
    except KeyError as exc:
        raise ParseError(
            f"产生式 {production.index} 缺少语义动作：{production}"
        ) from exc


def validate_grammar(grammar: Grammar) -> None:
    """检查文法与按编号注册的 Mini-C 语义动作是否一致。

    生成器本身可以处理任意文法，但本模块的语义动作固定对应任务书的 37 条
    产生式。若产生式顺序或内容发生变化，应在构造阶段明确拒绝，不能静默
    套用错误动作生成 AST。
    """
    if grammar.start != "S":
        raise ParseError(f"Mini-C 语义动作要求开始符号为 S，实际为 {grammar.start}")
    actual = [(production.lhs, production.rhs) for production in grammar.productions]
    if len(actual) != len(EXPECTED_PRODUCTIONS):
        raise ParseError(
            "文法与 Mini-C 语义动作不兼容："
            f"期望 {len(EXPECTED_PRODUCTIONS)} 条产生式，实际 {len(actual)} 条"
        )
    for index, (expected_lhs, expected_rhs) in enumerate(
        EXPECTED_PRODUCTIONS, start=1
    ):
        production = grammar.productions[index - 1]
        if (production.lhs, production.rhs) != (expected_lhs, expected_rhs):
            expected = Production(index=index, lhs=expected_lhs, rhs=expected_rhs)
            raise ParseError(
                "文法与 Mini-C 语义动作不兼容："
                f"第 {index} 条产生式应为 {expected}，实际为 {production}。"
                "请保持任务书规定的产生式顺序与内容。"
            )
    missing_actions = [
        index
        for index in range(1, len(EXPECTED_PRODUCTIONS) + 1)
        if index not in _ACTIONS
    ]
    if missing_actions:
        raise ParseError(
            "语义动作注册不完整，缺少产生式编号："
            + ", ".join(map(str, missing_actions))
        )
