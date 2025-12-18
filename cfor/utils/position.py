# -*- coding: utf-8 -*-
"""
源代码位置与区间数据结构。
- Position: 单点位置（行、列、索引）
- Span: 区间（起止位置，半开区间 [start.index, end.index)）
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional

@dataclass(frozen=True)
class Position:
    line: int  # 从 1 开始
    col: int   # 从 1 开始
    index: int # 从 0 开始（字节/字符索引，按源码字符串）

    def advance(self, ch: str) -> Position:
        """返回消耗一个字符后的新位置。"""
        if ch == '\n':
            return Position(self.line + 1, 1, self.index + 1)
        return Position(self.line, self.col + 1, self.index + 1)

    def __str__(self) -> str:
        return f"{self.line}:{self.col} (idx={self.index})"

@dataclass(frozen=True)
class Span:
    start: Position
    end: Position

    def join(self, other: Span) -> Span:
        """合并两个相邻/重叠区间，取更早的 start 与更晚的 end。"""
        s = self.start if self.start.index <= other.start.index else other.start
        e = self.end if self.end.index >= other.end.index else other.end
        return Span(s, e)

    @property
    def length(self) -> int:
        return max(0, self.end.index - self.start.index)

    def contains_index(self, i: int) -> bool:
        return self.start.index <= i < self.end.index

    def __str__(self) -> str:
        return f"[{self.start} .. {self.end}]"
