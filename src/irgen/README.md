# Mini-C 中间代码生成与解释执行

本模块按[接口契约 §6–§9](../../docs/interface_contract.md)处理 AST，输出未优化的三地址代码。
当前可直接使用测试目录中的 AST JSON，独立于词法和语法分析器运行。需要 Python 3.10+，无第三方依赖。

## 运行样例

在仓库根目录打开 PowerShell，先设置导入路径。在 Bash 中可改用 `export PYTHONPATH=src`。

```powershell
$env:PYTHONPATH = "src"
python -m irgen run --ast tests/contract/fixtures/demo/ast.json --exec
python -m irgen run --ast tests/ir_test/fixtures/basic/ast.json --exec --stdin tests/mini_c_demo/basic.in
python -m unittest discover -s tests/ir_test -v
```

| 样例 | 如何检查结果 |
| --- | --- |
| demo | `output/demo/ir.txt` 与[预期指令](../../tests/contract/fixtures/demo/ir.txt)一致。`run.txt` 输出 10，共 49 步 |
| basic | [测试 AST](../../tests/ir_test/fixtures/basic/ast.json) 按 [basic.minic](../../tests/mini_c_demo/basic.minic) 手工构造。输入 5，`output/basic/run.txt` 输出 14，结束时 `sum=14`、`x=0` |

省略 `--exec` 时仅生成 `ir.txt`。`--out DIR` 指定独立的输出目录，避免指向测试数据目录。
`--stdin FILE` 需配合 `--exec`，每行一个十进制整数，可有正负号，空行和 `#` 注释行跳过。
成功退出 0，生成或解释错误退出 1，命令用法、文件或 JSON 结构错误退出 2。运行时出错仍保留已产生的输出、变量和错误信息。

## 跟踪一次循环

对照 [demo 源码](../../tests/contract/fixtures/demo/source.minic) 和 [AST](../../tests/contract/fixtures/demo/ast.json)，可以按以下顺序检查生成和执行过程。

1. `codegen.py` 的 `_stmt` 先生成 `x = 1`。进入 `While` 时预留循环头 `L0` 和出口 `L1`，再生成条件与循环体。
2. `_expr` 先处理左、右子树，最后分配临时变量。条件 `x < 10` 使用 `%t0`，循环体 `x + 1` 使用 `%t1`。循环回跳到比较指令之前，确保能读到更新后的 `x`。
3. `interp.py` 将标签映射到下一条指令。标签不计步，跳转计步。初始化 1 步，九轮循环各 5 步，最后一次判断 2 步，输出 1 步。将 `max_steps` 设为 48 时，最后的 `write` 不会执行。

## 对接共享模块

`generate(ast)` 与 `IRGenerator().generate(ast)` 均接受解析后的字典或提供 `to_dict()` 的 Program 对象。
`irgen.interp.execute(code, stdin_values, max_steps)` 接收内存中的四元式列表，返回 `RunResult`。调用方检查 `error` 字段。

当前分支的 `common` 只包含 Token。`ast_input.py` 暂时负责检查节点结构，`model.py` 集中定义本地四元式与诊断类型。
等共享层实现后，应对齐类型导入和序列化入口，确保整合入口能直接捕获共享异常类，并重新运行上述测试。
