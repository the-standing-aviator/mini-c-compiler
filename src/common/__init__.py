"""Mini-C 编译器各阶段共用的数据结构与工具。

本包放置跨阶段复用的类型定义，目前包含：

- :mod:`common.token` —— 词法分析阶段输出的 Token 数据结构
- :mod:`common.ast`   —— 语法分析阶段产出的 AST 节点定义

契约依据：docs/interface_contract.md 第 2 节「共享代码」。
"""

from __future__ import annotations

from common.ast import (
    AST_NODE_KINDS,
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

__all__ = [
    "Token",
    "ASTNode",
    "AST_NODE_KINDS",
    "Program",
    "Block",
    "VarDecl",
    "Assign",
    "If",
    "While",
    "Read",
    "Write",
    "BinaryOp",
    "Identifier",
    "Number",
]
