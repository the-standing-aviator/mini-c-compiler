# Mini-C 编译器阶段接口契约

> v0.3 评审稿 · 2026-12-22 修订 · 适用于 Python 3.10+
>
> 依据《编译原理-期末项目(2026)》附录的词法表与产生式 (1)–(37)。本文规定阶段接口与验收行为，运行示例见 [README](../README.md)。

## 1. 范围与调用顺序

核心交付包括两个分析器生成器、词法分析、语法分析、AST 可视化与三地址代码（TAC）生成。
TAC 解释执行为第一项扩展。优化、LLVM 后端及从文件恢复分析器均不影响核心验收。

```python
from lexer import build_lexer
from parser import build_parser
from irgen import generate

lexer = build_lexer("rules/lex_rules.txt")
parser = build_parser("rules/grammar.txt")
tokens = lexer.tokenize(source, source_name="demo.minic")
program = parser.parse(tokens)
code = generate(program)
```

- 调用方提供 `source: str`。两个 `build_*` 函数各读取自己的规则，返回可重复使用的分析器。每次分析独立计数，失败后可处理新输入。
- `tokenize`、`parse`、`generate` 只处理内存数据，不修改输入、不读写文件。命令行入口负责文件、诊断和退出码。
- `src/` 是导入根目录。入口将其加入 `sys.path`，独立运行时设置 `PYTHONPATH`。包内用相对导入，跨阶段只依赖 `common`。`common` 不依赖任何编译阶段。
- 算法、生成器报告和分工见 [设计说明](design.md)。文中的“必须”约束可观察行为，内部文件拆分由各阶段决定。

## 2. 通用约定

| 项目 | 约定 |
| --- | --- |
| 环境 | 核心使用 Python 标准库。生成 `ast.dot` 必须成功，渲染 PNG 可选，缺少 Graphviz 不影响编译 |
| 编码 | 文本显式使用 UTF-8。输出文件使用 LF 换行。JSON 使用 `ensure_ascii=False, indent=2`，对象键序不限，数组顺序有意义 |
| 位置 | 行列从 1 开始，取词素首字符。Tab 算 1 列，`\n`、`\r\n`、`\r` 各算一次换行。无位置时行列同时为 `None` |
| 文件交换 | 独立运行的 Parser 只接收 Token JSON 和文法，IRGen 只接收 AST JSON。二者均不得重新读取源程序 |
| 错误 | 首错即停。诊断写 `stderr`，产物写文件。成功返回 0，编译或运行时错误返回 1，参数、I/O、编码、JSON 格式或结构错误返回 2 |

## 3. 共享类型与序列化

### 3.1 Token

`common.token` 导出以下冻结数据类、§4 表中的同名字符串常量及三张查找表。保留 `from common import Token` 入口。

```python
@dataclass(frozen=True)
class Token:
    type: str           # 见 §4
    value: str | None   # 原始词素；EOF 为 None
    line: int
    column: int
    def to_dict(self) -> dict: ...

TOKEN_TYPES: frozenset[str]             # 26 种类型，含 EOF
TOKEN_LEXEMES: dict[str, str | None]    # 类型 → 固定词素，IDENT、NUMBER、EOF 对应 None
KEYWORDS: dict[str, str]                # 六个关键字的词素 → KW_* 类型
```

`tokens.json` 是对象数组。每个对象恰有 `type`、`value`、`line`、`column` 四个键。
例如输入 `int x;`（末尾无换行）得到下列数据。

```json
[
  {"type": "KW_INT", "value": "int", "line": 1, "column": 1},
  {"type": "IDENT",  "value": "x",   "line": 1, "column": 5},
  {"type": "SEMI",   "value": ";",   "line": 1, "column": 6},
  {"type": "EOF",    "value": null,  "line": 1, "column": 7}
]
```

### 3.2 AST

`common.ast` 导出 `ASTNode`、§5 中的 11 个具体节点类及 `walk(node)`。
所有节点仅接受关键字参数，必传 `line`、`column` 和该类的全部语义字段。可空字段显式传 `None`。
`kind` 是自动给出的类名字符串，调用者不能传入。

```python
from common.ast import ASTNode, Number, Program, VarDecl, walk

decl = VarDecl(
    line=1, column=1, name="x",
    init=Number(line=1, column=9, value=1),
)
program = Program(line=1, column=1, statements=[decl])
assert ASTNode.from_dict(program.to_dict()).to_dict() == program.to_dict()
assert [node.kind for node in walk(program)] == ["Program", "VarDecl", "Number"]
```

`ast.json` 直接存放根节点对象。`to_dict()` 使用显式栈构造嵌套字典，每个节点输出 `kind`、`line`、`column` 和全部语义字段，空值写 `null`。
`ASTNode.from_dict(d)` 恢复具体子类，遇到未知节点、缺失或多余字段、非法字段值、子节点类型不符或循环引用时抛 `ValueError`。行列为正整数，`name` 必须符合 §4 的标识符规则且不能是关键字，`Number.value` 必须为非负整数。布尔值不能代替整数。
`walk` 按 §5 的字段顺序前序遍历，列表按源码顺序访问，跳过空子节点。

### 3.3 四元式

`common.instruction` 导出以下冻结数据类。`to_dict()` 始终输出全部四个字段，未使用的值为 `null`。

```python
@dataclass(frozen=True)
class Instruction:
    op: str
    result: str | None = None
    arg1: str | None = None
    arg2: str | None = None
    def to_dict(self) -> dict: ...
    def format(self) -> str: ...   # ir.txt 的单行文本
```

### 3.4 错误

`common.errors` 定义统一的错误记录与异常。阶段包分别重新导出对应的异常类，便于调用方捕获。

```python
@dataclass(frozen=True)
class ErrorRecord:
    stage: str                                  # "lexer" | "parser" | "irgen" | "runtime"
    message: str                                # 中文描述，不含阶段前缀
    line: int | None = None
    column: int | None = None
    lexeme: str | None = None
    token_type: str | None = None

    def format(self) -> str: ...                # "<阶段文本>错误 [行:列]：<message>"
    def to_dict(self) -> dict: ...              # 六个键始终存在

class CompilerError(Exception):
    stage: ClassVar[str]
    record: ErrorRecord
    def __init__(self, message: str, line: int | None = None, column: int | None = None,
                 lexeme: str | None = None, token_type: str | None = None) -> None: ...

class LexError(CompilerError):     stage = "lexer"
class ParseError(CompilerError):   stage = "parser"
class IRError(CompilerError):      stage = "irgen"
class RuntimeIRError(CompilerError): stage = "runtime"
```

`format()` 的阶段文本映射：`lexer → "词法"`、`parser → "语法"`、`irgen → "中间代码"`、`runtime → "运行时"`。位置为 `None` 时输出 `[-:-]`。

`lexeme` 和 `token_type` 无值时仍保留键。示例诊断为 `词法错误 [2:5]：无法识别的字符 '@'`。
解释器内部可使用 `RuntimeIRError`，对外通过 §7 的 `RunResult.error` 报告失败。

### 3.5 文件读写

`common.serialize` 提供以下公共函数。入口在调用前创建目录，文件解码和结构校验失败按 §2 处理。

```python
def dump_json(obj, path: str | Path) -> None: ...
def load_json(path: str | Path) -> object: ...
def write_text(text: str, path: str | Path) -> None: ...
def write_dot(dot_text: str, path: str | Path) -> None: ...
def write_tokens(tokens: list[Token], path) -> None: ...
def write_ast(ast: ASTNode, path) -> None: ...
def ast_to_dot(ast: ASTNode) -> str: ...
def write_ast_dot(ast: ASTNode, path) -> None: ...
def write_instructions(code: list[Instruction], path) -> None: ...   # 一行一条
def read_tokens(path: str | Path) -> list[Token]: ...
def read_ast(path: str | Path) -> Program: ...
```

`load_json` 优先使用标准库解码，嵌套过深时改用显式栈读取对象和数组。`read_tokens`、`read_ast` 和独立 IRGen 共用此逻辑。
`read_tokens` 负责对象字段、类型与词素校验，EOF 的数量和位置由 `parse` 校验。
`read_ast` 调用 `ASTNode.from_dict` 并检查根为 `Program`。
DOT 每个节点出现一次，按前序分配编号，标签包含节点类型及对应的名称、数字或运算符。节点类型和详情之间使用一个 DOT 换行转义 `\n`。同一输入重复生成的 DOT 文本一致。

## 4. 词法分析

```python
# lexer
def build_lexer(rules_path: str | Path) -> Lexer: ...

class Lexer:
    def tokenize(self, source: str, source_name: str = "<input>") -> list[Token]: ...
```

| 类别 | `type` | 词素 |
| ---- | ------ | ---- |
| 关键字 | `KW_INT` / `KW_IF` / `KW_ELSE` / `KW_WHILE` / `KW_READ` / `KW_WRITE` | `int` `if` `else` `while` `read` `write` |
| 标识符 | `IDENT` | `[a-zA-Z_][a-zA-Z0-9_]*` |
| 整型常量 | `NUMBER` | `[0-9]+`，前导零允许（`007`），解析时按十进制转 `int` |
| 算术 | `OP_PLUS` / `OP_MINUS` / `OP_MUL` / `OP_DIV` | `+` `-` `*` `/` |
| 关系 | `OP_LT` / `OP_GT` / `OP_EQ` / `OP_NE` / `OP_LE` / `OP_GE` | `<` `>` `==` `!=` `<=` `>=` |
| 赋值 | `OP_ASSIGN` | `=` |
| 分隔符 | `SEMI` / `COMMA` / `LPAREN` / `RPAREN` / `LBRACE` / `RBRACE` | `;` `,` `(` `)` `{` `}` |
| 结束符 | `EOF` | 无（`value` 为 `null`） |

- 优先级只允许非负十进制数字串 `[0-9]+`，省略时为 0。扫描器在每次开始匹配前跳过空白，模式内部的空格仍可参与匹配。
- 规则文件覆盖除 `EOF` 外全部 25 种类型。关键字区分大小写。最长匹配优先，同长度取较高优先级。`int` 是 `KW_INT`，`intx` 是 `IDENT`。
- 构造阶段拒绝可匹配空串的规则、非法模式和最高优先级并列的不同类型，抛 `LexError` 并指出规则行。规则格式见 [设计说明](design.md)。
- 跳过空格、Tab 和换行。Mini-C 不支持注释，`/` 作为除号处理。逗号必须生成 `COMMA`，当前文法在语法阶段拒绝它。
- 无法识别字符时抛 `LexError`，记录该字符及其起始行列，禁止跳过。
- 正常返回的列表按源码顺序排列，末尾有且仅有一个 `EOF`，值为 `None`。其位置是扫描完所有字符（包括尾部空白）后的光标位置。空输入只有 `(1, 1)` 的 EOF，`x\r\n` 的 EOF 在 `(2, 1)`。

## 5. 语法分析

```python
# parser
def build_parser(grammar_path: str | Path) -> Parser: ...

class Parser:
    def parse(self, tokens: list[Token]) -> Program: ...
```

- 文法中的 `IDENT`、`NUMBER` 按 Token 类型匹配，固定终结符按词素匹配。`EOF` 映射到分析表中的 `$`，不生成 AST 节点。
- `build_parser` 和 `python -m parser gen/run` 使用 Mini-C 语义动作，要求开始符号为 `S`，37 条产生式的内容与顺序必须匹配任务书。构造阶段发现不兼容即抛 `ParseError`。
- `parse` 先检查 Token 流末尾是否恰有一个 EOF，再查分析表。缺失 EOF 时行列为空，提前结束定位到第一个提前出现的 EOF，连续重复定位到第二个 EOF。这些诊断说明流的完整性要求。
- 查表失败时抛 `ParseError`，记录首个错误 Token 的位置、类型、词素及当前状态期望的终结符。
- 空程序合法。乘除优先于加减，算术运算左结合，禁止连续比较和一元负号。`else` 结合最近的未匹配 `if`。
- 构造时仅允许任务书文法中产生式 (16) 遇到 `else` 的移进/归约冲突，优先移进并记录。其他冲突报告后抛 `ParseError`，列出涉及的产生式编号。

下表中 `Stmt` 表示七种语句节点，`Expr` 表示三种表达式节点。两者仅用于描述字段类型。
表中 `?` 表示可为 `None`。所有节点还含 §3.2 的公共字段。

| 类名 | 语义字段（按遍历顺序） | 位置 |
| --- | --- | --- |
| `Program` | `statements: list[Stmt]` | 第一条语句，空程序取 EOF |
| `Block` | `statements: list[Stmt]` | `{` |
| `VarDecl` | `name: str`, `init: Expr?` | `int` |
| `Assign` | `name: str`, `value: Expr` | 左侧标识符 |
| `If` | `condition: Expr`, `then_branch: Stmt`, `else_branch: Stmt?` | `if` |
| `While` | `condition: Expr`, `body: Stmt` | `while` |
| `Read` | `name: str` | `read` |
| `Write` | `value: Expr` | `write` |
| `BinaryOp` | `op: str`, `left: Expr`, `right: Expr` | 左子节点的位置 |
| `Identifier` | `name: str` | 标识符 |
| `Number` | `value: int` | 数字词素 |

`BinaryOp.op` 保存运算符词素。`007` 在 Token 中保留原文，在 AST 中为整数 `7`。十进制转换受运行环境的 Python 整数转换位数限制。超过限制的数字仍可生成 `NUMBER`，归约时报告带位置的 `ParseError`，退出 1。
括号直接返回内部节点并保留其位置。`StatementList` 折叠为列表，其他中间非终结符不建节点。
详见 [产生式与 AST 的对应关系](design.md#归约动作)。

## 6. 三地址代码生成

```python
# irgen
class ProgramLike(Protocol):
    def to_dict(self) -> dict: ...

class IRGenerator:
    def generate(self, ast: dict | ProgramLike) -> list[Instruction]: ...

def generate(ast: dict | ProgramLike) -> list[Instruction]: ...
```

输入可以是 `Program` 实例、符合 §5 的根节点字典，或提供 `to_dict()` 并返回该字典的对象。
两个入口生成相同的未优化四元式列表，按指令在文件中的顺序排列。每次调用重置编号。
根节点错误、节点不受支持或运算符非法时抛 `IRError`，尽可能附上节点位置。独立 IRGen 将 AST 结构错误（`InvalidAST`）按输入错误处理，退出 2。结构正确但运算符不受支持时按生成错误处理，退出 1。

| `op` | `result` | `arg1` | `arg2` | `format()` 示例 |
| --- | --- | --- | --- | --- |
| `=` | 用户变量 | 操作数 | — | `x = 1` |
| `+ - * / < > == != <= >=` | 临时变量 | 左操作数 | 右操作数 | `%t0 = x < 10` |
| `read` | 用户变量 | — | — | `read x` |
| `write` | — | 操作数 | — | `write x` |
| `label` | — | 标签 | — | `L0:` |
| `goto` | — | 标签 | — | `goto L0` |
| `ifFalse` | — | 条件操作数 | 标签 | `ifFalse %t0 goto L1` |

- 表中“—”对应 `None`。操作数均为字符串，可表示用户变量、十进制整数或临时变量。用户变量保留原名。`%t0`、`%t1` 等无法与合法标识符冲突。标签 `L0`、`L1` 等使用独立的标签表，允许同名用户变量。
- 临时变量和标签分别从 0 连续分配。每个名称在对应空间中只定义一次，可以引用多次。每个跳转目标都要定义。标签按分配顺序编号，嵌套时定义顺序可以不同。
- 语句按源码顺序生成。二元表达式先左后右，两个操作数就绪后分配临时变量。`int x;` 不生成指令，有初值的声明按赋值处理。`read` 直接写入用户变量。`write` 直接输出求值结果，`write(7);` 生成 `write 7`。
- `if` 先分配假分支标签，有 `else` 时再分配汇合标签。`while` 先分配循环头标签，再分配出口标签。两者都在进入子语句之前完成分配，详见 [控制流模板](design.md#控制流模板)。
- 整数 0 为假，非零为真，比较返回 0 或 1。除法向零截断，如 `(0-7)/2` 得到 `-3`。
- `format()` 不含换行。`ir.txt` 每条指令占一行，非空文件以 LF 结尾。空程序生成空列表及零字节的 `ir.txt`。

## 7. 可选的 TAC 解释执行

```python
# src/irgen/interp.py
@dataclass
class RunResult:
    outputs: list[int]                  # write 依次输出的值
    variables: dict[str, int]           # 程序结束时用户变量的终值（不含临时变量）
    steps: int                          # 实际执行的非 label 指令条数
    error: ErrorRecord | None           # 运行时错误；无错误为 None

def execute(code: list[Instruction],
            stdin_values: Iterable[int] = (),
            max_steps: int = 100000) -> RunResult: ...
```

- 全局变量表不区分块作用域。赋值或 `read` 创建或更新变量，重复声明不报错。结果只包含已赋值的用户变量，排除临时变量。
- `read` 顺序消费输入，`write` 顺序追加整数输出。输入不足、读取未赋值变量、除零或超出步数均返回 `stage="runtime"` 的错误记录，位置为空。保留已产生的输出和失败前的用户变量。
- `steps` 统计成功执行的非 `label` 指令，跳转也计数。执行下一条非标签指令将超过 `max_steps` 才报错。恰好用完预算并正常结束算成功。
- `run.txt` 依次包含 `# stdin`、`# stdout`、`# variables`、`# steps` 四节。给定输入与实际输出每行一个整数，变量按名称升序写 `name=value`。失败时追加 `# error` 和 `error.format()`，同步写诊断并退出 1。

## 8. 命令行与文件

在仓库根目录运行统一入口，无需设置 `PYTHONPATH`。默认编译到 TAC，追加 `--exec` 可解释执行并在终端逐行显示 `write` 的输出。

```text
python run_all.py [SOURCE] [--stage lexer|parser|irgen] [--out DIR] [--exec [--stdin FILE]]
python run_all.py --gen lexer|parser [--out DIR]
```

| `--stage` | 执行范围 | 本次新增文件 |
| --- | --- | --- |
| `lexer` | 仅词法 | `tokens.json` |
| `parser` | 词法、语法 | `ast.json`、`ast.dot` |
| `irgen`（默认） | 词法、语法、TAC | `ir.txt`，请求执行时再写 `run.txt` |

- 省略 `SOURCE` 使用 [basic.minic](../tests/mini_c_demo/basic.minic)。此时 `--exec` 默认搭配 [basic.in](../tests/mini_c_demo/basic.in)，预期输出见 [basic.out](../tests/mini_c_demo/basic.out)。显式传入源码时默认输入为空。
- `--stdin FILE` 覆盖默认输入，每行一个有符号十进制整数，忽略空行及以 `#` 开头的注释行。非法行、单独使用 `--stdin` 或在非 IR 阶段使用 `--exec` 均退出 2。
- 默认写入 `output/<program>/`。取源文件名去掉最后一个扩展名，将每个不属于 `[0-9A-Za-z_.-]` 的字符替换为 `_`。空名、`.`、`..` 和 `_generated` 需要显式指定 `--out`。`--out DIR` 直接指定最终目录。
- 一键入口仅保留本次成功阶段的编译产物，失败阶段不写半成品。清理范围见下文。运行时失败仍保留 `run.txt`。
- `--gen lexer` 和 `--gen parser` 分别生成词法、语法分析器报告，默认写入 `output/_generated/`。两种报告可共存。`--gen` 不接受源码、`--stage`、`--exec` 或 `--stdin`。
- 渲染示例为 `dot -Tpng output/basic/ast.dot -o output/basic/ast.png`。答辩前准备可展示的 AST 图片。

### 独立运行

先在 PowerShell 中执行 `$env:PYTHONPATH="src"`，或在 Bash 中执行 `export PYTHONPATH=src`。
生成器模式写入报告。分析模式由各自的入口现场构造分析器，无需预先执行 `gen`。

```bash
python -m lexer gen --rules rules/lex_rules.txt --out output/_generated
python -m parser gen --grammar rules/grammar.txt --out output/_generated
python -m lexer run --rules rules/lex_rules.txt --source tests/mini_c_demo/basic.minic --out output/basic
python -m parser run --grammar rules/grammar.txt --tokens output/basic/tokens.json --out output/basic
python -m irgen run --ast output/basic/ast.json --out output/basic
```

各阶段只生成本阶段的文件。`gen` 省略 `--out` 时写 `output/_generated/`。独立 `run` 省略 `--out` 时，Lexer 取去掉最后一个扩展名的源文件名，Parser 和 IRGen 取输入 JSON 解析到实际路径后的父目录名。三者使用统一入口的字符替换与保留名规则，写入 `output/<program>/`。

独立 IRGen 支持 `--exec` 和 `--stdin FILE`，未指定输入时使用空输入。执行结果写入 `run.txt`，正常输出不回显到终端。独立运行时应检查每一步的退出码，上一步失败就停止。

### 重跑与文件保护

统一入口和独立入口可以交替使用同一目录。`common.outputs` 先核对输入路径、清单格式与文件的 SHA-256 校验值，再清理本次失效的产物。清理仅限指定输出目录中已登记且内容未变的文件。

| 入口 | 清单 | 重跑时失效的编译产物 |
| --- | --- | --- |
| `run_all.py` 编译 | `.run_all_manifest.json` | Token、AST、TAC、执行报告，含本次未请求的后续阶段 |
| `lexer run` | `.lexer_manifest.json` | Token 及全部下游产物 |
| `parser run` | `.parser_manifest.json` | AST、TAC、执行报告，保留 Token |
| `irgen run` | `.irgen_manifest.json` | TAC、执行报告，保留 Token 和 AST |

- 各入口互认以上清单。独立入口接续统一入口时，统一清单保留上游记录。每个阶段先写临时目录，完整后再发布。正常进入编译后若某阶段失败，保留此前成功阶段的文件。
- 两种生成器报告分别共用 `.run_all_lexer_manifest.json` 和 `.run_all_parser_manifest.json`。两类报告互不清理，也不清理编译产物。
- 若目标文件与输入冲突、清单损坏、输出路径为符号链接，或要写入的文件未登记、已被手动修改，拒绝覆盖并退出 2。预检查失败时不清理旧产物。旧版独立入口未登记的 AST、报告按用户文件保护，建议使用 `--out` 指定新目录。

## 9. 联调与验收

[完整样例](../tests/contract/fixtures/demo/) 给出同一程序的源码、Token、AST、TAC 和可选执行结果。
各阶段可直接使用上游预期文件独立测试。JSON 按解析后的结构比较，文本按 LF 统一换行后比较。

例如，可运行以下命令，再将 `output/demo/ir.txt` 与 [预期 TAC](../tests/contract/fixtures/demo/ir.txt) 比较。

```bash
python run_all.py tests/contract/fixtures/demo/source.minic --exec --out output/demo
```

```c
int x = 1;
while (x < 10) {
    x = x + 1;
}
write(x);
```

```text
x = 1
L0:
%t0 = x < 10
ifFalse %t0 goto L1
%t1 = x + 1
x = %t1
goto L0
L1:
write x
```

输出为 `10`。执行步数为 `1 + 9 × 5 + 2 + 1 = 49`，分别对应初始化、九次循环、退出前的最后一次判断和直接输出。

## 10. 变更管理

| 版本 | 变更 |
| --- | --- |
| v0.1 | 定义 Token、AST、IR 和阶段 API |
| v0.2 | 共享代码迁入 `src/common/`，使用 `common.token` |
| v0.3（待评审） | 增加 `COMMA`，统一 AST 构造、EOF 与异常，使用 `%tN`，直接输出操作数，执行改为显式 `--exec` |

本次 v0.3 修订明确了关键字构造、深层 JSON、EOF 预检查和输出清单互认规则。旧调用方须按 §3.2 显式传入字段名，旧产物迁移见 §8。

跨阶段变更通过团队评审确认，同步更新 README、[验收用例](design.md#验收用例)、测试数据和受影响的实现。发现契约缺陷时记录影响及迁移方式。
