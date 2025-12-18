# -*- coding: utf-8 -*-
"""
词法 token 定义与关键字/运算符表。
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum, auto
from typing import Dict, Set

from ..utils.position import Span


class TokenKind(Enum):
    # 基础
    ID = auto()
    INT_LITERAL = auto()
    FLOAT_LITERAL = auto()
    CHAR_LITERAL = auto()
    STRING_LITERAL = auto()

    # 关键字
    KW_FOR = auto()
    KW_BREAK = auto()
    KW_CONTINUE = auto()
    KW_RETURN = auto()
    KW_INT = auto()
    KW_FLOAT = auto()
    KW_CHAR = auto()
    KW_VOID = auto()

    # 符号/运算符
    ASSIGN = auto()        # =
    SEMI = auto()          # ;
    COMMA = auto()         # ,
    LPAREN = auto()        # (
    RPAREN = auto()        # )
    LBRACE = auto()        # {
    RBRACE = auto()        # }

    PLUS = auto()          # +
    MINUS = auto()         # -
    STAR = auto()          # *
    SLASH = auto()         # /

    LT = auto()            # <
    LE = auto()            # <=
    GT = auto()            # >
    GE = auto()            # >=
    EQ = auto()            # ==
    NE = auto()            # !=

    AND_AND = auto()       # &&
    OR_OR = auto()         # ||
    NOT = auto()           # !

    PLUS_PLUS = auto()     # ++ (可选)
    MINUS_MINUS = auto()   # -- (可选)

    EOF = auto()


KEYWORDS: Dict[str, TokenKind] = {
    'for': TokenKind.KW_FOR,
    'break': TokenKind.KW_BREAK,
    'continue': TokenKind.KW_CONTINUE,
    'return': TokenKind.KW_RETURN,
    'int': TokenKind.KW_INT,
    'float': TokenKind.KW_FLOAT,
    'char': TokenKind.KW_CHAR,
    'void': TokenKind.KW_VOID,
}


# 从 TokenKind 到文法终结符字符串的映射（供 LR 分析使用）
GRAMMAR_SYMBOL_MAP: Dict[TokenKind, str] = {
    TokenKind.ID: 'id',
    TokenKind.INT_LITERAL: 'num',
    TokenKind.FLOAT_LITERAL: 'num',
    TokenKind.CHAR_LITERAL: 'num',      # 简化处理为 num，但语义阶段可区分
    TokenKind.STRING_LITERAL: 'num',    # 简化（通常不会出现在算术表达式）

    TokenKind.KW_FOR: 'for',
    TokenKind.KW_BREAK: 'break',
    TokenKind.KW_CONTINUE: 'continue',
    TokenKind.KW_RETURN: 'return',
    TokenKind.KW_INT: 'int',
    TokenKind.KW_FLOAT: 'float',
    TokenKind.KW_CHAR: 'char',
    TokenKind.KW_VOID: 'void',

    TokenKind.ASSIGN: '=',
    TokenKind.SEMI: ';',
    TokenKind.COMMA: ',',
    TokenKind.LPAREN: '(',
    TokenKind.RPAREN: ')',
    TokenKind.LBRACE: '{',
    TokenKind.RBRACE: '}',

    TokenKind.PLUS: '+',
    TokenKind.MINUS: '-',
    TokenKind.STAR: '*',
    TokenKind.SLASH: '/',

    TokenKind.LT: '<',
    TokenKind.LE: '<=',
    TokenKind.GT: '>',
    TokenKind.GE: '>=',
    TokenKind.EQ: '==',
    TokenKind.NE: '!=',

    TokenKind.AND_AND: '&&',
    TokenKind.OR_OR: '||',
    TokenKind.NOT: '!',

    TokenKind.PLUS_PLUS: '++',
    TokenKind.MINUS_MINUS: '--',

    TokenKind.EOF: '$',
}


@dataclass
class Token:
    kind: TokenKind
    lexeme: str
    span: Span

    def __str__(self) -> str:
        s = self.span.start
        return f"{self.kind.name}('{self.lexeme}')@{s.line}:{s.col}"
