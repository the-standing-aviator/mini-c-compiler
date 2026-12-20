"""Mini-C 三地址代码生成器。"""

from .codegen import IRGenerator, generate
from .model import IRError, Instruction

__all__ = ["IRGenerator", "generate", "IRError", "Instruction"]
