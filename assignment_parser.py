# -*- coding: utf-8 -*-
"""
C 赋值语句语法分析 + 中间代码（四元式）生成

方法：LR(1) 自底向上语法分析法（替换原递归下降）
文法（简化，左递归形式，便于 LR 分析）：
  S' → S
  S  → V = E ;
  V  → id
  E  → E + T | E - T | T
  T  → T * F | T / F | F
  F  → ( E ) | id | num

模块：
- 词法分析接口：复用 c_lexer.Lexer，封装为带位置信息的 TokenEx
- 语法分析器：Parser（LR(1)），输出移进/归约日志
- 语义动作：newtemp()/emit() 生成四元式 (op, arg1, arg2, result)
- 错误处理：SyntaxErrorEx（类型、消息、行列、索引）

测试用例包含：
- 正确：a = 3 + 5;，b = (c * d) / 2;
- 错误：a = 3 + ;，x = y z;
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict, Set, Iterable

from c_lexer import Lexer as CLexer, TOKEN_IDENTIFIER, TOKEN_CONSTANT, TOKEN_OPERATOR, TOKEN_DELIMITER, TOKEN_ERROR

# ============================
# 错误处理模块
# ============================

@dataclass
class SyntaxErrorEx(Exception):
    kind: str
    message: str
    line: int
    col: int
    index: int

    def __str__(self) -> str:
        return f"Error[{self.kind}] at {self.line}:{self.col} - {self.message}"

# ============================
# 词法接口适配（加入位置信息）
# ============================

@dataclass
class TokenEx:
    type: str
    value: str
    line: int
    col: int
    start: int
    end: int

class LexWrapper:
    """基于实验一 c_lexer 的词法分析器，补充位置信息。
    思路：先用 c_lexer 得到 Token 序列，再在原文本中顺序匹配词素，
    期间手动跳过空白和注释（它们在 c_lexer 中属于 IGNORE，不会出现在 Token 列表）。
    """
    def __init__(self) -> None:
        self.base = CLexer()

    def _skip_ignores(self, text: str, i: int) -> Tuple[int, int, int]:
        # 返回新 (i,line,col)
        n = len(text)
        line, col = self._line, self._col
        while i < n:
            ch = text[i]
            # 空白
            if ch in (' ', '\t', '\r', '\n'):
                if ch == '\n':
                    line += 1
                    col = 1
                else:
                    col += 1
                i += 1
                continue
            # 注释：//...
            if ch == '/' and i + 1 < n and text[i+1] == '/':
                i += 2; col += 2
                while i < n and text[i] != '\n':
                    i += 1; col += 1
                # 吃掉换行
                if i < n and text[i] == '\n':
                    i += 1; line += 1; col = 1
                continue
            # 注释：/* ... */
            if ch == '/' and i + 1 < n and text[i+1] == '*':
                i += 2; col += 2
                while i + 1 < n and not (text[i] == '*' and text[i+1] == '/'):
                    if text[i] == '\n':
                        line += 1; col = 1; i += 1
                    else:
                        i += 1; col += 1
                if i + 1 < n:  # 吃掉 */
                    i += 2; col += 2
                continue
            break
        return i, line, col

    def lex_with_positions(self, text: str) -> List[TokenEx]:
        base_tokens = self.base.tokenize(text)
        tokens: List[TokenEx] = []
        i = 0
        self._line, self._col = 1, 1
        n = len(text)

        for bt in base_tokens:
            # 跳过 IGNORE 内容（空白/注释）
            i, self._line, self._col = self._skip_ignores(text, i)
            # 在当前位置匹配词素
            val = bt.value
            # 断言匹配（若不匹配则尝试前进搜索，最终仍以当前位置为准）
            if not text.startswith(val, i):
                # 极端情况下退化搜索（应当很少发生）
                find_pos = text.find(val, i)
                if find_pos == -1:
                    # 无法定位，回退为当前位置
                    find_pos = i
                # 更新中间跳过部分的行列
                while i < find_pos:
                    if text[i] == '\n':
                        self._line += 1; self._col = 1
                    else:
                        self._col += 1
                    i += 1
            start = i
            line0, col0 = self._line, self._col
            # 向前推进并更新行列
            for ch in val:
                if ch == '\n':
                    self._line += 1; self._col = 1
                else:
                    self._col += 1
            i += len(val)
            end = i
            tokens.append(TokenEx(bt.type, bt.value, line0, col0, start, end))
        # 最后一次 skip，保证结尾一致
        return tokens

# ============================
# 中间代码（四元式）
# ============================

@dataclass
class Quad:
    op: str
    arg1: Optional[str]
    arg2: Optional[str]
    res: Optional[str]

class ICode:
    def __init__(self) -> None:
        self.quads: List[Quad] = []
        self.tmp_id = 1
    def newtemp(self) -> str:
        t = f"t{self.tmp_id}"
        self.tmp_id += 1
        return t
    def emit(self, op: str, arg1: Optional[str], arg2: Optional[str], res: Optional[str]) -> str:
        self.quads.append(Quad(op, arg1, arg2, res))
        return res if res is not None else ""

# ============================
# LR(1) 语法分析器
# ============================

@dataclass(frozen=True)
class Item:
    prod: int   # 产生式编号
    dot: int    # 点位置
    la: str     # 展望符（终结符）

@dataclass
class StackVal:
    sym: str                     # 符号名（终结符/非终结符）
    place: Optional[str] = None  # 语义属性：存放地址/临时变量名/常量
    tok: Optional[TokenEx] = None

class Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.lexer = LexWrapper()
        self.tokens: List[TokenEx] = self.lexer.lex_with_positions(text)
        # 若词法阶段存在 ERROR token，优先报错
        for t in self.tokens:
            if t.type == TOKEN_ERROR:
                raise SyntaxErrorEx("LexError", f"非法词素: {t.value}", t.line, t.col, t.start)
        self.log: List[str] = []
        self.ic = ICode()

        # 构造文法
        self.terminals: List[str] = ['id', 'num', '=', ';', '+', '-', '*', '/', '(', ')', '$']
        self.nonterminals: List[str] = ["S'", 'S', 'V', 'E', 'T', 'F']
        # 产生式列表（编号从 0 开始）
        # 0: S' → S
        # 1: S  → V = E ;
        # 2: V  → id
        # 3: E  → E + T
        # 4: E  → E - T
        # 5: E  → T
        # 6: T  → T * F
        # 7: T  → T / F
        # 8: T  → F
        # 9: F  → ( E )
        # 10: F → id
        # 11: F → num
        self.productions: List[Tuple[str, List[str]]] = [
            ("S'", ['S']),
            ('S', ['V', '=', 'E', ';']),
            ('V', ['id']),
            ('E', ['E', '+', 'T']),
            ('E', ['E', '-', 'T']),
            ('E', ['T']),
            ('T', ['T', '*', 'F']),
            ('T', ['T', '/', 'F']),
            ('T', ['F']),
            ('F', ['(', 'E', ')']),
            ('F', ['id']),
            ('F', ['num']),
        ]
        # FIRST 集
        self.FIRST: Dict[str, Set[str]] = {}
        self._build_first_sets()
        # LR(1) 项目集族 + ACTION/GOTO 表
        self.states: List[Set[Item]] = []
        self.goto_cache: Dict[Tuple[int, str], Set[Item]] = {}
        self.ACTION: Dict[Tuple[int, str], Tuple[str, Optional[int]]] = {}
        self.GOTO: Dict[Tuple[int, str], int] = {}
        self._build_lr1_tables()

    # ---- FIRST 集 ----
    def _is_terminal(self, X: str) -> bool:
        return X in self.terminals

    def _build_first_sets(self) -> None:
        self.FIRST = {t: {t} for t in self.terminals}
        for nt in self.nonterminals:
            self.FIRST.setdefault(nt, set())
        changed = True
        while changed:
            changed = False
            for head, body in self.productions:
                first_head = self.FIRST[head]
                before = len(first_head)
                # 计算 FIRST(body)
                first_body: Set[str] = set()
                if not body:
                    # epsilon（本语法未用到）
                    pass
                else:
                    nullable_prefix = True
                    for Y in body:
                        first_body.update(x for x in self.FIRST[Y] if x != 'ε')
                        # 本文法无 ε，直接退出
                        nullable_prefix = False
                        break
                    if nullable_prefix:
                        first_body.add('ε')
                first_head.update(first_body)
                if len(first_head) != before:
                    changed = True

    def _first_seq_with_la(self, seq: List[str], la: str) -> Set[str]:
        # 计算 FIRST(seq + [la])，返回终结符集合
        result: Set[str] = set()
        if not seq:
            result.add(la)
            return result
        for Y in seq:
            result.update(x for x in self.FIRST[Y] if x != 'ε')
            # 本文法无 ε，直接终止
            return result
        # 若全是可空，则加入 la（不会发生）
        result.add(la)
        return result

    # ---- LR(1) 构造 ----
    def _closure(self, I: Set[Item]) -> Set[Item]:
        C = set(I)
        changed = True
        while changed:
            changed = False
            add_list: List[Item] = []
            for it in list(C):
                head, body = self.productions[it.prod]
                if it.dot < len(body):
                    B = body[it.dot]
                    if not self._is_terminal(B):
                        beta = body[it.dot + 1:]
                        looks = self._first_seq_with_la(beta, it.la)
                        for j, (h2, b2) in enumerate(self.productions):
                            if h2 == B:
                                for a in looks:
                                    new_item = Item(j, 0, a)
                                    if new_item not in C and new_item not in add_list:
                                        add_list.append(new_item)
            if add_list:
                C.update(add_list)
                changed = True
        return C

    def _goto(self, I: Set[Item], X: str) -> Set[Item]:
        J: Set[Item] = set()
        for it in I:
            head, body = self.productions[it.prod]
            if it.dot < len(body) and body[it.dot] == X:
                J.add(Item(it.prod, it.dot + 1, it.la))
        if not J:
            return set()
        return self._closure(J)

    def _build_lr1_tables(self) -> None:
        # 初始项：S' → . S, $，记作 I0
        I0 = self._closure({Item(0, 0, '$')})
        self.states = [I0]
        state_map: Dict[frozenset, int] = {frozenset(I0): 0}
        worklist: List[int] = [0]

        while worklist:
            i = worklist.pop()
            I = self.states[i]
            symbols = set()
            # 可能的转移符号
            for it in I:
                head, body = self.productions[it.prod]
                if it.dot < len(body):
                    symbols.add(body[it.dot])
            for X in symbols:
                J = self._goto(I, X)
                if not J:
                    continue
                fJ = frozenset(J)
                if fJ not in state_map:
                    idx = len(self.states)
                    self.states.append(J)
                    state_map[fJ] = idx
                    worklist.append(idx)
                else:
                    idx = state_map[fJ]
                if self._is_terminal(X):
                    self.ACTION[(i, X)] = ('shift', idx)
                else:
                    self.GOTO[(i, X)] = idx

        # 归约/接收
        for i, I in enumerate(self.states):
            for it in I:
                head, body = self.productions[it.prod]
                if it.dot == len(body):
                    if it.prod == 0:  # S' → S . , $
                        self.ACTION[(i, '$')] = ('accept', None)
                    else:
                        # reduce by production it.prod on lookahead it.la
                        key = (i, it.la)
                        # 检测冲突（理论上该文法 LR(1) 无冲突）
                        if key in self.ACTION:
                            # 保留现有并忽略（或可抛出）
                            pass
                        self.ACTION[key] = ('reduce', it.prod)

        self.log.append(f"LR(1) 构造完成：状态数 {len(self.states)}")

    # ---- 词法 token 到文法终结符映射 ----
    @dataclass
    class _TokSym:
        sym: str
        tok: Optional[TokenEx]
        lexeme: Optional[str] = None

    def _map_token(self, t: TokenEx) -> _TokSym:
        if t.type == TOKEN_IDENTIFIER:
            return Parser._TokSym('id', t, t.value)
        if t.type == TOKEN_CONSTANT:
            if self._is_numeric_constant(t.value):
                return Parser._TokSym('num', t, t.value)
            # 常量但非数值，提前报错
            raise SyntaxErrorEx('InvalidConstant', f"此处需要数值常量，遇到 '{t.value}'", t.line, t.col, t.start)
        # 运算符/分隔符按字面值
        val = t.value
        if val in ['=', ';', '+', '-', '*', '/', '(', ')']:
            return Parser._TokSym(val, t, val)
        # 其它统一本语法不接受
        raise SyntaxErrorEx('UnexpectedToken', f"不期望的符号 '{t.value}'", t.line, t.col, t.start)

    # ---- 语义动作（基于规约） ----
    def _reduce_action(self, prod_id: int, rhs: List[StackVal]) -> StackVal:
        head, body = self.productions[prod_id]
        # 按产生式进行语义处理
        if prod_id == 1:  # S → V = E ;
            v = rhs[0].place
            e = rhs[2].place
            self.ic.emit('=', e, None, v)
            self.log.append(f"生成赋值四元式: (=, {e}, _, {v})")
            return StackVal('S')
        if prod_id == 2:  # V → id
            return StackVal('V', place=rhs[0].place, tok=rhs[0].tok)
        if prod_id == 3:  # E → E + T
            t = self.ic.newtemp()
            self.ic.emit('+', rhs[0].place, rhs[2].place, t)
            self.log.append(f"生成四元式: (+, {rhs[0].place}, {rhs[2].place}, {t})")
            return StackVal('E', place=t)
        if prod_id == 4:  # E → E - T
            t = self.ic.newtemp()
            self.ic.emit('-', rhs[0].place, rhs[2].place, t)
            self.log.append(f"生成四元式: (-, {rhs[0].place}, {rhs[2].place}, {t})")
            return StackVal('E', place=t)
        if prod_id == 5:  # E → T
            return StackVal('E', place=rhs[0].place)
        if prod_id == 6:  # T → T * F
            t = self.ic.newtemp()
            self.ic.emit('*', rhs[0].place, rhs[2].place, t)
            self.log.append(f"生成四元式: (*, {rhs[0].place}, {rhs[2].place}, {t})")
            return StackVal('T', place=t)
        if prod_id == 7:  # T → T / F
            t = self.ic.newtemp()
            self.ic.emit('/', rhs[0].place, rhs[2].place, t)
            self.log.append(f"生成四元式: (/, {rhs[0].place}, {rhs[2].place}, {t})")
            return StackVal('T', place=t)
        if prod_id == 8:  # T → F
            return StackVal('T', place=rhs[0].place)
        if prod_id == 9:  # F → ( E )
            return StackVal('F', place=rhs[1].place)
        if prod_id == 10:  # F → id
            return StackVal('F', place=rhs[0].place, tok=rhs[0].tok)
        if prod_id == 11:  # F → num
            return StackVal('F', place=rhs[0].place, tok=rhs[0].tok)
        # 0: S' → S
        return StackVal("S'", place=None)

    # ---- 解析 ----
    def parse_S(self) -> Tuple[bool, List[Quad]]:
        # 将词法 token 映射为终结符序列，并在末尾追加 $
        input_syms: List[Parser._TokSym] = []
        for t in self.tokens:
            input_syms.append(self._map_token(t))
        input_syms.append(Parser._TokSym('$', None, '$'))

        state_stack: List[int] = [0]
        val_stack: List[StackVal] = []
        ip = 0

        while True:
            s = state_stack[-1]
            cur = input_syms[ip]
            act = self.ACTION.get((s, cur.sym))
            # 日志：状态与动作查询
            # self.log.append(f"[查询] 状态 {s}, look '{cur.sym}' -> {act}")
            if act is None:
                # 语法错误：报告期望集合
                expected = sorted({sym for (st, sym), a in self.ACTION.items() if st == s})
                if cur.sym == '$':
                    raise SyntaxErrorEx('UnexpectedEOF', f"期望 {expected}，但到达输入末尾", self._last_line(), self._last_col(), len(self.text))
                else:
                    tok = cur.tok
                    assert tok is not None
                    raise SyntaxErrorEx('UnexpectedToken', f"期望 {expected}，却遇到 '{tok.value}'", tok.line, tok.col, tok.start)

            kind, val = act
            if kind == 'shift':
                j = int(val) if val is not None else -1
                # 语义值（仅对 id/num 有 place）
                place = cur.lexeme if cur.sym in ('id', 'num') else None
                val_stack.append(StackVal(cur.sym, place=place, tok=cur.tok))
                state_stack.append(j)
                # 日志
                if cur.tok is not None:
                    self.log.append(f"移进: 读入 '{cur.tok.value}'，状态 {s} -> {j}")
                else:
                    self.log.append(f"移进: 读入 '$'，状态 {s} -> {j}")
                ip += 1
                continue
            if kind == 'reduce':
                pid = int(val) if val is not None else -1
                head, body = self.productions[pid]
                k = len(body)
                rhs_vals = val_stack[-k:] if k > 0 else []
                # 弹出
                for _ in range(k):
                    val_stack.pop()
                    state_stack.pop()
                s2 = state_stack[-1]
                # 语义动作
                new_sv = self._reduce_action(pid, rhs_vals)
                val_stack.append(new_sv)
                # 转移
                goto_state = self.GOTO.get((s2, head))
                if goto_state is None:
                    # 构造时不应发生
                    # 作为健壮性处理，报错
                    if rhs_vals and rhs_vals[0].tok is not None:
                        tok = rhs_vals[0].tok
                        raise SyntaxErrorEx('InternalError', f"缺失 GOTO({s2}, {head})", tok.line, tok.col, tok.start)
                    else:
                        raise SyntaxErrorEx('InternalError', f"缺失 GOTO({s2}, {head})", self._last_line(), self._last_col(), len(self.text))
                state_stack.append(goto_state)
                # 日志
                self.log.append(f"归约: {head} → {' '.join(body) if body else 'ε'}，转到状态 {goto_state}")
                continue
            if kind == 'accept':
                self.log.append("接受，完成解析")
                return True, self.ic.quads

    def _last_line(self) -> int:
        if self.tokens:
            t = self.tokens[-1]
            return t.line
        return 1
    def _last_col(self) -> int:
        if self.tokens:
            t = self.tokens[-1]
            return t.col + (t.end - t.start)
        return 1

    @staticmethod
    def _is_numeric_constant(val: str) -> bool:
        # 简单判断：字符串/字符字面量排除，其余视为数值（整型/浮点）
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            return False
        return True

# ============================
# 对外接口与测试
# ============================

def parse_assignment(text: str) -> Tuple[List[str], List[Quad]]:
    """解析单条赋值语句，返回 (分析过程日志, 四元式列表)。
    若发生语法错误，将抛出 SyntaxErrorEx。
    """
    parser = Parser(text)
    ok, quads = parser.parse_S()
    return parser.log, quads

# ============ 示例与测试 ============

TESTS_OK = [
    ("a = 3 + 5;", "示例1"),
    ("b = (c * d) / 2;", "示例2"),
]

TESTS_ERR = [
    ("a = 3 + ;", "缺少表达式/操作数"),
    ("x = y z;", "缺少运算符"),
]

def _print_quads(quads: List[Quad]) -> None:
    for q in quads:
        a1 = q.arg1 if q.arg1 is not None else "_"
        a2 = q.arg2 if q.arg2 is not None else "_"
        r = q.res if q.res is not None else "_"
        print(f"({q.op}, {a1}, {a2}, {r})")

if __name__ == "__main__":
    cases = []
    for s, name in TESTS_OK:
        cases.append((s, name, True))
    for s, name in TESTS_ERR:
        cases.append((s, name, False))

    for src, name, should_ok in cases:
        print("\n=== 测试: ", name, "===")
        print("源代码:", src)
        try:
            logs, quads = parse_assignment(src)
            print("-- 语法分析过程 --")
            for line in logs:
                print(line)
            print("-- 四元式 --")
            _print_quads(quads)
            if not should_ok:
                print("[预期失败但通过]")
        except SyntaxErrorEx as e:
            print("-- 语法错误 --")
            print(str(e))
            if should_ok:
                print("[预期通过但失败]")
