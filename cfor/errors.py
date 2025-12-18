# -*- coding: utf-8 -*-
"""
统一异常/诊断类型。
- LexError: 词法错误
- SyntaxErrorEx: 语法错误
- SemanticError: 语义错误
均携带源代码区间 Span，便于上层精确定位。
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional

from .utils.position import Position, Span


@dataclass
class CFError(Exception):
    kind: str
    message: str
    span: Optional[Span] = None

    def __str__(self) -> str:
        if self.span is None:
            return f"Error[{self.kind}] - {self.message}"
        s = self.span.start
        return f"Error[{self.kind}] at {s.line}:{s.col} - {self.message}"


class LexError(CFError):
    def __init__(self, message: str, span: Optional[Span] = None) -> None:
        super().__init__('LexError', message, span)


class SyntaxErrorEx(CFError):
    def __init__(self, message: str, span: Optional[Span] = None) -> None:
        super().__init__('SyntaxError', message, span)


class SemanticError(CFError):
    def __init__(self, message: str, span: Optional[Span] = None) -> None:
        super().__init__('SemanticError', message, span)


def span_of(pos: Position, length: int = 1) -> Span:
    """从一个起点位置构造长度为 length 的区间。"""
    end = Position(pos.line, pos.col, pos.index)
    # 简化：仅按长度推进列与索引（不处理换行），用于单字符/已知长度无换行的词素
    end = Position(end.line, end.col + length, end.index + length)
    return Span(pos, end)
