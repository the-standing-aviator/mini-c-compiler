"""
文件名：grammar.py
功能：读取原始文法文本，转化为结构话的语法类Grammar
语法规则格式：

    非终结符 ::= 产生式 [| 产生式 ...]
    
规则中符号写法约定：

	"...": 字面量，终结符，按Token.value匹配，例如 "int"、"+"、";"；
	大写标识: 类型，终结符，按Token.type匹配，例如 IDENT、NUMBER、SEMI；
	epsilon / eps及其大写: 空字符；
	其余小写字符：非终结符。

首次出现的产生式左部即为开始符号。
"""

from __future__ import annotations
from dataclasses import dataclass, field

# 正则表达式库
import re
# 文件处理路径库
from pathlib import Path
# 词法分析模块
from common.token import EOF, TOKEN_TYPES, Token
# 异常处理模块
from parser.errors import ParserConfigError


__all__ = [
    "EOF_TERMINAL",			# 结束符定义
    "EPSILON_WORDS",		# 空字符定义
    "Production",			# 单条语法规则类
    "Grammar",				# 语法类
    "parse_grammar",		# 接口函数1：输入字符串解析
    "parse_grammar_file",	# 接口函数2：输入对应路径解析
    "parse_alternative",    # 接口函数3：把产生式右部解析成符号元组
]

# 输入结束标记，作为 FOLLOW集合的成员参与预测分析表，相当于#。
EOF_TERMINAL = EOF
# 空字符
EPSILON_WORDS: frozenset[str] = frozenset({"epsilon", "eps", "EPSILON", "EPS"})
# 类型终结符
_TYPE_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
# 非终结符
_NONTERMINAL_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_']*$")

# 单条产生式：lhs -> rhs，rhs为空元组时表示空字符
@dataclass(frozen=True)
class Production:
    
    index: int
    lhs: str
    rhs: tuple[str, ...]

    @property
    #判空
    def is_empty(self) -> bool:
        return not self.rhs
    #转化为字符串
    def __str__(self) -> str:
        body = " ".join(self.rhs) if self.rhs else "eps"
        return f"{self.lhs} -> {body}"

# 文法类Grammar：本程序输出，包含产生式集合 + 终结符/非终结符划分，其中终结符集合里包含文件结束符
@dataclass
class Grammar:

    productions: list[Production]		#解析后
    start: str							#起始符
    nonterminals: set[str]				#非终结符集合
    terminals: set[str]					#终结符集合

    # 非终结符->对应产生式集合
    _by_lhs: dict[str, list[Production]] = field(
        default_factory=dict, init=False, repr=False
    )
    # token -> 对应终结符
    _by_value: dict[str, str] = field(default_factory=dict, init=False, repr=False)

    #构造函数
    def __post_init__(self) -> None:
        # 初始化非终结符->对应产生式集合映射集
        self._by_lhs = {}
        # 初始化规则列表
        for production in self.productions:
            self._by_lhs.setdefault(production.lhs, []).append(production)
        # 初始化 token -> 对应终结符映射集
        self._by_value = {}
        for symbol in self.terminals:
            if len(symbol) >= 2 and symbol.startswith('"') and symbol.endswith('"'):
                self._by_value[symbol[1:-1]] = symbol	# 去头尾引号


    @property
    # 返回终结符+非终结符并集
    def symbols(self) -> set[str]:
        return self.nonterminals | self.terminals
    # 返回某个非终结符的产生式的列表
    def productions_for(self, nonterminal: str) -> list[Production]:
        return list(self._by_lhs.get(nonterminal, ()))
    # 解析是否为终结符/非终结符
    def is_terminal(self, symbol: str) -> bool:
        return symbol in self.terminals
    def is_nonterminal(self, symbol: str) -> bool:
        return symbol in self.nonterminals


    # 把一个token映射成语法规则里的终结符,无法匹配时返回None
    def match_terminal(self, token: Token) -> str | None:
        # 如果为字面量
        if token.type in self.terminals:
            return token.type
        # 如果为值类型
        if token.value is not None:
            return self._by_value.get(token.value)
        return None

    @staticmethod
    # 打印规则
    def display(symbol: str) -> str:
        "终结符/非终结符去引号"
        if len(symbol) >= 2 and symbol.startswith('"') and symbol.endswith('"'):
            return symbol[1:-1]
        return symbol

    # 按左部非终结符分组生成待打印的产生式字符串
    def format_productions(self) -> str:
        lines: list[str] = []
        for nonterminal in self.nonterminal_order():
            for production in self.productions_for(nonterminal):
                lines.append(f"{production.index:>3}. {production}")
        return "\n".join(lines)
        
    # 按产生式左部首次出现的顺序返回非终结符
    def nonterminal_order(self) -> list[str]:
        seen: list[str] = []
        for production in self.productions:
            if production.lhs not in seen:
                seen.append(production.lhs)
        return seen
    # 将语法规则打包为元组，供消除左递归、提取左公因子时使用。
    def rules(self) -> list[tuple[str, tuple[str, ...]]]:
        return [(p.lhs, p.rhs) for p in self.productions]



# 去掉#之后的注释内容
def _strip_comment(line: str) -> str:
    in_quotes = False
    for index, char in enumerate(line):
        if char == '"':
            in_quotes = not in_quotes
        elif char == "#" and not in_quotes:	# 引号内#不算注释
            return line[:index]
    return line

# 去除产生式右部按空白
def _split_symbols(text: str, *, where: str) -> list[str]:
    symbols: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char.isspace():
            index += 1
            continue
        if char == '"':
            end = text.find('"', index + 1)
            if end == -1:
                raise ParserConfigError(f"{where}  语法规则错误，引号未闭合：{text.strip()!r}")
            symbols.append(text[index : end + 1])
            index = end + 1
            continue
        end = index
        while end < length and not text[end].isspace() and text[end] != '"':
            end += 1
        symbols.append(text[index:end])
        index = end
    return symbols

# 按 | 切分备选式，并把 eps 归一化为空元组。
def _alternatives(symbols: list[str], *, where: str) -> list[tuple[str, ...]]:
    groups: list[list[str]] = [[]]
    for symbol in symbols:
        if symbol == "|":
            groups.append([])
        else:
            groups[-1].append(symbol)

    result: list[tuple[str, ...]] = []
    for group in groups:
        if not group:
            raise ParserConfigError(f"{where} 存在空的备选式（多余的 '|'）")
        epsilon_positions = [i for i, s in enumerate(group) if s in EPSILON_WORDS]
        if epsilon_positions:
            if len(group) > 1:
                raise ParserConfigError(
                    f"{where}  eps 必须单独出现在一个备选式里，实际为 {group}"
                )
            result.append(())
        else:
            result.append(tuple(group))
    return result

# 把产生式右部解析成符号元组
def parse_alternative(text: str) -> tuple[str, ...]:
    stripped = text.strip()
    if not stripped:
        return ()
    return _alternatives(_split_symbols(stripped, where="产生式"), where="产生式")[0]

# 主解析函数：输入文法规则文本，返回Grammar类
def parse_grammar(text: str, *, name: str = "<grammar>") -> Grammar:

    rules: list[tuple[str, tuple[str, ...]]] = []
    start: str | None = None

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = _strip_comment(raw_line).strip()
        if not line:
            continue
        where = f"{name} 第 {lineno} 行"
        if "::=" not in line:
            raise ParserConfigError(f"{where} 缺少 '::='：{line!r}")
        lhs, _, rest = line.partition("::=")
        lhs = lhs.strip()
        if not _NONTERMINAL_NAME.match(lhs) or _TYPE_NAME.match(lhs):
            raise ParserConfigError(
                f"{where} 的左部 {lhs!r} 不是合法的非终结符名"
            )
        if start is None:
            start = lhs
        symbols = _split_symbols(rest, where=where)
        if not symbols:
            raise ParserConfigError(f"{where} 的产生式右部为空，请写 eps")
        rules.extend((lhs, alt) for alt in _alternatives(symbols, where=where))

    if start is None:
        raise ParserConfigError(f"{name} 中没有解析到任何产生式")

    return build_grammar(rules, start=start, name=name)

#将中间数据rules转化为Grammar类
def build_grammar(
    rules: list[tuple[str, tuple[str, ...]]],
    *,
    start: str,
    name: str = "<grammar>",
) -> Grammar:
    nonterminals = {lhs for lhs, _ in rules}
    terminals: set[str] = set()
    quoted: set[str] = set()

    for lhs, rhs in rules:
        for symbol in rhs:
            if symbol.startswith('"'):
                terminals.add(symbol)
                quoted.add(symbol[1:-1])
            elif _TYPE_NAME.match(symbol):
                if symbol not in TOKEN_TYPES:
                    raise ParserConfigError(
                        f"{name}：{lhs} 的产生式中出现未知的 token 类型 {symbol!r}；"
                    )
                terminals.add(symbol)
            elif symbol in EPSILON_WORDS:
                raise ParserConfigError(
                    f"{name}：{lhs} 的产生式中eps必须单独出现在一个备选式里"
                )
            elif symbol in nonterminals or _NONTERMINAL_NAME.match(symbol):
                if symbol not in nonterminals:
                    raise ParserConfigError(
                        f"{name}：{lhs} 的产生式引用了未定义的非终结符 {symbol!r}"
                    )
            else:
                raise ParserConfigError(
                    f"{name}：{lhs} 的产生式中出现非法符号 {symbol!r}"
                )

    if start not in nonterminals:
        raise ParserConfigError(f"{name}：开始符号 {start!r} 没有产生式")

    known_types = terminals & TOKEN_TYPES
    clash = quoted & known_types
    if clash:
        raise ParserConfigError(
            f"{name}：{sorted(clash)} 同时以字面量和 Token 类型两种形式出现"
        )

    terminals.add(EOF_TERMINAL)

    productions = [
        Production(index=index, lhs=lhs, rhs=rhs)
        for index, (lhs, rhs) in enumerate(rules)
    ]
    return Grammar(
        productions=productions,
        start=start,
        nonterminals=nonterminals,
        terminals=terminals,
    )

# 跟据文件路径查找并解析语法规则
def parse_grammar_file(path: str | Path) -> Grammar:
    grammar_path = Path(path)
    if not grammar_path.is_file():
        raise ParserConfigError(f"未找到文法文件：{grammar_path}")
    return parse_grammar(
        grammar_path.read_text(encoding="utf-8"), name=str(grammar_path)
    )
