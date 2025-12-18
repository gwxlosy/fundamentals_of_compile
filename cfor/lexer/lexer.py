# -*- coding: utf-8 -*-
"""
C 语言子集词法分析器（支持 for 语句所需子集）。
- 关键字：for, break, continue, return
- 标识符、整数/浮点/字符/字符串常量
- 运算符：=, +, -, *, /, <, <=, >, >=, ==, !=, &&, ||, !, ++, --
- 分隔符：; , ( ) { }
- 注释：//, /* ... */
- Token 流带精确位置 Span（行、列、索引）
"""
from __future__ import annotations
from typing import List, Optional

from .tokens import TokenKind, Token, KEYWORDS
from ..utils.position import Position, Span
from ..errors import LexError, span_of


class Lexer:
    def __init__(self) -> None:
        self.source: str = ''
        self.n: int = 0
        self.i: int = 0
        self.pos: Position = Position(1, 1, 0)
        self.tokens: List[Token] = []

    # -------------- 基础读写 --------------
    def _peek(self, k: int = 0) -> str:
        j = self.i + k
        if j < 0 or j >= self.n:
            return '\0'
        return self.source[j]

    def _advance(self) -> str:
        ch = self._peek(0)
        if ch == '\0':
            return ch
        self.i += 1
        self.pos = self.pos.advance(ch)
        return ch

    def _make_span(self, start: Position) -> Span:
        return Span(start, self.pos)

    def _emit(self, kind: TokenKind, lexeme: str, start: Position) -> None:
        self.tokens.append(Token(kind, lexeme, self._make_span(start)))

    # -------------- 工具 --------------
    @staticmethod
    def _is_alpha(ch: str) -> bool:
        return ('a' <= ch <= 'z') or ('A' <= ch <= 'Z') or ch == '_'

    @staticmethod
    def _is_digit(ch: str) -> bool:
        return '0' <= ch <= '9'

    @staticmethod
    def _is_alnum(ch: str) -> bool:
        return Lexer._is_alpha(ch) or Lexer._is_digit(ch)

    # -------------- 扫描入口 --------------
    def tokenize(self, text: str) -> List[Token]:
        self.source = text
        self.n = len(text)
        self.i = 0
        self.pos = Position(1, 1, 0)
        self.tokens = []

        while self.i < self.n:
            ch = self._peek(0)
            # 空白
            if ch in ' \t\r\n':
                self._advance()
                continue
            # 注释
            if ch == '/':
                if self._peek(1) == '/':
                    # 行注释
                    while self._peek(0) not in ('\n', '\0'):
                        self._advance()
                    continue
                if self._peek(1) == '*':
                    # 块注释
                    self._advance(); self._advance()  # 吃掉 /*
                    while True:
                        if self._peek(0) == '\0':
                            raise LexError('未闭合的块注释', Span(self.pos, self.pos))
                        if self._peek(0) == '*' and self._peek(1) == '/':
                            self._advance(); self._advance()
                            break
                        self._advance()
                    continue
            # 标识符/关键字
            if self._is_alpha(ch):
                start = self.pos
                buf = []
                while self._is_alnum(self._peek(0)):
                    buf.append(self._advance())
                lex = ''.join(buf)
                kind = KEYWORDS.get(lex)
                if kind is None:
                    self._emit(TokenKind.ID, lex, start)
                else:
                    self._emit(kind, lex, start)
                continue
            # 数字常量（整数/浮点）
            if self._is_digit(ch) or (ch == '.' and self._is_digit(self._peek(1))):
                start = self.pos
                buf = []
                is_float = False
                # 整数部分
                while self._is_digit(self._peek(0)):
                    buf.append(self._advance())
                # 小数部分
                if self._peek(0) == '.' and self._is_digit(self._peek(1)):
                    is_float = True
                    buf.append(self._advance())
                    while self._is_digit(self._peek(0)):
                        buf.append(self._advance())
                # 指数部分（可选）
                if self._peek(0) in ('e', 'E'):
                    is_float = True
                    buf.append(self._advance())
                    if self._peek(0) in ('+', '-'):
                        buf.append(self._advance())
                    if not self._is_digit(self._peek(0)):
                        raise LexError('指数格式错误', Span(start, self.pos))
                    while self._is_digit(self._peek(0)):
                        buf.append(self._advance())
                lex = ''.join(buf)
                self._emit(TokenKind.FLOAT_LITERAL if is_float else TokenKind.INT_LITERAL, lex, start)
                continue
            # 字符字面量
            if ch == '\'':
                start = self.pos
                self._advance()  # '
                val = []
                if self._peek(0) == '\0' or self._peek(0) == '\n':
                    raise LexError('字符常量未闭合', Span(start, self.pos))
                if self._peek(0) == '\\':
                    # 转义
                    val.append(self._advance())
                    if self._peek(0) != '\0':
                        val.append(self._advance())
                else:
                    val.append(self._advance())
                if self._peek(0) != '\'':
                    raise LexError('字符常量未闭合', Span(start, self.pos))
                self._advance()  # 结束 '
                lex = "'" + ''.join(val) + "'"
                self._emit(TokenKind.CHAR_LITERAL, lex, start)
                continue
            # 字符串字面量
            if ch == '"':
                start = self.pos
                self._advance()
                buf = ['"']
                while True:
                    c = self._peek(0)
                    if c == '\0' or c == '\n':
                        raise LexError('字符串常量未闭合', Span(start, self.pos))
                    if c == '"':
                        self._advance()
                        buf.append('"')
                        break
                    if c == '\\':
                        buf.append(self._advance())
                        if self._peek(0) != '\0':
                            buf.append(self._advance())
                    else:
                        buf.append(self._advance())
                lex = ''.join(buf)
                self._emit(TokenKind.STRING_LITERAL, lex, start)
                continue

            # 复合运算符与分隔符
            start = self.pos
            # 两字符运算符优先
            two = self._peek(0) + self._peek(1)
            if two in ("<=", ">=", "==", "!=", "&&", "||", "++", "--"):
                self._advance(); self._advance()
                kind = {
                    '<=': TokenKind.LE,
                    '>=': TokenKind.GE,
                    '==': TokenKind.EQ,
                    '!=': TokenKind.NE,
                    '&&': TokenKind.AND_AND,
                    '||': TokenKind.OR_OR,
                    '++': TokenKind.PLUS_PLUS,
                    '--': TokenKind.MINUS_MINUS,
                }[two]
                self._emit(kind, two, start)
                continue

            # 单字符
            single = self._advance()
            single_map = {
                '=': TokenKind.ASSIGN,
                ';': TokenKind.SEMI,
                ',': TokenKind.COMMA,
                '(': TokenKind.LPAREN,
                ')': TokenKind.RPAREN,
                '{': TokenKind.LBRACE,
                '}': TokenKind.RBRACE,
                '+': TokenKind.PLUS,
                '-': TokenKind.MINUS,
                '*': TokenKind.STAR,
                '/': TokenKind.SLASH,
                '<': TokenKind.LT,
                '>': TokenKind.GT,
                '!': TokenKind.NOT,
            }
            kind = single_map.get(single)
            if kind is None:
                raise LexError(f"无法识别的字符: {repr(single)}", Span(start, self.pos))
            self._emit(kind, single, start)

        # EOF
        eof_start = self.pos
        self.tokens.append(Token(TokenKind.EOF, '', Span(eof_start, eof_start)))
        return self.tokens
