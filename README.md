# Mini-C Compiler

## 项目简介

Mini-C Compiler 是一个用 Python 编写的编译原理课程项目。编译器根据[词法规则](rules/lex_rules.txt)和[文法规则](rules/grammar.txt)构造词法分析器和 SLR(1) 语法分析器，将 Mini-C 源程序逐步转换为 Token 流、抽象语法树（AST）和三地址代码（TAC）。内置解释器可以直接执行生成的三地址代码。

Mini-C 支持整数变量声明与赋值、四则运算、关系比较、`if` / `else` 条件分支、`while` 循环以及 `read` 和 `write` 输入输出语句。

## 项目目录

```text
mini-c-compiler/
├── docs/                # 设计说明与接口契约
├── rules/               # 词法规则与语法规则
├── src/
│   ├── common/          # 公共数据结构、错误处理与文件读写
│   ├── lexer/           # 词法分析器生成与词法分析
│   ├── parser/          # SLR(1) 分析表构造与语法分析
│   └── irgen/           # 三地址代码生成与解释执行
├── tests/
│   ├── lex_test/        # 词法分析测试
│   ├── parse_test/      # 语法分析测试
│   ├── ir_test/         # 中间代码生成与解释执行测试
│   ├── contract/        # 模块接口测试与预期结果
│   └── mini_c_demo/     # Mini-C 示例程序
├── output/              # 编译产物与执行报告
└── run_all.py           # 编译、解释执行与生成器报告的统一入口
```

## 运行指南

使用 **Python 3.10 或更高版本**，无需安装第三方库或设置 `PYTHONPATH`。在项目根目录运行以下命令即可编译并执行 [basic.minic](tests/mini_c_demo/basic.minic)。

```powershell
python run_all.py --exec
```

示例从 [basic.in](tests/mini_c_demo/basic.in) 读取 `5`，终端输出 **14**。在 `output/basic/` 中可以查看 Token 流、语法树、三地址代码 `ir.txt` 和执行报告 `run.txt`。

| 其他用法 | 命令 |
| --- | --- |
| 只编译到三地址代码 | `python run_all.py` |
| 只做词法分析 | `python run_all.py --stage lexer` |
| 编译到语法树 | `python run_all.py --stage parser` |
| 生成自动机或语法分析表报告 | `python run_all.py --gen lexer` 或 `python run_all.py --gen parser` |
| 编译并执行指定程序 | `python run_all.py tests/mini_c_demo/nested.minic --exec` |

指定源码后，含 `read` 的程序需用 `--stdin 文件路径` 提供输入，每行一个整数。可用 `--out 目录` 更改输出位置。

同一目录重跑时，编译器会清理本阶段及下游未被修改的旧产物。若提示同名文件冲突，可用 `python run_all.py --exec --out output/demo-new` 改到新目录，保留原文件。
