"""Mini-C 编译器一键运行入口。

按阶段依次运行：词法分析 -> 语法分析 -> 中间代码生成。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
RULES = ROOT / "rules"
OUTPUT = ROOT / "output"


def main() -> int:
    # Windows 控制台默认可能不是 UTF-8，统一切换以免中文乱码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # 将 src 加入模块搜索路径，方便各阶段互相引用
    sys.path.insert(0, str(SRC))

    OUTPUT.mkdir(exist_ok=True)

    print(f"项目根目录: {ROOT}")
    print(f"规则目录:   {RULES}")
    print(f"输出目录:   {OUTPUT}")

    # TODO: 依次调用词法分析、语法分析、IR 生成阶段
    print("尚未实现任何编译阶段。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
