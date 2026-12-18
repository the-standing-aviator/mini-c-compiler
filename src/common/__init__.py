"""Mini-C 编译器各阶段共用的数据结构与工具。

本包放置跨阶段复用的类型定义，目前包含：

- :mod:`common.token` —— 词法分析阶段输出的 Token 数据结构

契约依据：docs/interface_contract.md 第 2 节「共享代码」。
"""

from __future__ import annotations

from common.token import Token

__all__ = ["Token"]
