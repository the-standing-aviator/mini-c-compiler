# Mini-C Compiler

编译原理课程期末项目：一个 mini-C 语言编译器实现。

项目以词法规则（正规文法）和语法规则（上下文无关文法）为输入，构造词法分析器与语法分析器；源代码依次经过 **词法分析 → 语法分析 → 中间代码生成**，最终输出 Token 流、抽象语法树（AST）和中间代码（IR）。

## 项目目标

- **词法分析器生成器**：读取词法规则，生成词法分析器；输入源代码，输出单词符号的内部表示。涉及的算法包括 Thompson 算法、子集构造法、等价状态法。
- **语法分析器生成器**：读取文法规则，生成语法分析器；输入 Token 流，输出抽象语法树（AST），并对错误源代码给出报错信息。采用 LL 分析法或 LR 分析法。
- **中间代码生成**：输入 AST，输出中间代码，可选路线为三地址代码或 LLVM IR。
- **优化与机器码生成（可选）**：若选择 LLVM IR，可借助 LLVM 完成优化和机器码生成。

## 支持的 mini-C 语言特性

- 变量声明与初始化：`int x;`、`int x = expr;`
- 赋值语句：`x = expr;`
- 复合语句（代码块）：`{ ... }`
- 条件分支：`if (expr) stmt` / `if (expr) stmt else stmt`
- 循环语句：`while (expr) stmt`
- 输入输出：`read(x);`、`write(expr);`
- 算术运算：`+ - * /`（乘除优先级高于加减，左结合）
- 关系运算：`< > == != <= >=`（不支持连续比较，如 `a < b < c`）
- 括号表达式；`else` 与最近的未匹配 `if` 配对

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

## 快速开始

无需额外依赖，直接运行：

```bash
python run_all.py
```

`run_all.py` 会依次调用词法分析、语法分析和中间代码生成阶段，并将结果输出到 `output/` 目录。

> 当前仓库为项目骨架，各阶段尚未实现，运行时会提示“尚未实现任何编译阶段”。

## 编译流程

| 阶段 | 目录 | 输入 | 输出 |
| ---- | ---- | ---- | ---- |
| 词法分析 | `src/lexer/` | 源程序、`rules/lex_rules.txt` | Token 流（单词符号内部表示） |
| 语法分析 | `src/parser/` | Token 流、`rules/grammar.txt` | 抽象语法树（AST） |
| 中间代码生成 | `src/irgen/` | 抽象语法树（AST） | 中间代码（三地址代码或 LLVM IR） |

## 规则文件格式

- `rules/lex_rules.txt`：每行格式为 `<Token 类型> <匹配模式> [优先级]`，`#` 开头为注释。
- `rules/grammar.txt`：BNF 形式，每行格式为 `<非终结符> ::= <产生式>`，`#` 开头为注释。

## 文档

- [docs/interface_contract.md](docs/interface_contract.md)：各阶段接口契约（Token / AST / IR 格式、模块 API、错误处理与输出文件约定）。
- `docs/`：项目设计文档与相关说明。
- `编译原理-期末项目(2026).pdf`：课程项目任务书（含 mini-C 词法与语法规则附录）。
