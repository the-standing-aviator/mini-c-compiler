# Mini-C 编译器阶段接口契约

> 版本：v0.2（2026-12-09）
> 状态：草案，实现前由全组确认
> 适用范围：`src/lexer/`、`src/parser/`、`src/irgen/` 之间的数据与 API 约定

本文件定义 Mini-C 编译器各阶段之间的接口。任何阶段对外暴露的数据结构、函数签名和输出文件格式，均以本契约为准；修改契约需全组确认并更新版本号。

## 1. 总体流程

```
源程序 (.minic)
   │
   ▼  src/lexer      （输入：词法规则 + 源代码）
Token 流 (list[Token])
   │
   ▼  src/parser     （输入：文法规则 + Token 流）
抽象语法树 AST (Program)
   │
   ▼  src/irgen      （输入：AST）
中间代码 IR (list[Instruction])
   │
   ▼  output/        （序列化产物）
```

各阶段只依赖上一阶段的输出，不直接读取源代码；规则文件仅在“生成器”构造阶段读取一次。

## 2. 通用约定

| 项目 | 约定 |
| ---- | ---- |
| 语言 / 版本 | Python 3.10+，仅使用标准库 |
| 文本编码 | 源文件、规则文件、输出文件统一 UTF-8 |
| 位置信息 | 行号、列号均从 **1** 开始；列按字符计 |
| 错误信息 | 中文提示 + 原始词素/位置，参见第 6 节 |
| JSON 输出 | UTF-8 编码，`ensure_ascii=False`，缩进 2 空格 |
| 共享代码 | 跨阶段复用的类型与工具放在 `src/common/` |
| 模块导入 | `run_all.py` 已将 `src/` 加入 `sys.path`，阶段间使用 `lexer`、`parser`、`irgen`、`common` 顶层包名导入，例如 `from common.token import Token` |

## 3. 词法分析阶段（`src/lexer/`）

### 3.1 模块 API

```python
# src/lexer/__init__.py
class LexError(Exception):
    def __init__(self, message: str, line: int, column: int, lexeme: str = "") -> None: ...

class Lexer:
    def __init__(self, rules_path: str | Path) -> None: ...
    def tokenize(self, source: str, source_name: str = "<input>") -> list[Token]: ...

def build_lexer(rules_path: str | Path) -> Lexer:
    """读取 rules/lex_rules.txt，构造词法分析器（生成器入口）。"""
```

约束：

- `tokenize()` 返回的 Token 列表按源代码顺序排列，且**最后一个元素必须是 `EOF`**。
- 空输入返回仅含 `EOF` 的列表。
- 遇到无法识别的字符时抛出 `LexError`，不得静默跳过。

### 3.2 Token 数据结构

```python
# src/common/token.py
@dataclass(frozen=True)
class Token:
    type: str          # Token 类型，见 3.3 节
    value: str | None  # 原始词素；EOF 为 None
    line: int          # 起始行号，从 1 开始
    column: int        # 起始列号，从 1 开始

    def to_dict(self) -> dict: ...
```

`src/common/token.py` 同时导出契约 3.3 节全部 Token 类型的字符串常量
（`KW_INT`、`IDENT`、`OP_PLUS`……）以及集合 `TOKEN_TYPES`，供各阶段与契约测试引用。

序列化示例：

```json
[
  {"type": "KW_INT",  "value": "int", "line": 1, "column": 1},
  {"type": "IDENT",   "value": "x",   "line": 1, "column": 5},
  {"type": "SEMI",    "value": ";",   "line": 1, "column": 6},
  {"type": "EOF",     "value": null,  "line": 1, "column": 7}
]
```

### 3.3 Token 类型表

| 类别 | `type` | 对应词素 |
| ---- | ------ | -------- |
| 关键字 | `KW_INT` / `KW_IF` / `KW_ELSE` / `KW_WHILE` / `KW_READ` / `KW_WRITE` | `int` `if` `else` `while` `read` `write` |
| 标识符 | `IDENT` | 字母或下划线开头，后接字母、数字、下划线 |
| 整数常量 | `NUMBER` | 十进制非负整数，如 `0`、`123` |
| 算术运算符 | `OP_PLUS` / `OP_MINUS` / `OP_MUL` / `OP_DIV` | `+` `-` `*` `/` |
| 关系运算符 | `OP_LT` / `OP_GT` / `OP_EQ` / `OP_NE` / `OP_LE` / `OP_GE` | `<` `>` `==` `!=` `<=` `>=` |
| 赋值运算符 | `OP_ASSIGN` | `=` |
| 分隔符 | `SEMI` / `LPAREN` / `RPAREN` / `LBRACE` / `RBRACE` | `;` `(` `)` `{` `}` |
| 结束符 | `EOF` | 无 |

说明：

- Token 的 `value` 保存原始词素文本，解析阶段自行把 `NUMBER` 转为 `int`。
- 关键字区分大小写，均为小写。
- 空白（空格、制表符、换行）与注释（若支持）在词法阶段丢弃。

## 4. 语法分析阶段（`src/parser/`）

### 4.1 模块 API

```python
# src/parser/__init__.py
class ParseError(Exception):
    def __init__(self, message: str, line: int, column: int, token_type: str = "") -> None: ...

class Parser:
    def __init__(self, grammar_path: str | Path) -> None: ...
    def parse(self, tokens: list[Token]) -> ASTNode: ...
    def parse_file(self, source: str, source_name: str = "<input>") -> ASTNode:
        """便捷方法：内部调用 build_lexer + tokenize + parse。"""

def build_parser(grammar_path: str | Path) -> Parser:
    """读取 rules/grammar.txt，构造语法分析器（生成器入口）。"""
```

约束：

- `parse()` 的返回值必须是 `Program` 节点（AST 根）。
- 语法错误时抛出 `ParseError`，包含首个出错 Token 的位置。
- 根节点及所有子节点都必须带 `line`、`column`，取自对应语法成分的首个 Token。

### 4.2 AST 节点结构

所有节点序列化为 JSON 对象，公共字段：

| 字段 | 类型 | 说明 |
| ---- | ---- | ---- |
| `kind` | string | 节点类型，见 4.3 节 |
| `line` | int | 起始行号 |
| `column` | int | 起始列号 |

### 4.3 节点类型定义

| `kind` | 额外字段 | 说明 |
| ------ | -------- | ---- |
| `Program` | `statements: ASTNode[]` | 程序根节点 |
| `Block` | `statements: ASTNode[]` | 复合语句 `{ ... }` |
| `VarDecl` | `name: str`, `init: ASTNode \| null` | `int x;` / `int x = expr;` |
| `Assign` | `name: str`, `value: ASTNode` | `x = expr;` |
| `If` | `condition: ASTNode`, `then_branch: ASTNode`, `else_branch: ASTNode \| null` | `if` / `if-else` |
| `While` | `condition: ASTNode`, `body: ASTNode` | `while (expr) stmt` |
| `Read` | `name: str` | `read(x);` |
| `Write` | `value: ASTNode` | `write(expr);` |
| `BinaryOp` | `op: str`, `left: ASTNode`, `right: ASTNode` | 二元运算，`op` 取值见下 |
| `Identifier` | `name: str` | 变量引用 |
| `Number` | `value: int` | 整数字面量 |

`BinaryOp.op` 取值：`+ - * / < > == != <= >=`（与 Token 词素一致）。

表达式优先级由 AST 结构体现，不再单独保存括号节点。

### 4.4 AST 序列化示例

源代码：

```c
int x = 1;
while (x < 10) {
    x = x + 1;
}
```

AST（节选）：

```json
{
  "kind": "Program",
  "line": 1,
  "column": 1,
  "statements": [
    {
      "kind": "VarDecl", "line": 1, "column": 1,
      "name": "x",
      "init": {
        "kind": "Number", "line": 1, "column": 9, "value": 1
      }
    },
    {
      "kind": "While", "line": 2, "column": 1,
      "condition": {
        "kind": "BinaryOp", "line": 2, "column": 8, "op": "<",
        "left":  { "kind": "Identifier", "line": 2, "column": 8, "name": "x" },
        "right": { "kind": "Number", "line": 2, "column": 12, "value": 10 }
      },
      "body": {
        "kind": "Block", "line": 2, "column": 15,
        "statements": [
          {
            "kind": "Assign", "line": 3, "column": 5,
            "name": "x",
            "value": {
              "kind": "BinaryOp", "line": 3, "column": 9, "op": "+",
              "left":  { "kind": "Identifier", "line": 3, "column": 9, "name": "x" },
              "right": { "kind": "Number", "line": 3, "column": 13, "value": 1 }
            }
          }
        ]
      }
    }
  ]
}
```

### 4.5 AST 可视化

- 输出 Graphviz DOT 文件 `output/<program>/ast.dot`，节点标签使用 `kind` 及关键字段（如 `op`、`name`、`value`）。
- 可选：通过 `dot -Tpng ast.dot -o ast.png` 生成图片，供答辩展示。

## 5. 中间代码阶段（`src/irgen/`）

### 5.1 模块 API

```python
# src/irgen/__init__.py
class IRError(Exception):
    def __init__(self, message: str, line: int = 0, column: int = 0) -> None: ...

class IRGenerator:
    def __init__(self) -> None: ...
    def generate(self, ast: ASTNode) -> list[Instruction]: ...

def generate(ast: ASTNode) -> list[Instruction]:
    """输入 AST 根节点，输出三地址代码指令列表。"""
```

约束：

- 输入必须是 `Program` 节点，否则抛出 `IRError`。
- 输出指令按执行顺序排列，可直接逐行打印。
- 采用**三地址代码**路线；若组内改用 LLVM IR，需另行补充契约章节。

### 5.2 指令结构

```python
@dataclass(frozen=True)
class Instruction:
    op: str
    result: str | None = None  # 目标：变量或临时变量
    arg1: str | None = None    # 操作数：变量、常量、临时变量或标签
    arg2: str | None = None    # 第二操作数或跳转标签
```

序列化时 `op`、`result`、`arg1`、`arg2` 四个键始终存在，未使用者为 `null`。

| `op` | 语义 | `result` | `arg1` | `arg2` |
| ---- | ---- | -------- | ------ | ------ |
| `=` | 赋值 | 变量 | 操作数 | `null` |
| `+ - * / < > == != <= >=` | 二元运算 | 变量/临时变量 | 左操作数 | 右操作数 |
| `read` | 输入 | 变量 | `null` | `null` |
| `write` | 输出 | `null` | 操作数 | `null` |
| `label` | 定义标签 | `null` | 标签名 | `null` |
| `goto` | 无条件跳转 | `null` | 标签名 | `null` |
| `ifFalse` | 条件为假时跳转 | `null` | 条件操作数 | 标签名 |

约定：

- 临时变量命名 `t0`、`t1`……，标签命名 `L0`、`L1`……，各自从 0 单调递增，整个程序内唯一。
- `int x;`（无初始化）不生成指令；`int x = expr;` 等价于赋值 `x = expr`。
- 操作数 `arg1`/`arg2` 为字符串形式：变量名、十进制整数字面量、临时变量名或标签名。

### 5.3 IR 序列化示例

源代码：

```c
int x = 1;
while (x < 10) {
    x = x + 1;
}
```

三地址代码：

```text
x = 1
L0:
t0 = x < 10
ifFalse t0 goto L1
t1 = x + 1
x = t1
goto L0
L1:
```

JSON 形式（节选）：

```json
[
  {"op": "=",       "result": "x",  "arg1": "1",  "arg2": null},
  {"op": "label",   "result": null, "arg1": "L0", "arg2": null},
  {"op": "<",       "result": "t0", "arg1": "x",  "arg2": "10"},
  {"op": "ifFalse", "result": null, "arg1": "t0", "arg2": "L1"},
  {"op": "+",       "result": "t1", "arg1": "x",  "arg2": "1"},
  {"op": "=",       "result": "x",  "arg1": "t1", "arg2": null},
  {"op": "goto",    "result": null, "arg1": "L0", "arg2": null},
  {"op": "label",   "result": null, "arg1": "L1", "arg2": null}
]
```

## 6. 错误处理约定

1. 各阶段定义独立异常：`LexError`、`ParseError`、`IRError`，均包含可读错误信息。
2. 错误信息格式统一为：`<阶段> 错误 [行:列]：<描述>`，例如：
   `词法错误 [2:5]：无法识别的字符 '@'`
3. 采用**遇错即停**策略：首个错误抛出后终止当前阶段，由 `run_all.py` 统一捕获并返回退出码 1。
4. 错误对象序列化为 JSON 时字段固定：`{"stage", "message", "line", "column", "lexeme"}`，无对应值时用 `null`。
5. 禁止在错误处理中吞掉异常或输出到非法位置；诊断信息输出到 `stderr`。

## 7. 运行入口与输出文件

### 7.1 计划命令行

```bash
python run_all.py <source.minic> [--out output/<name>]
```

未提供源文件时，默认编译 `tests/mini_c_demo/` 下的示例程序。

### 7.2 输出目录结构

```
output/<program>/
├── tokens.json   # Token 列表（3.2 节格式）
├── ast.json      # AST（4.2 节格式）
├── ast.dot       # Graphviz 可视化
└── ir.txt        # 三地址代码，每行一条指令
```

`tokens.json`、`ast.json` 使用 2 空格缩进、UTF-8 编码。

### 7.3 阶段调用时序

`run_all.py` 负责：

1. 构造词法分析器并读取源文件 → `tokens.json`
2. 构造语法分析器并解析 Token 流 → `ast.json`、`ast.dot`
3. 遍历 AST 生成中间代码 → `ir.txt`
4. 捕获 `LexError` / `ParseError` / `IRError`，打印错误并设置退出码

## 8. 契约测试

`tests/contract/` 下的测试应至少覆盖：

- Token 流以 `EOF` 结尾、位置信息递增、类型符合 3.3 节。
- AST 根节点为 `Program`，所有节点含 `kind`/`line`/`column`，字段符合 4.3 节。
- IR 指令 `op` 在 5.2 节集合内，临时变量与标签命名符合约定。
- 三个阶段串联时，同一示例程序可以无异常走通。

## 9. 变更管理

| 版本 | 日期 | 变更说明 |
| ---- | ---- | -------- |
| v0.1 | 2026-12-01 | 初稿：定义 Token、AST、IR 格式与模块 API |
| v0.2 | 2026-12-09 | 共享代码目录由 `common/` 调整为 `src/common/`，使 `run_all.py` 现有的 `sys.path` 设置即可导入；补充 `common.token` 导出 Token 类型常量与 `TOKEN_TYPES` 的说明 |

修改本契约时，需同步更新本表、相关测试和 README。
