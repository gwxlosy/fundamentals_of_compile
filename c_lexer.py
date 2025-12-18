# -*- coding: utf-8 -*-
"""
C 语言词法分析器（Lexer）示例实现

本实现完整体现编译原理中从正则到最小 DFA 的四个阶段：

阶段一：正则表达式 -> NFA（Thompson 构造）
阶段二：NFA -> DFA（子集构造/幂集法）
阶段三：DFA 最小化（移除不可达 + 分割细化）
阶段四：基于最小 DFA 的扫描器（最长匹配，Token 分类与错误处理）

为简化演示，本实现覆盖常见 C 词法单元：
- 关键字（如 int, if, else, while, return, ...）
- 标识符（[A-Za-z_][A-Za-z0-9_]*）
- 常量：整型（十进制/八进制/十六进制，简化）、实型（浮点，简化）、字符常量、字符串常量
- 运算符（包含多字符运算符）
- 界符（括号、花括号、分号、逗号、方括号、点等）
- 同时处理空白与注释（// 与 /* */）为可忽略 Token

注意：此实现力求结构清晰与教学可读性，而非完全覆盖 C 标准所有细节。
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Set, List, Tuple, Optional, FrozenSet

# ============================
# 公共类型与工具
# ============================

ASCII_CHARS: List[str] = [chr(i) for i in range(128)]
ASCII_SET: Set[str] = set(ASCII_CHARS)

# Token 大类
TOKEN_KEYWORD = "KEYWORD"
TOKEN_IDENTIFIER = "IDENTIFIER"
TOKEN_CONSTANT = "CONSTANT"
TOKEN_OPERATOR = "OPERATOR"
TOKEN_DELIMITER = "DELIMITER"
TOKEN_IGNORE = "IGNORE"  # 空白与注释
TOKEN_ERROR = "ERROR"

# 为了在 DFA 状态上标注接受优先级，数值越小优先级越高
PRIORITY_KEYWORD = 10
PRIORITY_IDENTIFIER = 20
PRIORITY_CONSTANT = 30
PRIORITY_OPERATOR = 40
PRIORITY_DELIMITER = 50
PRIORITY_IGNORE = 5   # 忽略类不用于输出，但需要较高优先匹配（用于如注释与/冲突时的选择）

@dataclass(frozen=True)
class AcceptTag:
    token_type: str
    priority: int
    # 可选：细分类（如 INT/FLOAT/CHAR/STRING），用于内部或调试
    subtype: Optional[str] = None

# ============================
# 阶段一：正则 AST 定义与 Thompson 构造 NFA
# ============================

class Regex:
    pass

@dataclass
class Epsilon(Regex):
    pass

@dataclass
class SymSet(Regex):
    chars: FrozenSet[str]

@dataclass
class Concat(Regex):
    parts: List[Regex]

@dataclass
class Alt(Regex):
    options: List[Regex]

@dataclass
class Star(Regex):
    node: Regex

@dataclass
class Plus(Regex):
    node: Regex

@dataclass
class Opt(Regex):
    node: Regex

# NFA 结构
class NFAState:
    __slots__ = ("id", "eps", "trans", "accept")
    def __init__(self, sid: int):
        self.id: int = sid
        self.eps: Set[NFAState] = set()  # epsilon 转移
        # 字符集标签 -> 状态集合；标签是 frozenset[str] 表示可消费的字符集合
        self.trans: Dict[FrozenSet[str], Set[NFAState]] = {}
        self.accept: Optional[AcceptTag] = None

    def add_epsilon(self, st: "NFAState"):
        self.eps.add(st)

    def add_trans(self, chars: FrozenSet[str], st: "NFAState"):
        self.trans.setdefault(chars, set()).add(st)

class NFA:
    def __init__(self):
        self.states: List[NFAState] = []
        self.start: Optional[NFAState] = None

    def new_state(self) -> NFAState:
        st = NFAState(len(self.states))
        self.states.append(st)
        return st

    def set_start(self, st: NFAState):
        self.start = st

# Thompson 构造：将 Regex -> (start, end)
class Thompson:
    def __init__(self, nfa: NFA):
        self.nfa = nfa

    def build(self, r: Regex) -> Tuple[NFAState, NFAState]:
        if isinstance(r, Epsilon):
            s = self.nfa.new_state()
            t = self.nfa.new_state()
            s.add_epsilon(t)
            return s, t
        elif isinstance(r, SymSet):
            s = self.nfa.new_state()
            t = self.nfa.new_state()
            s.add_trans(r.chars, t)
            return s, t
        elif isinstance(r, Concat):
            assert len(r.parts) > 0
            s1, e1 = self.build(r.parts[0])
            cur_start, cur_end = s1, e1
            for sub in r.parts[1:]:
                s2, e2 = self.build(sub)
                cur_end.add_epsilon(s2)
                cur_end = e2
            return s1, cur_end
        elif isinstance(r, Alt):
            s = self.nfa.new_state()
            t = self.nfa.new_state()
            for opt in r.options:
                so, eo = self.build(opt)
                s.add_epsilon(so)
                eo.add_epsilon(t)
            return s, t
        elif isinstance(r, Star):
            s1, e1 = self.build(r.node)
            s = self.nfa.new_state()
            t = self.nfa.new_state()
            s.add_epsilon(t)      # 空串
            s.add_epsilon(s1)     # 进入
            e1.add_epsilon(s1)    # 回环
            e1.add_epsilon(t)     # 结束
            return s, t
        elif isinstance(r, Plus):
            # X+ == X X*
            s1, e1 = self.build(r.node)
            s2, e2 = self.build(Star(r.node))
            e1.add_epsilon(s2)
            return s1, e2
        elif isinstance(r, Opt):
            # X? == (X | ε)
            return self.build(Alt([r.node, Epsilon()]))
        else:
            raise TypeError("Unknown Regex node")

# ============================
# 阶段二：NFA -> DFA（子集构造）
# ============================

@dataclass
class DFAState:
    id: int
    nfa_set: FrozenSet[int]                       # NFA 状态 ID 集合
    trans: Dict[str, int]                         # 输入字符 -> 下一个 DFA 状态 id
    accept: Optional[AcceptTag] = None            # 若为接受态，标注对应 Token 类型与优先级

class DFA:
    def __init__(self):
        self.states: List[DFAState] = []
        self.start: Optional[int] = None

    def add_state(self, nfa_set: FrozenSet[int], accept: Optional[AcceptTag]) -> int:
        sid = len(self.states)
        self.states.append(DFAState(id=sid, nfa_set=nfa_set, trans={}, accept=accept))
        return sid

# 子集构造
class SubsetConstructor:
    def __init__(self, nfa: NFA):
        self.nfa = nfa
        assert nfa.start is not None

    def epsilon_closure(self, states: Set[NFAState]) -> Set[NFAState]:
        stack = list(states)
        closure = set(states)
        while stack:
            st = stack.pop()
            for nx in st.eps:
                if nx not in closure:
                    closure.add(nx)
                    stack.append(nx)
        return closure

    def move(self, states: Set[NFAState], ch: str) -> Set[NFAState]:
        dst: Set[NFAState] = set()
        for st in states:
            for label, to_set in st.trans.items():
                if ch in label:
                    dst.update(to_set)
        return dst

    def nfa_accept_priority(self, states: Set[NFAState]) -> Optional[AcceptTag]:
        # NFA 子集的接受标签取优先级最高者（priority 最小）
        best: Optional[AcceptTag] = None
        for st in states:
            if st.accept is not None:
                tag = st.accept
                if best is None or tag.priority < best.priority:
                    best = tag
        return best

    def build_dfa(self) -> DFA:
        dfa = DFA()
        start_closure = self.epsilon_closure({self.nfa.start})
        start_ids = frozenset(s.id for s in start_closure)
        start_accept = self.nfa_accept_priority(start_closure)
        start_id = dfa.add_state(start_ids, start_accept)
        dfa.start = start_id

        # BFS 构造
        worklist: List[int] = [start_id]
        seen: Dict[FrozenSet[int], int] = {start_ids: start_id}

        while worklist:
            sid = worklist.pop(0)
            dstate = dfa.states[sid]
            cur_nfa_states = {self.nfa.states[i] for i in dstate.nfa_set}

            # 对 ASCII 全集尝试拓展（简化：固定字母表，便于实现与最小化）
            for ch in ASCII_CHARS:
                mv = self.move(cur_nfa_states, ch)
                if not mv:
                    continue
                cl = self.epsilon_closure(mv)
                fids = frozenset(s.id for s in cl)
                if fids in seen:
                    to_id = seen[fids]
                else:
                    acc = self.nfa_accept_priority(cl)
                    to_id = dfa.add_state(fids, acc)
                    seen[fids] = to_id
                    worklist.append(to_id)
                dstate.trans[ch] = to_id
        return dfa

# ============================
# 阶段三：DFA 最小化（移除不可达 + 分割细化）
# ============================

def reachable_dfa_states(dfa: DFA) -> Set[int]:
    assert dfa.start is not None
    vis: Set[int] = set()
    stack = [dfa.start]
    while stack:
        s = stack.pop()
        if s in vis:
            continue
        vis.add(s)
        for _, to in dfa.states[s].trans.items():
            if to not in vis:
                stack.append(to)
    return vis

class DFAMinimizer:
    def __init__(self, dfa: DFA):
        self.dfa = dfa

    def minimize(self) -> DFA:
        # 1) 移除不可达
        reach = reachable_dfa_states(self.dfa)
        old_to_new: Dict[int, int] = {}
        states: List[DFAState] = []
        for oid, st in enumerate(self.dfa.states):
            if oid in reach:
                old_to_new[oid] = len(states)
                states.append(st)
        # 重建临时 DFA 结构用于分割
        tmp = DFA()
        for _ in states:
            tmp.add_state(frozenset(), None)
        tmp.start = old_to_new.get(self.dfa.start) if self.dfa.start is not None else None
        for oid, st in enumerate(states):
            old_id = list(old_to_new.keys())[list(old_to_new.values()).index(oid)]
            src = tmp.states[oid]
            src.nfa_set = self.dfa.states[old_id].nfa_set
            src.accept = self.dfa.states[old_id].accept
            for ch, to in self.dfa.states[old_id].trans.items():
                if to in old_to_new:
                    src.trans[ch] = old_to_new[to]
        # 2) 分割细化（简单稳定划分算法）
        groups: List[Set[int]] = []
        # 初始分割：按接受标签分组
        acc_map: Dict[Optional[AcceptTag], Set[int]] = {}
        for i, st in enumerate(tmp.states):
            acc_map.setdefault(st.accept, set()).add(i)
        groups = [set(s) for s in acc_map.values()]

        # 迭代细化直至稳定
        changed = True
        while changed:
            changed = False
            new_groups: List[Set[int]] = []
            for g in groups:
                # 用 (accept_tag, 转移目标组 id 列表) 作为签名分割
                sig_map: Dict[Tuple[Optional[AcceptTag], Tuple[int, ...]], Set[int]] = {}
                for s in g:
                    st = tmp.states[s]
                    # 对每个字符，取目标所属组 id（若无转移，使用 -1）
                    vec: List[int] = []
                    for ch in ASCII_CHARS:
                        to = st.trans.get(ch, -1)
                        to_group = -1
                        if to != -1:
                            for idx, gg in enumerate(groups):
                                if to in gg:
                                    to_group = idx
                                    break
                        vec.append(to_group)
                    sig = (st.accept, tuple(vec))
                    sig_map.setdefault(sig, set()).add(s)
                # 将 sig_map 的每一组加入 new_groups
                for part in sig_map.values():
                    new_groups.append(part)
                if len(sig_map) > 1:
                    changed = True
            groups = new_groups

        # 3) 构造最小化 DFA
        min_dfa = DFA()
        rep_to_min: Dict[int, int] = {}
        for gid, g in enumerate(groups):
            rep = next(iter(g))
            acc = tmp.states[rep].accept
            _ = min_dfa.add_state(tmp.states[rep].nfa_set, acc)
            rep_to_min[rep] = gid
        # 找每个原状态所属组代表 -> 最小状态 id
        state_to_group: Dict[int, int] = {}
        for gid, g in enumerate(groups):
            for s in g:
                state_to_group[s] = gid
        min_dfa.start = state_to_group[tmp.start] if tmp.start is not None else None
        # 转移
        for gid, g in enumerate(groups):
            rep = next(iter(g))
            st = tmp.states[rep]
            for ch, to in st.trans.items():
                min_dfa.states[gid].trans[ch] = state_to_group[to]
        return min_dfa

# ============================
# 阶段四：基于最小 DFA 的扫描器
# ============================

@dataclass
class Token:
    type: str
    value: str

class Lexer:
    def __init__(self):
        # 构建：正则 -> NFA -> DFA -> 最小 DFA
        self.nfa = NFA()
        self.builder = Thompson(self.nfa)
        self._build_token_nfa()                 # 阶段一
        self.dfa = SubsetConstructor(self.nfa).build_dfa()  # 阶段二
        self.min_dfa = DFAMinimizer(self.dfa).minimize()    # 阶段三

    # ---------- 正则构造辅助 ----------
    def eps(self) -> Regex:
        return Epsilon()

    def sym(self, chars: Set[str]) -> Regex:
        # 限定到 ASCII
        return SymSet(frozenset(c for c in chars if c in ASCII_SET))

    def literal(self, s: str) -> Regex:
        parts: List[Regex] = []
        for ch in s:
            if ch not in ASCII_SET:
                raise ValueError(f"非 ASCII 字符字面量: {repr(ch)}")
            parts.append(self.sym({ch}))
        return Concat(parts) if parts else self.eps()

    def concat(self, *nodes: Regex) -> Regex:
        parts: List[Regex] = []
        for n in nodes:
            if isinstance(n, Concat):
                parts.extend(n.parts)
            elif isinstance(n, Epsilon):
                continue
            else:
                parts.append(n)
        return Concat(parts) if parts else self.eps()

    def alt(self, *nodes: Regex) -> Regex:
        opts: List[Regex] = []
        for n in nodes:
            if isinstance(n, Alt):
                opts.extend(n.options)
            else:
                opts.append(n)
        return Alt(opts)

    def star(self, n: Regex) -> Regex:
        return Star(n)

    def plus(self, n: Regex) -> Regex:
        return Plus(n)

    def opt(self, n: Regex) -> Regex:
        return Opt(n)

    # ---------- 字符集快捷 ----------
    def letters(self) -> Set[str]:
        return set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")

    def digits(self) -> Set[str]:
        return set("0123456789")

    def hex_digits(self) -> Set[str]:
        return set("0123456789abcdefABCDEF")

    def underscore(self) -> Set[str]:
        return {"_"}

    def whitespace(self) -> Set[str]:
        return {" ", "\t", "\r", "\n"}

    def any_char(self) -> Set[str]:
        return set(ASCII_SET)

    def any_but(self, excludes: Set[str]) -> Set[str]:
        return set(ASCII_SET - set(excludes))

    # ---------- NFA 构建：为每类 Token 定义正则并合并 ----------
    def _add_token_pattern(self, regex: Regex, tag: AcceptTag):
        s, e = self.builder.build(regex)
        if self.nfa.start is None:
            self.nfa.set_start(self.nfa.new_state())
        # 将总起点 epsilon 到该 token 的起点
        self.nfa.start.add_epsilon(s)
        # 标记接受
        e.accept = tag

    def _build_token_nfa(self):
        # 确保有一个统一的起点
        if self.nfa.start is None:
            self.nfa.set_start(self.nfa.new_state())

        # 关键字列表（可按需增补）
        keywords = [
            "auto","break","case","char","const","continue","default","do","double","else",
            "enum","extern","float","for","goto","if","inline","int","long","register",
            "restrict","return","short","signed","sizeof","static","struct","switch","typedef",
            "union","unsigned","void","volatile","while"
        ]

        # 关键字模式：字面量
        kw_alt = self.alt(*[self.literal(kw) for kw in keywords])
        self._add_token_pattern(kw_alt, AcceptTag(TOKEN_KEYWORD, PRIORITY_KEYWORD))

        # 标识符： [A-Za-z_][A-Za-z0-9_]*
        ident = self.concat(
            self.sym(self.letters() | self.underscore()),
            self.star(self.sym(self.letters() | self.digits() | self.underscore())),
        )
        self._add_token_pattern(ident, AcceptTag(TOKEN_IDENTIFIER, PRIORITY_IDENTIFIER))

        # 整型常量（简化）：
        #  1) 十进制: 0 | [1-9][0-9]*
        dec = self.alt(
            self.literal("0"),
            self.concat(self.sym(set("123456789")), self.star(self.sym(self.digits())))
        )
        #  2) 八进制: 0[0-7]+
        octal = self.concat(self.literal("0"), self.plus(self.sym(set("01234567"))))
        #  3) 十六进制: 0[xX][0-9A-Fa-f]+
        hexa = self.concat(self.literal("0"), self.sym(set("xX")), self.plus(self.sym(self.hex_digits())))
        int_suffix = self.star(self.sym(set("uUlL")))  # 简化的后缀
        int_const = self.concat(self.alt(dec, octal, hexa), int_suffix)
        self._add_token_pattern(int_const, AcceptTag(TOKEN_CONSTANT, PRIORITY_CONSTANT, subtype="INT"))

        # 浮点常量（简化）：
        #  形态1: digits '.' digits? exp? suffix?
        #  形态2: '.' digits exp? suffix?
        #  形态3: digits exp suffix?
        digits = self.plus(self.sym(self.digits()))
        opt_digits = self.opt(self.plus(self.sym(self.digits())))
        dot = self.literal(".")
        ee = self.sym(set("eE"))
        sign = self.opt(self.sym(set("+-")))
        exp = self.concat(ee, sign, self.plus(self.sym(self.digits())))
        float_suffix = self.opt(self.sym(set("fFlL")))
        float1 = self.concat(digits, dot, opt_digits, self.opt(exp), float_suffix)
        float2 = self.concat(dot, self.plus(self.sym(self.digits())), self.opt(exp), float_suffix)
        float3 = self.concat(digits, exp, float_suffix)
        float_const = self.alt(float1, float2, float3)
        self._add_token_pattern(float_const, AcceptTag(TOKEN_CONSTANT, PRIORITY_CONSTANT, subtype="FLOAT"))

        # 字符常量：' (非换行且非'且非反斜杠) | (\\任意) '
        sq = self.literal("'")
        dq = self.literal('"')
        not_bs_sq_nl = self.sym(self.any_but(set(['\\', "'", "\n"])) )
        esc_any = self.concat(self.literal('\\'), self.sym(self.any_char()))
        char_inner = self.alt(not_bs_sq_nl, esc_any)
        char_const = self.concat(sq, char_inner, sq)
        self._add_token_pattern(char_const, AcceptTag(TOKEN_CONSTANT, PRIORITY_CONSTANT, subtype="CHAR"))

        # 字符串常量：" ((非换行且非"且非反斜杠) | (\\任意))* "
        not_bs_dq_nl = self.sym(self.any_but(set(['\\', '"', "\n"])) )
        str_inner = self.star(self.alt(not_bs_dq_nl, esc_any))
        str_const = self.concat(dq, str_inner, dq)
        self._add_token_pattern(str_const, AcceptTag(TOKEN_CONSTANT, PRIORITY_CONSTANT, subtype="STRING"))

        # 空白： [ \t\r\n]+
        ws = self.plus(self.sym(self.whitespace()))
        self._add_token_pattern(ws, AcceptTag(TOKEN_IGNORE, PRIORITY_IGNORE, subtype="WS"))

        # 注释：//[^\n]*  |  /\*([^*]|\*+[^*/])*\*/
        slash = self.literal("/")
        star = self.literal("*")
        line_comment = self.concat(self.literal("//"), self.star(self.sym(self.any_but({"\n"}))))
        not_star = self.sym(self.any_but({"*"}))
        not_star_slash = self.sym(self.any_but({"*", "/"}))
        star_plus = self.plus(self.sym({"*"}))
        block_mid = self.star(self.alt(not_star, self.concat(star_plus, not_star_slash)))
        block_comment = self.concat(self.literal("/*"), block_mid, self.literal("*/"))
        comment = self.alt(line_comment, block_comment)
        self._add_token_pattern(comment, AcceptTag(TOKEN_IGNORE, PRIORITY_IGNORE, subtype="COMMENT"))

        # 运算符（含多字符，按最长匹配自动生效）
        operators = [
            "<<=", ">>=", "++", "--", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<=", ">=",
            "&&", "||", "<<", ">>", "&=", "|=", "^=", "->",
            "+", "-", "*", "/", "%", "<", ">", "=", "!", "~", "&", "|", "^", "?", ":"
        ]
        op_alt = self.alt(*[self.literal(op) for op in operators])
        self._add_token_pattern(op_alt, AcceptTag(TOKEN_OPERATOR, PRIORITY_OPERATOR))

        # 界符
        delimiters = ["(", ")", "{", "}", "[", "]", ";", ",", "."]
        delim_alt = self.alt(*[self.literal(d) for d in delimiters])
        self._add_token_pattern(delim_alt, AcceptTag(TOKEN_DELIMITER, PRIORITY_DELIMITER))

    # ---------- 词法扫描：最长匹配 ----------
    def tokenize(self, text: str) -> List[Token]:
        tokens: List[Token] = []
        i, n = 0, len(text)
        start = self.min_dfa.start
        if start is None:
            return tokens

        while i < n:
            state = start
            j = i
            last_accept_pos: Optional[int] = None
            last_accept_tag: Optional[AcceptTag] = None

            while j < n:
                ch = text[j]
                if ch not in ASCII_SET:
                    break
                st = self.min_dfa.states[state]
                if ch not in st.trans:
                    break
                state = st.trans[ch]
                st2 = self.min_dfa.states[state]
                if st2.accept is not None:
                    last_accept_pos = j + 1
                    last_accept_tag = st2.accept
                j += 1

            if last_accept_pos is not None:
                lexeme = text[i:last_accept_pos]
                if last_accept_tag.token_type == TOKEN_IGNORE:
                    # 忽略并前进
                    i = last_accept_pos
                    continue
                # 归一到五大类：关键字/标识符/常量/运算符/界符
                tok_type = last_accept_tag.token_type
                if tok_type not in {TOKEN_KEYWORD, TOKEN_IDENTIFIER, TOKEN_CONSTANT, TOKEN_OPERATOR, TOKEN_DELIMITER}:
                    tok_type = TOKEN_ERROR
                tokens.append(Token(tok_type, lexeme))
                i = last_accept_pos
            else:
                # 无法识别的字符，报错并跳过
                bad = text[i]
                tokens.append(Token(TOKEN_ERROR, bad))
                i += 1
        return tokens

# ============================
# 简单演示
# ============================

DEMO_CODE = r"""
int main() {
    // 行注释
    int a = 0x1F + 07 - 10; /* 块注释 */
    float x = 3.14e-2;
    char c = '\n';
    const char* s = "Hello, world!";
    if (a >= 10 && x < 1.0) {
        a += 1;
    } else {
        a = a - 1;
    }
    return 0;
}
"""

if __name__ == "__main__":
    lexer = Lexer()
    toks = lexer.tokenize(DEMO_CODE)
    for t in toks:
        print(f"({t.type}, {t.value})")

