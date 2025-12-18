# -*- coding: utf-8 -*-
"""
中间代码（IR）定义：四元式 + 临时/标签生成器 + 序列。
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class Quad:
    op: str
    arg1: Optional[str] = None
    arg2: Optional[str] = None
    res: Optional[str] = None

    def __str__(self) -> str:
        a1 = self.arg1 if self.arg1 is not None else '_'
        a2 = self.arg2 if self.arg2 is not None else '_'
        r = self.res if self.res is not None else '_'
        return f"({self.op}, {a1}, {a2}, {r})"


class IR:
    def __init__(self) -> None:
        self.quads: List[Quad] = []
        self._temp_id = 1
        self._label_id = 1

    # 生成器
    def new_temp(self) -> str:
        t = f"t{self._temp_id}"
        self._temp_id += 1
        return t

    def new_label(self, base: str = 'L') -> str:
        L = f"{base}{self._label_id}"
        self._label_id += 1
        return L

    # 发射
    def emit(self, op: str, a1: Optional[str] = None, a2: Optional[str] = None, r: Optional[str] = None) -> None:
        self.quads.append(Quad(op, a1, a2, r))

    # 常用封装
    def emit_label(self, L: str) -> None:
        self.emit('label', None, None, L)

    def emit_goto(self, L: str) -> None:
        self.emit('goto', None, None, L)

    def emit_ifz(self, cond_place: str, L: str) -> None:
        # 若 cond_place == 0 则跳转 L
        self.emit('ifz', cond_place, None, L)

    def dump(self) -> str:
        return '\n'.join(str(q) for q in self.quads)
