"""Mini-C 三地址代码生成器。"""

from common.errors import IRError
from common.instruction import Instruction

from .codegen import IRGenerator, generate

__all__ = ["IRGenerator", "generate", "IRError", "Instruction"]
