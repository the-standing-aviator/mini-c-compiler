"""
文件名：action.py
功能：把语法树片段拼成AST。

设计要点：
1. 语义动作按 (左部, 右部) 精确匹配文法文件，构造与文法写法对应，
2. 表达式用右递归 + 折叠处理左结合
3. 节点位置取该语法成分的首个Token，故二元运算节点的位置就是左操作数的位置，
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
from parser.engine import Action, ActionContext, ParseNode
from parser.errors import ParseError, ParserConfigError
from parser.grammar import Production, parse_alternative

__all__ = [
    "action",
    "default_action",
    "resolve_action",
    "registered_productions",
]

_REGISTRY: dict[tuple[str, tuple[str, ...]], Action] = {}


def action(spec: str) -> Callable[[Action], Action]:

    lhs, separator, rhs_text = spec.partition("->")
    if not separator:
        raise ParserConfigError(f"语义动作描述缺少 '->'：{spec!r}")
    key = (lhs.strip(), parse_alternative(rhs_text))

    def decorator(function: Action) -> Action:
        if key in _REGISTRY:
            raise ParserConfigError(f"重复注册语义动作：{lhs.strip()} -> {key[1]}")
        _REGISTRY[key] = function
        return function

    return decorator


def registered_productions() -> list[str]:
    return [f"{lhs} -> {' '.join(rhs) or 'eps'}" for lhs, rhs in _REGISTRY]


# ---------------------------------------------------------------------------
# 程序与语句
# ---------------------------------------------------------------------------


@action("program -> stmt_list")
def _program(node: ParseNode, children: list[Any], ctx: ActionContext) -> Program:
    line, column = ctx.position(node)
    return Program(statements=list(children[0]), line=line, column=column)


@action("stmt_list -> stmt stmt_list")
def _stmt_list_step(node: ParseNode, children: list[Any], ctx: ActionContext) -> list:
    return [children[0], *children[1]]


@action("stmt_list -> eps")
def _stmt_list_empty(node: ParseNode, children: list[Any], ctx: ActionContext) -> list:
    return []


@action('block -> "{" stmt_list "}"')
def _block(node: ParseNode, children: list[Any], ctx: ActionContext) -> Block:
    line, column = ctx.position(node)
    return Block(statements=list(children[1]), line=line, column=column)


@action('var_decl -> "int" IDENT var_decl_tail')
def _var_decl(node: ParseNode, children: list[Any], ctx: ActionContext) -> VarDecl:
    line, column = ctx.position(node)
    name_token: Token = children[1]
    return VarDecl(
        name=name_token.value or "",
        init=children[2],
        line=line,
        column=column,
    )


@action('var_decl_tail -> "=" expr ";"')
def _var_decl_init(node: ParseNode, children: list[Any], ctx: ActionContext) -> ASTNode:
    return children[1]


@action('var_decl_tail -> ";"')
def _var_decl_plain(node: ParseNode, children: list[Any], ctx: ActionContext) -> None:
    return None


@action('assign -> IDENT "=" expr ";"')
def _assign(node: ParseNode, children: list[Any], ctx: ActionContext) -> Assign:
    line, column = ctx.position(node)
    name_token: Token = children[0]
    return Assign(
        name=name_token.value or "",
        value=children[2],
        line=line,
        column=column,
    )


@action('if_stmt -> "if" "(" cond ")" stmt if_tail')
def _if(node: ParseNode, children: list[Any], ctx: ActionContext) -> If:
    line, column = ctx.position(node)
    return If(
        condition=children[2],
        then_branch=children[4],
        else_branch=children[5],
        line=line,
        column=column,
    )


@action('if_tail -> "else" stmt')
def _if_else(node: ParseNode, children: list[Any], ctx: ActionContext) -> ASTNode:
    return children[1]


@action("if_tail -> eps")
def _if_no_else(node: ParseNode, children: list[Any], ctx: ActionContext) -> None:
    return None


@action('while_stmt -> "while" "(" cond ")" stmt')
def _while(node: ParseNode, children: list[Any], ctx: ActionContext) -> While:
    line, column = ctx.position(node)
    return While(
        condition=children[2],
        body=children[4],
        line=line,
        column=column,
    )


@action('read_stmt -> "read" "(" IDENT ")" ";"')
def _read(node: ParseNode, children: list[Any], ctx: ActionContext) -> Read:
    line, column = ctx.position(node)
    name_token: Token = children[2]
    return Read(name=name_token.value or "", line=line, column=column)


@action('write_stmt -> "write" "(" expr ")" ";"')
def _write(node: ParseNode, children: list[Any], ctx: ActionContext) -> Write:
    line, column = ctx.position(node)
    return Write(value=children[2], line=line, column=column)

#条件表达式
@action("cond -> expr cond_tail")
def _cond(node: ParseNode, children: list[Any], ctx: ActionContext) -> ASTNode:
    left, tail = children
    if tail is None:
        return left
    op_token, right = tail
    return BinaryOp(
        op=op_token.value or "",
        left=left,
        right=right,
        line=left.line,
        column=left.column,
    )


@action("cond_tail -> rel_op expr")
def _cond_tail(node: ParseNode, children: list[Any], ctx: ActionContext) -> tuple:
    return (children[0], children[1])


@action("cond_tail -> eps")
def _cond_tail_empty(node: ParseNode, children: list[Any], ctx: ActionContext) -> None:
    return None


@action("expr -> term expr_tail")
def _expr(node: ParseNode, children: list[Any], ctx: ActionContext) -> ASTNode:
    return _fold(children[0], children[1])


@action("expr_tail -> add_op term expr_tail")
def _expr_tail(node: ParseNode, children: list[Any], ctx: ActionContext) -> list:
    return [(children[0], children[1]), *children[2]]


@action("expr_tail -> eps")
def _expr_tail_empty(node: ParseNode, children: list[Any], ctx: ActionContext) -> list:
    return []


@action("term -> factor term_tail")
def _term(node: ParseNode, children: list[Any], ctx: ActionContext) -> ASTNode:
    return _fold(children[0], children[1])


@action("term_tail -> mul_op factor term_tail")
def _term_tail(node: ParseNode, children: list[Any], ctx: ActionContext) -> list:
    return [(children[0], children[1]), *children[2]]


@action("term_tail -> eps")
def _term_tail_empty(node: ParseNode, children: list[Any], ctx: ActionContext) -> list:
    return []


@action("factor -> NUMBER")
def _factor_number(node: ParseNode, children: list[Any], ctx: ActionContext) -> Number:
    token: Token = children[0]
    try:
        value = int(token.value or "")
    except ValueError as exc:
        raise ParseError(
            f"整数字面量 {token.value!r} 无法转换为十进制整数",
            token.line,
            token.column,
            token.type,
            token.value,
        ) from exc
    return Number(value=value, line=token.line, column=token.column)


@action("factor -> IDENT")
def _factor_ident(
    node: ParseNode, children: list[Any], ctx: ActionContext
) -> Identifier:
    token: Token = children[0]
    return Identifier(
        name=token.value or "",
        line=token.line,
        column=token.column,
    )


@action('factor -> "(" expr ")"')
def _factor_paren(node: ParseNode, children: list[Any], ctx: ActionContext) -> ASTNode:
    # 括号不建节点，优先级由 AST 结构体现
    return children[1]

# 把 [(op, operand), ...] 从左向右折叠成左结合二叉树。
def _fold(left: ASTNode, rest: list[tuple[Token, ASTNode]]) -> ASTNode:

    result = left
    for op_token, operand in rest:
        result = BinaryOp(
            op=op_token.value or "",
            left=result,
            right=operand,
            line=result.line,
            column=result.column,
        )
    return result





def default_action(
    node: ParseNode, children: list[Any], ctx: ActionContext
) -> Any:
    if not children:
        return None
    if len(children) == 1:
        return children[0]
    raise ParserConfigError(
        f"产生式 {node.production} 缺少语义动作，请在 src/parser/actions.py "
        "用 @action(...) 注册；若刚改过 rules/grammar.txt，请同步更新动作表"
    )

# 按产生式查语义动作，查不到时退回func:default_action。
def resolve_action(production: Production) -> Action:

    return _REGISTRY.get((production.lhs, production.rhs), default_action)
