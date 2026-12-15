"""
文件名：transform.py
功能: 接收语法类Grammar，输出文法预处理类TransformResult

处理步骤：消除左递归、提取左公因子

消除左递归：
    采用Paull算法,将
        A  ::= A a | b 
    改写成
        A  ::=  b A'
        A' ::=  a A' | eps
提取左公因子：
    将
        A  ::= a b | a c
    改写成
        A  ::= a A'
        A' ::= b | c
"""

from __future__ import annotations
from dataclasses import dataclass, field

# 异常处理模块
from parser.errors import ParserConfigError
# 文法解析模块
from parser.grammar import Grammar, build_grammar

__all__ = [
    "TransformResult",				# 预处理结果
    "eliminate_left_recursion",		# 消除左递归函数接口
    "extract_left_factors",			# 提取左公因子函数接口
    "transform",					# 预处理函数接口
]

# 文法规则结构数组
Rule = tuple[str, tuple[str, ...]]

# 预处理结果类
@dataclass
class TransformResult:
    # 变换后的文法
    grammar: Grammar
    # 变换日志
    steps: list[str] = field(default_factory=list)

    @property
    # 是否发生变换判断
    def changed(self) -> bool:
        return bool(self.steps)

# 将规则从元组列表转化为字典
def _group(rules: list[Rule]) -> dict[str, list[tuple[str, ...]]]:
    grouped: dict[str, list[tuple[str, ...]]] = {}
    for lhs, rhs in rules:
        grouped.setdefault(lhs, []).append(rhs)
    return grouped

# 生成一个新非终结符名，优先用 base'，其中 base 为基准非终结符名
def _fresh_name(taken: set[str], base: str) -> str:
    candidate = f"{base}'"
    while candidate in taken:
        candidate += "'"
    return candidate

# 核心函数1：消除直接与间接左递归，返回新规则列表与日志
def eliminate_left_recursion(rules: list[Rule]) -> tuple[list[Rule], list[str]]:
    grouped = _group(rules)
    order = list(grouped)
    original = list(order)
    steps: list[str] = []

    for index, current in enumerate(original):
        # 1. 间接左递归消除
        for earlier in original[:index]:
            if not any(rhs and rhs[0] == earlier for rhs in grouped[current]):
                continue
            expanded: list[tuple[str, ...]] = []
            for rhs in grouped[current]:
                if rhs and rhs[0] == earlier:
                    expanded.extend(
                        delta + rhs[1:] for delta in grouped[earlier]
                    )
                else:
                    expanded.append(rhs)
            grouped[current] = expanded
            steps.append(f"展开 {current} 中对 {earlier} 的引用（消除间接左递归）")

        # 2. 直接左递归消除
        recursive = [rhs for rhs in grouped[current] if rhs and rhs[0] == current]
        if not recursive:
            continue
        recursive_done = [rhs for rhs in grouped[current] if not (rhs and rhs[0] == current)]
        if not recursive_done:
            raise ParserConfigError(
                f"{current} 的所有产生式都是左递归的，没有非递归出口，无法改写"
            )
        alphas = [rhs[1:] for rhs in recursive if len(rhs) > 1]
        if not alphas:
            # 消除A ::= A 的空转产生式
            grouped[current] = _dedupe(recursive_done)
            steps.append(f"删除 {current} 的空转左递归产生式 {current} ::= {current}")
            continue

        taken = set(grouped) | {lhs for lhs, _ in rules}
        fresh = _fresh_name(taken, current)
        grouped[current] = _dedupe([beta + (fresh,) for beta in recursive_done])
        grouped[fresh] = _dedupe([alpha + (fresh,) for alpha in alphas] + [()])
        steps.append(
            f"消除 {current} 的直接左递归：引入 {fresh}，改写为 "
            f"{len(grouped[current])} 条 + {len(grouped[fresh])} 条产生式"
        )

    # 先按原顺序输出，再追加新引入的非终结符
    ordered_names = [name for name in original if name in grouped]
    ordered_names += [name for name in grouped if name not in original]
    new_rules = [(name, rhs) for name in ordered_names for rhs in grouped[name]]
    return new_rules, steps

# 核心函数2：提取左公因子，返回新规则列表与日志
def extract_left_factors(rules: list[Rule]) -> tuple[list[Rule], list[str]]:

    steps: list[str] = []
    current = list(rules)

    for _ in range(100):  # 作为扫描次数上限
        grouped = _group(current)
        applied = False

        for lhs, rhs_list in grouped.items():
            # 每轮重新分组，扫描每个非终结符
            by_first: dict[str, list[tuple[str, ...]]] = {}
            for rhs in rhs_list:
                if rhs:
                    by_first.setdefault(rhs[0], []).append(rhs)
            # 同一首符号至少两个产生式，才可能提取左公因子
            for members in by_first.values():
                if len(members) < 2:
                    continue
                prefix = _common_prefix(members)
                if not prefix:
                    continue

                taken = set(grouped) | {lhs}
                fresh = _fresh_name(taken, lhs)
                suffixes = _dedupe([rhs[len(prefix) :] for rhs in members])
                # 完全重复的产生式，不提取
                if len(suffixes) < 2:
                    continue  
                remaining = [rhs for rhs in rhs_list if rhs not in members]
                new_lhs_rules = [prefix + (fresh,)] + remaining
                grouped[lhs] = _dedupe(new_lhs_rules)
                # 在同一次遍历里插入新非终结符放在最后
                grouped[fresh] = suffixes
                steps.append(
                    f"提取 {lhs} 的左公因子 {' '.join(prefix)}，引入 {fresh}"
                )
                applied = True
                break
            if applied:
                break

        if not applied:
            return current, steps
        current = [(name, rhs) for name, rhs_list_ in grouped.items() for rhs in rhs_list_]

    raise ParserConfigError("提取左公因子提取轮数超限")

# 入口函数：先消除左递归，再提取左公因子
def transform(grammar: Grammar) -> TransformResult:
    # 左递归消除
    rules, steps = eliminate_left_recursion(grammar.rules())
    # 左公因子提取
    rules, factor_steps = extract_left_factors(rules)
    # 重建文法
    result = build_grammar(rules, start=grammar.start, name="<transformed>")
    # 把原始终结符补回去，以保证 EOF 等不变
    result.terminals |= grammar.terminals
    return TransformResult(grammar=result, steps=steps + factor_steps)

# 找一组右部的最长公共前缀
def _common_prefix(members: list[tuple[str, ...]]) -> tuple[str, ...]:
    prefix = members[0]
    for member in members[1:]:
        length = 0
        while (
            length < len(prefix)
            and length < len(member)
            and prefix[length] == member[length]
        ):
            length += 1
        prefix = prefix[:length]
        if not prefix:
            break
    return prefix

# 对元组列表去重而不改变顺序
def _dedupe(items: list[tuple[str, ...]]) -> list[tuple[str, ...]]:
    seen: set[tuple[str, ...]] = set()
    result: list[tuple[str, ...]] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result
