"""词法阶段的异常重新导出。

契约依据：docs/interface_contract.md v0.3 §3.4。
统一异常定义在 :mod:`common.errors`，词法包只需重新导出 ``LexError``。
"""

from __future__ import annotations

from common.errors import LexError

__all__ = ["LexError"]
