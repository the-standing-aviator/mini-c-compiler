"""保留 IRGen 的导入路径，指令和诊断类型统一由 common 定义。"""

from common.errors import ErrorRecord, IRError, RuntimeIRError
from common.instruction import BINARY_OPS, Instruction

__all__ = ["BINARY_OPS", "Instruction", "ErrorRecord", "IRError", "RuntimeIRError"]
