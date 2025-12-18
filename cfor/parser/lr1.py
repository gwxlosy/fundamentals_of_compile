# -*- coding: utf-8 -*-
"""
LR(1) 项目集族与表驱动解析器（与具体语义解耦）。
- 使用给定 Grammar（含产生式、终结符、非终结符，0 号为 S' → ...）
- 构造 ACTION/GOTO 表
- 提供通用表驱动：给定输入符号序列，执行移进/归约/接受；
  规约时回调用户提供的 reduce_hook 以承载语义动作。
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple, Callable

from .grammar import Grammar, Production


@dataclass(frozen=True)
class Item:
    prod: int  # 产生式编号
    dot: int   # 点位置
    la: str    # 展望符（终结符）


class LR1:
    def __init__(self, grammar: Grammar) -> None:
        self.G = grammar
        # 数据
        self.nullable: Set[str] = set()
        self.FIRST: Dict[str, Set[str]] = {}
        self.productions: List[Tuple[str, List[str]]] = [(p.head, p.body) for p in self.G.productions]
        self.terminals: Set[str] = set(self.G.terminals)
        self.nonterminals: Set[str] = set(self.G.nonterminals)

        # LR 表
        self.states: List[Set[Item]] = []
        self.ACTION: Dict[Tuple[int, str], Tuple[str, Optional[int]]] = {}
        self.GOTO: Dict[Tuple[int, str], int] = {}

        # 构造
        self._build_nullable_and_first()
        self._build_lr1_tables()

    # ----------------- FIRST/NULLABLE -----------------
    def _build_nullable_and_first(self) -> None:
        # 初始化
        self.nullable = set()
        self.FIRST = {t: {t} for t in self.terminals}
        for nt in self.nonterminals:
            self.FIRST.setdefault(nt, set())

        # 先算 NULLABLE
        changed = True
        while changed:
            changed = False
            for head, body in self.productions:
                if len(body) == 0:
                    if head not in self.nullable:
                        self.nullable.add(head)
                        changed = True
                    continue
                if all((X in self.nullable) for X in body):
                    if head not in self.nullable:
                        self.nullable.add(head)
                        changed = True

        # FIRST
        changed = True
        while changed:
            changed = False
            for head, body in self.productions:
                before = len(self.FIRST[head])
                if len(body) == 0:
                    # ε -> 记为可空，但 FIRST 不显式放 ε
                    pass
                else:
                    i = 0
                    while True:
                        X = body[i]
                        self.FIRST[head].update(x for x in self.FIRST[X] if x != 'ε')
                        if X not in self.nullable:
                            break
                        i += 1
                        if i >= len(body):
                            # 所有可空 -> FIRST 加 ε（逻辑上），此处无需显式
                            break
                if len(self.FIRST[head]) != before:
                    changed = True

    def _first_seq_with_la(self, seq: List[str], la: str) -> Set[str]:
        # FIRST(seq ∘ [la])
        out: Set[str] = set()
        if not seq:
            out.add(la)
            return out
        for i, X in enumerate(seq):
            out.update(x for x in self.FIRST[X] if x != 'ε')
            if X not in self.nullable:
                return out
        # 全部可空
        out.add(la)
        return out

    # ----------------- 闭包/GOTO -----------------
    def _closure(self, I: Set[Item]) -> Set[Item]:
        C = set(I)
        changed = True
        while changed:
            changed = False
            for it in list(C):
                head, body = self.productions[it.prod]
                if it.dot < len(body):
                    B = body[it.dot]
                    if B in self.nonterminals:
                        beta = body[it.dot + 1:]
                        looks = self._first_seq_with_la(beta, it.la)
                        for j, (h2, b2) in enumerate(self.productions):
                            if h2 == B:
                                for a in looks:
                                    new_item = Item(j, 0, a)
                                    if new_item not in C:
                                        C.add(new_item)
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

    # ----------------- LR(1) 构造表 -----------------
    def _build_lr1_tables(self) -> None:
        I0 = self._closure({Item(0, 0, '$')})
        self.states = [I0]
        state_map: Dict[frozenset, int] = {frozenset(I0): 0}
        work: List[int] = [0]

        # 构造 DFA
        while work:
            i = work.pop()
            I = self.states[i]
            symbols: Set[str] = set()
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
                    work.append(idx)
                else:
                    idx = state_map[fJ]
                if X in self.terminals:
                    self.ACTION[(i, X)] = ('shift', idx)
                else:
                    self.GOTO[(i, X)] = idx

        # 归约与接收
        for i, I in enumerate(self.states):
            for it in I:
                head, body = self.productions[it.prod]
                if it.dot == len(body):
                    if it.prod == 0:
                        # S' → S . , $
                        self.ACTION[(i, '$')] = ('accept', None)
                    else:
                        key = (i, it.la)
                        act = self.ACTION.get(key)
                        if act is not None and act[0] != 'reduce':
                            # 冲突（应当不会发生），保留原动作
                            continue
                        self.ACTION[key] = ('reduce', it.prod)

    # ----------------- 表驱动入口 -----------------
    def parse(self,
              input_symbols: List[str],
              on_shift: Optional[Callable[[str], None]] = None,
              reduce_hook: Optional[Callable[[int, List[object]], object]] = None,
              input_values: Optional[List[object]] = None) -> object:
        """执行 LR(1) 解析。
        - input_symbols: 形如 ['for','(','id', ... , '$']
        - on_shift(sym): 可选，移进时回调（用于日志）
        - reduce_hook(prod_id, rhs_vals) -> lhs_val: 规约时生成语义值（AST等）
        返回值：起始产生式左部的语义值（通常是 AST）
        """
        state_stack: List[int] = [0]
        val_stack: List[object] = []
        ip = 0
        while True:
            s = state_stack[-1]
            a = input_symbols[ip]
            act = self.ACTION.get((s, a))
            if act is None:
                expected = sorted({sym for (st, sym), _ in self.ACTION.items() if st == s})
                raise RuntimeError(f"语法错误：状态 {s} 上遇到 {a}，期望 {expected}")
            kind, param = act
            if kind == 'shift':
                j = int(param) if param is not None else -1
                state_stack.append(j)
                # 终结符的语义值：来自 input_values（若提供），否则用符号名
                val = input_values[ip] if input_values is not None else a
                val_stack.append(val)
                if on_shift:
                    on_shift(a)
                ip += 1
            elif kind == 'reduce':
                pid = int(param) if param is not None else -1
                head, body = self.productions[pid]
                k = len(body)
                rhs_vals = val_stack[-k:] if k > 0 else []
                for _ in range(k):
                    val_stack.pop(); state_stack.pop()
                # 语义规约
                lhs_val: object
                if reduce_hook is not None:
                    lhs_val = reduce_hook(pid, rhs_vals)
                else:
                    lhs_val = head
                # GOTO
                s2 = state_stack[-1]
                g = self.GOTO.get((s2, head))
                if g is None:
                    raise RuntimeError(f"内部错误：缺失 GOTO({s2}, {head})")
                state_stack.append(g)
                val_stack.append(lhs_val)
            else:  # accept
                assert kind == 'accept'
                assert len(val_stack) >= 1
                return val_stack[-1]
