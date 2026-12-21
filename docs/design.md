# Mini-C 生成器设计与验收

[接口契约](interface_contract.md)规定各阶段交换的数据和错误行为。本页记录规则输入格式、算法选择、生成器报告与联调方法。以下为设计目标，实际进度见 [README](../README.md)。

## 词法规则

`rules/lex_rules.txt` 每行写 `类型 模式 [优先级]`。类型取自契约 §4，优先级为十进制整数，默认 0。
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

不支持 `{n,m}`、锚点、反向引用；需要定长重复时手写或用 `?` 组合。

### 从模式生成扫描器

1. 用 Thompson 算法构造 NFA，保留接受状态对应的类型、规则行和优先级。空白由扫描器统一跳过，`EOF` 由扫描器追加，二者都不能作为文件规则。拒绝 `[0-9]*` 等可空模式，保证每次匹配都前进。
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
- `lexer run` 写 `tokens.json` 时同时写 `.lexer_manifest.json` 记录文件哈希；失败时只删除清单哈希仍匹配的旧 `tokens.json`，用户自行创建或修改过的同名文件保留。输出路径与源文件或规则文件相同时退出 2，不写入。`gen` 写报告前也检查与规则文件的路径冲突。
- 词法测试位于 `tests/lex_test/`，覆盖正则解析、规则校验、自动机构造、扫描、报告和独立入口；阶段接口测试位于 `tests/contract/test_lexer_contract.py`。

## 语法规则

`rules/grammar.txt` 按任务书附录顺序录入全部 37 条产生式。每行一条，编号由出现顺序决定，从 1 开始。
两种箭头 `->` 和 `::=` 等价。右部符号用空白分隔，空右部、`ε` 和 `epsilon` 均表示空产生式。
`#` 开始行尾注释，空行忽略。标题、原编号和 `/* ... */` 说明需删除或改成 `#` 注释。
第一条有效行可为 `%start S`，默认开始符号取第一条产生式左部。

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
    "0": {"int": {"action": "shift", "to": 5}, "$": {"action": "reduce", "prod": 4}},
    "1": {"$": {"action": "accept"}},
    "2": {"$": {"action": "reduce", "prod": 1}},
    "71": {"else": {"action": "shift", "to": 75}}
  },
  "goto": {"0": {"S": 1, "Program": 2, "StatementList": 3}},
  "conflicts": [{"state": 71, "symbol": "else", "kind": "shift/reduce", "prod": 16, "resolved": "shift"}]
}
```

表的行键是状态号的十进制字符串，目标状态和产生式编号是整数。缺少 ACTION 表项表示语法错误。空产生式的右部是空数组。冲突报告保留状态、符号、候选动作及决议。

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

## 控制流模板

`gen_expr` 产生必要的指令并返回操作数，`gen_stmt` 追加语句指令。下列尖括号内容表示按需展开的子树，标签代号在生成时替换为 `L0`、`L1` 等。

```text
if-else                      while
<求条件得到 c>                LB:
ifFalse c goto LE            <求条件得到 c>
<then 分支>                   ifFalse c goto LE
goto LEnd                    <循环体>
LE:                          goto LB
<else 分支>                   LE:
LEnd:
```

没有 `else` 时，省略 `goto LEnd`、else 分支和 `LEnd:`，保留 `LE:`。
循环头在条件求值之前，确保每次回跳都重新计算条件。`write` 可直接输出变量、常量或已有临时变量。若增加优化，保留未优化的 `ir.txt` 供联调。

## 验收用例

以下是待实现的检查项。[demo 样例](../tests/contract/fixtures/demo/) 的文件给出预期值，禁止用待测程序的当次输出覆盖它们。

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
| C9 | 连续运行同一实例、独立运行各阶段 | 编号重置，内存传递与 JSON 传递结果一致，失败后无旧的下游产物 |
| C10 | 解释扩展执行 demo，预算 49 与 48 | 前者成功输出 10，后者在最后一条 `write` 前超限 |

答辩另准备 `nested.minic`（嵌套 if、while 和悬空 else）、`error_lex.minic`、`error_parse.minic`，并现场展示生成器、Token、AST 图片和 TAC。解释器可用时附加执行演示。

## 团队协作

| 角色 | 维护范围 |
| --- | --- |
| 整合 | `src/common/`、`run_all.py`、接口契约、契约测试、AST 可视化 |
| 词法 | `src/lexer/`、`rules/lex_rules.txt`、词法测试 |
| 语法 | `src/parser/`、`rules/grammar.txt`、语法测试 |
| 中间代码 | `src/irgen/`、IR 测试、示例程序 |

跨阶段改动在 PR 中写清受影响的调用方和测试结果。各成员同步记录算法选择、测试与评审过程，共同准备设计文档和答辩材料。
