# Mini-C Compiler

编译原理课程期末项目：一个 mini-C 语言编译器实现。

项目以词法规则（正规文法）和语法规则（上下文无关文法）为输入，构造词法分析器与语法分析器；源代码依次经过 **词法分析 → 语法分析 → 中间代码生成**，最终输出 Token 流、抽象语法树（AST）和中间代码（IR）。

> **当前进度**　词法分析、语法分析、中间代码生成及一键入口已实现，可按 [v0.3 接口契约](docs/interface_contract.md) 运行与联调。

## 项目目标

- **词法分析器生成器**：读取词法规则，生成词法分析器；输入源代码，输出单词符号的内部表示。涉及的算法包括 Thompson 算法、子集构造法、等价状态法。
- **语法分析器生成器**：读取文法规则，生成语法分析器；输入 Token 流，输出抽象语法树（AST），并对错误源代码给出报错信息。采用 SLR(1) 分析法（LR 门类）。
- **中间代码生成**：遍历 AST，在内存中生成四元式列表，并由入口输出三地址代码（TAC）。
- **可选扩展**：先支持 TAC 解释执行，再考虑简单优化和 LLVM 后端。

## 计划支持的 mini-C 语言特性

- 变量声明与初始化：`int x;`、`int x = expr;`
- 赋值语句：`x = expr;`
- 复合语句（代码块）：`{ ... }`
- 条件分支：`if (expr) stmt` / `if (expr) stmt else stmt`
- 循环语句：`while (expr) stmt`
- 输入输出：`read(x);`、`write(expr);`
- 算术运算：`+ - * /`（乘除优先级高于加减，左结合）
- 关系运算：`< > == != <= >=`（不支持连续比较，如 `a < b < c`）
- 括号表达式；`else` 与最近的未匹配 `if` 配对

当前 Mini-C 文法不支持一元负号和连续比较。源码不支持注释。词法分析会识别逗号，语法分析会拒绝包含逗号的语句。

## 目录结构

```
mini-c-compiler/
├── README.md
├── docs/              # 设计文档与说明
├── rules/
│   ├── lex_rules.txt  # 词法规则（正规文法）
│   └── grammar.txt    # 语法规则（上下文无关文法）
├── src/
│   ├── common/        # 各阶段共用的数据结构与工具
│   ├── lexer/         # 词法分析器（生成器）
│   ├── parser/        # 语法分析器（生成器）
│   └── irgen/         # 中间代码生成器
├── tests/
│   ├── lex_test/      # 词法分析测试用例
│   ├── parse_test/    # 语法分析测试用例
│   ├── contract/      # 各阶段之间的接口/契约测试
│   └── mini_c_demo/   # Mini-C 示例程序
├── output/            # 编译产物（Token、AST、IR 等）
└── run_all.py         # 一键运行入口
```

## 运行与联调

使用 Python 3.10+ 和标准库。可选安装 Graphviz 的 `dot` 渲染 AST 图片。在仓库根目录运行以下命令可检查入口。

```bash
python run_all.py
```

无参数运行会编译 [basic.minic](tests/mini_c_demo/basic.minic)，在 `output/basic/` 生成 `tokens.json`、`ast.json`、`ast.dot` 和 `ir.txt`。`python run_all.py --exec` 会读取 [basic.in](tests/mini_c_demo/basic.in) 中的 5，生成 `run.txt`，其执行结果对应 [basic.out](tests/mini_c_demo/basic.out)。也可以用 `--stage lexer|parser|irgen` 控制执行到哪一阶段，用 `--out DIR` 指定输出目录，用 `--stdin FILE` 覆盖执行输入。

各阶段可先用下面的固定数据联调。请将实际结果写入 `output/`，保留测试目录中的预期文件。

| 阶段 | 输入 | 预期输出 |
| --- | --- | --- |
| 词法 | [source.minic](tests/contract/fixtures/demo/source.minic) | [tokens.json](tests/contract/fixtures/demo/tokens.json) |
| 语法 | [tokens.json](tests/contract/fixtures/demo/tokens.json) | [ast.json](tests/contract/fixtures/demo/ast.json) |
| 中间代码 | [ast.json](tests/contract/fixtures/demo/ast.json) | [ir.txt](tests/contract/fixtures/demo/ir.txt) |
| 解释执行（可选） | 与 `ir.txt` 对应的四元式列表 | [run.txt](tests/contract/fixtures/demo/run.txt) |

## 编译流程

| 阶段 | 目录 | 输入 | 输出 |
| ---- | ---- | ---- | ---- |
| 词法分析 | `src/lexer/` | 源程序、`rules/lex_rules.txt` | Token 流（单词符号内部表示） |
| 语法分析 | `src/parser/` | Token 流、`rules/grammar.txt` | 抽象语法树（AST） |
| 中间代码生成 | `src/irgen/` | 抽象语法树（AST） | 三地址代码（TAC） |

## 规则文件格式

- `rules/lex_rules.txt`：每行格式为 `<Token 类型> <匹配模式> [优先级]`，`#` 开头为注释。
- `rules/grammar.txt`：BNF 形式，支持 `<非终结符> -> <产生式>` 或 `::=`；空产生式写作 `ε`；`#` 开头为注释；可用 `%start` 指定开始符号。

## 文档

- [docs/interface_contract.md](docs/interface_contract.md)：各阶段接口契约（Token / AST / IR 格式、模块 API、错误处理与输出文件约定）。
- [docs/design.md](docs/design.md) 记录规则格式、生成器报告、归约动作、控制流模板及验收用例。
- `编译原理-期末项目(2026).pdf`：课程项目任务书（含 mini-C 词法与语法规则附录）。
