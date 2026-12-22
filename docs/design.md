# Mini-C 生成器设计与验收

[接口契约](interface_contract.md)规定各阶段交换的数据和错误行为。本页记录规则输入格式、算法选择、生成器报告与联调方法。快速运行方法见 [README](../README.md)。

## 词法规则

`rules/lex_rules.txt` 每行写 `类型 模式 [优先级]`。类型取自契约 §4，优先级为非负十进制整数（`[0-9]+`），默认 0。不接受符号、下划线或非 ASCII 数字。
空行忽略。引号和字符类外，未转义的 `#` 开始行尾注释，空白分隔字段，模式内部的连接直接相邻书写。

```text
KW_INT      "int"                   100
IDENT       [a-zA-Z_][a-zA-Z0-9_]*  10
NUMBER      [0-9]+                   10
OP_ASSIGN   "="
OP_EQ       "=="
COMMA       ","
```

| 语法 | 含义 |
| ---- | ---- |
| `"..."` | 字面量，内部支持转义 `\" \\ \t \n` |
| `[...]` | 字符类，支持 `a-z` 区间与 `^` 取反 |
| `r1r2` | 连接 |
| `r*` `r+` `r?` | 闭包、正闭包、可选 |
| `r1\|r2` | 选择 |
| `(r)` | 分组 |
| `.` | 匹配除 LF 外的单个字符 |
| `\r`、`\xHH` | 回车、两位十六进制码点对应的字符 |

不支持 `{n,m}`、锚点、反向引用；需要定长重复时手写或用 `?` 组合。

### 从模式生成扫描器

1. 用 Thompson 算法构造 NFA，保留接受状态对应的类型、规则行和优先级。扫描器在每次匹配前跳过空格、Tab 和换行。只含这些空白的模式虽可建表，但扫描时不会命中。`EOF` 由扫描器追加，禁止写成文件规则。拒绝 `[0-9]*` 等可空模式，保证每次匹配都前进。
2. 用子集构造法生成 DFA。在同一接受状态中选优先级最高的规则。最高优先级并列且类型不同时报告冲突。关键字优先级高于 `IDENT`。
3. 按接受类型和优先级区分初始等价类，再按转移细分。最小化前后的扫描结果必须一致，不能把接受不同 Token 的状态合并。
4. 扫描时保留最近一次可接受的位置。最长匹配先于优先级，因此 `intx` 是一个标识符，`==` 是一个关系运算符。

### 词法生成器报告

独立 `lexer gen` 默认写入 `output/_generated/`。报告用于演示与检查，核心 API 无需从磁盘恢复 DFA。

| 文件 | 内容 |
| ---- | ---- |
| `lex_nfa.dot` | Thompson 构造得到的 NFA |
| `lex_dfa_raw.json` | 子集构造后、最小化前的 DFA（`"minimized": false`） |
| `lex_dfa.json` | 最小化后的 DFA（`"minimized": true`） |
| `lex_dfa.dot` | 最小化后的 DFA 可视化 |
| `lex_report.txt` | 规则数、NFA 状态数、DFA 状态数、最小化后状态数、冲突/告警信息 |

两份 DFA JSON 采用同一结构。下面用一个只识别单字符的示意自动机展示字段。

```json
{
  "kind": "DFA",
  "minimized": true,
  "start": 0,
  "accept": [{"state": 1, "type": "IDENT", "priority": 10}],
  "states": [0, 1],
  "transitions": [{"from": 0, "to": 1, "ranges": [[95, 95], [97, 122]]}]
}
```

`ranges` 表示 Unicode 码点闭区间，按下界升序排列。转移按起点、终点排序。按规则顺序和码点升序遍历，保持状态编号和 DOT 文本可复现。

### 词法模块实现（成员 A）

`src/lexer/` 按以下职责拆分，阶段内部只使用相对导入：

| 文件 | 职责 |
| --- | --- |
| `regex.py` | 解析规则中的匹配模式，得到 `Charset`、`Concat`、`Alt`、`Star`、`Plus`、`Optional` 语法树；引号字面量按字符序列处理 |
| `rules.py` | 读取规则文件、剥离行尾注释、校验类型/优先级/可空模式；规则记录行号 |
| `nfa.py` | Thompson 构造；每个规则的片段接受状态记录规则顺序 |
| `dfa.py` | ε 闭包、子集构造、接受规则选择、最高优先级冲突检测、Hopcroft 最小化 |
| `engine.py` | `Lexer`：构造阶段建自动机；`tokenize` 只扫描内存源码并维护行列 |
| `report.py` | 生成 `lex_dfa_raw.json`、`lex_dfa.json`、`lex_report.txt` |
| `visualize.py` | 生成 NFA、DFA 的 Graphviz DOT |
| `__main__.py` | `python -m lexer gen/run` 独立入口 |

- 最小化的初始划分按「接受类型 + 优先级」分组，而不是按规则行号分组；接受不同 Token 的状态不会被合并。DOT 与报告中的状态编号由排序后的字母表、规则顺序和稳定块序决定。
- 扫描时记录最近一次接受位置，先实现最长匹配；长度相同时由 DFA 构造阶段按优先级选出的规则决定输出类型。
- 规则构造错误（非法模式、可空模式、未知类型、优先级冲突）统一抛 `LexError`，错误记录携带规则行号；运行期不可识别字符的 `lexeme` 为具体字符。
- 规则字段拆分识别引号、字符类和反斜杠转义，`"a b"` 作为一个字段，空格属于模式本身。
- 位置跟踪把 `\n`、`\r\n`、`\r` 各算一次换行，Tab 和其他字符各算 1 列；EOF 位置是扫描完尾部空白后的光标位置。
- `lexer run` 将 `tokens.json` 登记在 `.lexer_manifest.json`。重新分析会让同目录的旧 Token 和下游产物失效。各入口统一按[重跑与文件保护](interface_contract.md#重跑与文件保护)检查输入冲突、清单和文件哈希。
- 词法测试位于 `tests/lex_test/`，覆盖正则解析、规则校验、自动机构造、扫描、报告和独立入口；阶段接口测试位于 `tests/contract/test_lexer_contract.py`。

## 语法规则

`rules/grammar.txt` 按任务书附录顺序录入全部 37 条产生式。每行一条，编号由出现顺序决定，从 1 开始。
两种箭头 `->` 和 `::=` 等价。右部符号用空白分隔，空右部、`ε` 和 `epsilon` 均表示空产生式。
`#` 开始行尾注释，空行忽略。标题、原编号和 `/* ... */` 说明需删除或改成 `#` 注释。
可用一条 `%start` 指令指定开始符号，默认取第一条产生式左部。底层文法读取与建表函数可用于其他文法。`build_parser`、`parser gen` 和 `parser run` 使用按编号绑定的 Mini-C 语义动作，建表前检查开始符号为 `S`，并核对 37 条产生式的内容和顺序。

```text
%start S
S -> Program
Program -> StatementList
StatementList -> Statement StatementList
StatementList -> ε
```

收集所有左部作为非终结符。终结符可以写 Token 类型名或固定词素，按契约 §4 的映射统一。
任务书文法用 `IDENT`、`NUMBER` 和固定词素，结束标记 `$` 由生成器引入；`EOF` 与 `$` 为系统保留符号，禁止在产生式右部或 `%start` 中显式书写。未知符号应指出文法行号。

### SLR(1) 构造

- 在内存中增加第 0 条产生式 `S' -> S`，保持原有编号。计算 FIRST、FOLLOW 和 LR(0) 项目集规范族，构造 ACTION 和 GOTO。
- 原样使用 37 条产生式并单独增广时，可用 77 个 LR(0) 项目集作自检。状态编号随遍历顺序而变化，验收关注行为。
- `FOLLOW(StatementList)` 仅含 `$` 和 `}`，与 `FIRST(Statement)` 不相交，空语句列表不会引起冲突。
- 唯一预期冲突出现在 `if ( Expr ) Statement` 后遇到 `else` 时。按契约 §5 选择移进。额外冲突需要定位原因，避免用默认移进掩盖文法错误。

### 语法生成器报告

独立 `parser gen` 默认写入 `output/_generated/`。

| 文件 | 内容 |
| ---- | ---- |
| `first_follow.txt` | 每个非终结符的 FIRST、FOLLOW，可读文本 |
| `lr0_items.txt` | LR(0) 项目集族与 GOTO，可读文本 |
| `parse_table.json` | SLR(1) ACTION/GOTO 表（机器可读，契约测试用） |
| `parse_conflicts.txt` | 冲突清单；无冲突时也要写“无冲突” |

`parse_table.json` 使用独立的 `action` 和 `goto` 对象。下例为字段节选，省略未展示的产生式和状态。

```json
{
  "kind": "SLR(1)",
  "terminals": ["int", "IDENT", "else", "$"],
  "nonterminals": ["S", "Program", "StatementList"],
  "productions": [
    {"id": 1, "lhs": "S", "rhs": ["Program"]},
    {"id": 4, "lhs": "StatementList", "rhs": []}
  ],
  "action": {
    "0": {"int": {"action": "shift", "to": 12}, "$": {"action": "reduce", "prod": 4}},
    "1": {"$": {"action": "accept"}},
    "2": {"$": {"action": "reduce", "prod": 1}},
    "71": {"else": {"action": "shift", "to": 75}}
  },
  "goto": {"0": {"S": 1, "Program": 2, "StatementList": 3}},
  "conflicts": [{"state": 71, "symbol": "else", "kind": "shift/reduce", "prod": 16, "resolved": "shift"}]
}
```

本例按仓库当前建表顺序编号。状态 0 遇到 `int` 移进状态 12，归约出 `VarDecl` 后从状态 0 转到状态 5。表的行键是状态号的十进制字符串，目标状态和产生式编号是整数。缺少 ACTION 表项表示语法错误。空产生式的右部是空数组。冲突报告保留状态、符号、候选动作及决议。

### 归约动作

下表用缩写说明语义值，实际构造函数按契约 §3.2 使用关键字参数并传入行列。括号折叠后，二元运算的位置始终取左子节点的位置。

| 产生式（任务书编号） | 归约时动作 |
| ---- | ---- |
| (1) `S -> Program` | 折叠，直接返回子节点 |
| (2) `Program -> StatementList` | 建 `Program`，`statements` 取子节点列表 |
| (3)(4) `StatementList -> ...` | 折叠为 Python 列表，**不建节点** |
| (5) `Statement -> VarDecl` | 折叠 |
| (6)–(11) `Statement -> AssignStmt/IfStmt/.../CompoundStmt` | 折叠 |
| (12) `VarDecl -> int IDENT ;` | `VarDecl(name, init=None)`，位置取 `int` |
| (13) `VarDecl -> int IDENT = Expr ;` | `VarDecl(name, init=Expr)`，位置取 `int` |
| (14) `AssignStmt -> IDENT = Expr ;` | `Assign(name, value)`，位置取 `IDENT` |
| (15) `CompoundStmt -> { StatementList }` | `Block(list)`，位置取 `{` |
| (16) `IfStmt -> if ( Expr ) Statement` | `If(cond, then, None)`，位置取 `if` |
| (17) `IfStmt -> if ( Expr ) Statement else Statement` | `If(cond, then, else)`，位置取 `if` |
| (18) `WhileStmt -> while ( Expr ) Statement` | `While(cond, body)`，位置取 `while` |
| (19) `ReadStmt -> read ( IDENT ) ;` | `Read(name)`，位置取 `read` |
| (20) `WriteStmt -> write ( Expr ) ;` | `Write(value)`，位置取 `write` |
| (21) `Expr -> RelExpr` | 折叠 |
| (22)–(27) `RelExpr -> AddExpr < AddExpr` 等 | `BinaryOp(op, left, right)`，位置取**左操作数** |
| (28) `RelExpr -> AddExpr` | 折叠 |
| (29)(30) `AddExpr -> AddExpr +\|- Term` | `BinaryOp(op, left, right)`，位置取**左操作数** |
| (31) `AddExpr -> Term` | 折叠 |
| (32)(33) `Term -> Term *\|/ Factor` | `BinaryOp(op, left, right)`，位置取左操作数 |
| (34) `Term -> Factor` | 折叠 |
| (35) `Factor -> IDENT` | `Identifier(name)`，位置取该 Token |
| (36) `Factor -> NUMBER` | `Number(int(value, 10))`，位置取该 Token |
| (37) `Factor -> ( Expr )` | 折叠，**直接返回内部 Expr 节点，不修改其 `line/column`**（不建括号节点） |

## 中间代码生成与解释执行

[IRGen](../src/irgen/) 接收语法分析器返回的 `Program` 对象或从 `ast.json` 读取的字典。`generate(ast)` 在内存中生成四元式列表。命令行入口将列表写成三地址代码（TAC），指定 `--exec` 时还会把同一份列表交给解释器。

| 文件 | 职责 |
| --- | --- |
| [`__init__.py`](../src/irgen/__init__.py) | 对外提供 `generate`、`IRGenerator`、`Instruction` 和 `IRError` |
| [`__main__.py`](../src/irgen/__main__.py) | 解析命令行参数，读取 AST 和输入数据，管理输出文件与退出码 |
| [`ast_input.py`](../src/irgen/ast_input.py) | `as_program` 将 `Program` 转为字典，用显式栈校验根节点、子节点类型、字段和源码位置 |
| [`codegen.py`](../src/irgen/codegen.py) | `_stmt` 按源码顺序翻译语句，`_expr` 按后序遍历翻译表达式，`_label` 分配跳转标签 |
| [`interp.py`](../src/irgen/interp.py) | `execute` 解释执行四元式，返回输出、用户变量终值、执行步数和错误记录 |

### 从表达式到四元式

语法分析器在构造 AST 时已经处理了运算优先级。以 `write(x + y * z);` 为例，`Write` 节点的 `value` 是加法表达式，左子树是标识符 `x`，右子树是乘法 `y * z`。

`_expr` 使用两个显式栈。节点栈 `stack` 记录接下来要处理的节点，操作数栈 `operands` 保存已处理子树的结果。每次调用 `generate` 都从 `%t0` 和 `L0` 重新编号。

1. 首次遇到二元运算时，依次压入标记为已展开的当前节点、右子节点、左子节点。栈后进先出，因此左子树先处理。
2. 遇到标识符或整数时，把变量名或十进制字符串压入操作数栈。
3. 再次取出已展开的节点时，右操作数位于栈顶。先弹出 `right`，再弹出 `left`，按 `left op right` 生成指令，并把新临时变量名压回操作数栈。遍历结束后，栈中唯一的操作数就是整个表达式的结果。

下表按生成顺序列出 [Instruction](../src/common/instruction.py) 的四个字段和 `format()` 得到的文本。处理加法时，`left` 是变量名 `"x"`，`right` 是右子树返回的临时变量名 `"%t0"`。加法的结果 `%t1` 再交给 `write`。

| `op` | `result` | `arg1` | `arg2` | `ir.txt` 中的指令 |
| --- | --- | --- | --- | --- |
| `*` | `%t0` | `y` | `z` | `%t0 = y * z` |
| `+` | `%t1` | `x` | `%t0` | `%t1 = x + %t0` |
| `write` | `None` | `%t1` | `None` | `write %t1` |

`_stmt` 处理带初值的声明和赋值时，先调用 `_expr`，再追加一条赋值指令。`int x;` 没有初值，因而不生成指令。`read(x);` 生成 `read x`，`write(7);` 生成 `write 7`，两者都无需临时变量。

### 控制流模板

`ifFalse c goto L` 在条件 `c` 为 0 时跳到 `L`，非零时顺序执行。`_stmt` 在翻译嵌套语句前先为外层分配标签，因此标签的分配顺序和它们在指令中出现的顺序可以不同。

语句栈同时保存待翻译的 AST 节点和稍后要输出的指令。以 `while` 为例，生成循环头和条件跳转后，依次压入出口标签、回跳指令、循环体。出栈时先翻译完整的循环体，然后输出回跳指令和出口标签。这样即使循环体内还有循环，也无需递归调用 `_stmt`。

| 语句 | 翻译方法 |
| --- | --- |
| `if` | 条件为假时跳到分支末尾。条件为真时执行分支，然后到达同一位置 |
| `if-else` | 条件为假时跳到 `else` 入口。真分支末尾用 `goto` 跳过假分支，两条路径在末尾汇合 |
| `while` | 先放置循环头标签，再生成条件指令。条件为假时跳到出口，循环体末尾跳回循环头，重新计算条件 |

以 [basic.minic](../tests/mini_c_demo/basic.minic) 为例，外层 `while` 先分配循环头 `L0` 和出口 `L1`。内层 `if-else` 再分配假分支入口 `L2` 和汇合点 `L3`。去掉开头的初始化、读入和最后的输出，循环部分生成如下指令。

```text
L0:
%t0 = x > 0
ifFalse %t0 goto L1
%t1 = x > 2
ifFalse %t1 goto L2
%t2 = sum + x
sum = %t2
goto L3
L2:
%t3 = sum + 1
sum = %t3
L3:
%t4 = x - 1
x = %t4
goto L0
L1:
```

### 解释执行与步数

解释器先扫描四元式，将每个标签映射到它后一条指令的下标。程序计数器 `pc` 指向下一条待执行的指令，跳转时从标签表读取新的 `pc`。变量表独立保存用户变量和临时变量的值，因此名为 `L0` 的用户变量不会干扰跳转。返回结果时过滤以 `%` 开头的临时变量。

`basic` 读入 `5` 后，`%t0` 决定是否进入循环，`%t1` 决定本轮累加 `x` 还是 `1`。比较结果为整数 `0` 或 `1`。

| 进入循环头时的 `x` | `%t0` | `%t1` | 执行路径 | `sum` 的变化 |
| --- | --- | --- | --- | --- |
| 5、4、3 | 1 | 1 | 累加 `x`，跳到 `L3` | 0 → 5 → 9 → 12 |
| 2、1 | 1 | 0 | 跳到 `L2`，累加 1 | 12 → 13 → 14 |
| 0 | 0 | 本轮未计算 | 跳到 `L1`，执行 `write sum` | 输出 14 |

只统计成功执行的非标签指令。初始化和读入共 2 步，真分支的三轮每轮 10 步，假分支的两轮每轮 9 步（少执行一次 `goto L3`），最后一次判断和输出共 3 步。因此总步数为 `2 + 3 × 10 + 2 × 9 + 3 = 53`。

### 输出文件与错误处理

Token 和 AST 文件通过公共函数 `load_json` 读取。若 JSON 嵌套过深触发 `RecursionError`，`common.serialize` 改用显式栈跟踪尚未结束的对象和数组，字段名和标量仍由标准库解码。IRGen 校验时，栈中每层记录当前节点和子节点迭代器，保证按原顺序报告首个错误。若子节点指回当前路径上的祖先，校验会报告循环引用。

独立运行 IRGen 时，`ir.txt` 每行保存一条未经优化的三地址指令。若增加优化，保留这份原始结果供联调。启用 `--exec` 后，`run.txt` 记录输入、输出、用户变量和步数。除零、输入不足、读取未初始化变量或执行步数超限时，`RunResult.error` 保存错误记录，运行报告保留出错前的结果并追加 `# error`。

独立 IRGen 在 `.irgen_manifest.json` 中记录本次生成的文件名和 SHA-256 校验值。重跑前先检查输入路径，再清理清单中内容未变的旧产物。若要写入的位置已有未经登记或被手动修改的文件，入口会拒绝覆盖，可用 `--out` 指定其他目录。该清单只管理 `ir.txt` 和 `run.txt`。

在仓库根目录用 PowerShell 运行以下命令，可用[预置 AST](../tests/ir_test/fixtures/basic/ast.json) 单独验证上述执行过程。全流程联调见[接口契约第 8 节](interface_contract.md#独立运行)。

```powershell
$env:PYTHONPATH = "src"
python -m irgen run --ast tests/ir_test/fixtures/basic/ast.json --exec --stdin tests/mini_c_demo/basic.in --out output/ir-basic
Get-Content output/ir-basic/ir.txt
Get-Content output/ir-basic/run.txt
python -m unittest discover -s tests/ir_test -v
```

## 验收用例

以下用例对应词法、语法、中间代码和契约测试。[demo 样例](../tests/contract/fixtures/demo/) 的文件给出预期值，禁止用待测程序的当次输出覆盖它们。

| 编号 | 输入或操作 | 预期结果 |
| --- | --- | --- |
| C1 | 空源码、`x\r\n`、尾部 Tab | EOF 唯一且在末尾，位置分别从空输入、逻辑换行与字符列数推导 |
| C2 | `int intx 007 == = ,` 以及可空规则 | 关键字与标识符正确区分，数字保留前导零，逗号可识别。可空规则构造失败 |
| C3 | demo 源码与 JSON 往返 | 对比 Token 数组和完整 AST，`walk` 访问的节点数等于 DOT 节点数 |
| C4 | `write(x + y * z);`、`write(a < b < c);` | 乘法位于加法右子树，连续比较在第二个 `<` 报错 |
| C5 | 用户变量 `t0`、`u_t0`、`L0` 与嵌套控制流 | 用户变量保持原名，临时变量与标签定义唯一，跳转目标均有效 |
| C6 | [basic.minic](../tests/mini_c_demo/basic.minic) 与 [basic.in](../tests/mini_c_demo/basic.in) | 覆盖声明、赋值、分支、循环及输入输出。执行扩展按 [basic.out](../tests/mini_c_demo/basic.out) 检查 |
| C7 | `@`、`int x`、`int x,y;`、损坏的 JSON | 依次为词法错误、EOF 处语法错误、逗号处语法错误、输入格式错误。退出码为 1、1、1、2 |
| C8 | 生成器报告 | 对比最小化前后扫描结果，检查 DFA 标志、ACTION/GOTO、唯一的悬空 else 冲突 |
| C9 | 连续运行同一实例、独立运行各阶段 | 编号重置，内存传递与 JSON 传递结果一致，编译失败后同目录没有未修改且已登记的旧下游产物 |
| C10 | 解释扩展执行 demo，预算 49 与 48 | 前者成功输出 10，后者在最后一条 `write` 前超限 |

在项目根目录分目录运行测试，避免根目录自动发现漏掉子目录中的用例。

```powershell
python -m unittest discover -s tests/lex_test
python -m unittest discover -s tests/parse_test
python -m unittest discover -s tests/ir_test
python -m unittest discover -s tests/contract
```

答辩可用 `nested.minic` 展示嵌套控制流和悬空 `else`，用 `error_lex.minic`、`error_parse.minic` 展示错误定位。

## 团队协作

| 角色 | 维护范围 |
| --- | --- |
| 整合 | `src/common/`、`run_all.py`、接口契约、契约测试、AST 可视化 |
| 词法 | `src/lexer/`、`rules/lex_rules.txt`、词法测试 |
| 语法 | `src/parser/`、`rules/grammar.txt`、语法测试 |
| 中间代码 | `src/irgen/`、IR 测试、示例程序 |

跨阶段改动在 PR 中写清受影响的调用方和测试结果。各成员同步记录算法选择、测试与评审过程，共同准备设计文档和答辩材料。
