# -*- coding: utf-8 -*-
"""
语法分析入口：将词法 token 流经 LR(1) 解析为 AST。
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional, Tuple, Any

from ..lexer.lexer import Lexer
from ..lexer.tokens import Token, TokenKind, GRAMMAR_SYMBOL_MAP
from ..errors import SyntaxErrorEx
from .grammar import Grammar, Program, Stmt, For, Block, ExprStmt, Break, Continue, DeclStmt, TypeSpec, VarDecl, \
    Expr, Id, Literal, Binary, Unary, Assign, Postfix
from .lr1 import LR1


class Parser:
    """高层解析器：文本 -> AST(Program)。"""
    _grammar_singleton: Optional[Grammar] = None
    _lr_singleton: Optional[LR1] = None

    def __init__(self) -> None:
        if Parser._grammar_singleton is None:
            Parser._grammar_singleton = Grammar()
        if Parser._lr_singleton is None:
            Parser._lr_singleton = LR1(Parser._grammar_singleton)
        self.G = Parser._grammar_singleton
        self.LR = Parser._lr_singleton

    # ----------------- 入口 -----------------
    def parse_program(self, text: str) -> Program:
        lexer = Lexer()
        tokens: List[Token] = lexer.tokenize(text)
        # 构建输入符号与语义值
        input_symbols: List[str] = []
        input_values: List[Any] = []
        for tk in tokens:
            sym = GRAMMAR_SYMBOL_MAP.get(tk.kind)
            if sym is None:
                # 忽略未知符号（理应不存在）
                continue
            input_symbols.append(sym)
            # 为终结符准备初始语义值
            if sym == 'id':
                input_values.append(Id(tk.lexeme))
            elif sym == 'num':
                input_values.append(Literal(tk.lexeme))
            else:
                input_values.append(sym)
        # 驱动 LR(1)
        try:
            ast = self.LR.parse(input_symbols,
                                on_shift=None,
                                reduce_hook=self._reduce,
                                input_values=input_values)
            assert isinstance(ast, Program)
            return ast
        except RuntimeError as e:
            # 简化错误处理：抛出语法错误（不含位置信息）
            raise SyntaxErrorEx(str(e))

    # ----------------- 规约到 AST -----------------
    def _reduce(self, pid: int, rhs: List[Any]) -> Any:
        P = self.G.productions[pid]
        head, body = P.head, P.body
        b = tuple(body)
        # 起始/程序
        if (head, b) == ("S'", ('Program',)):
            return rhs[0]
        if (head, b) == ('Program', ('StmtList',)):
            return Program(rhs[0])
        if (head, b) == ('StmtList', ('StmtList', 'Stmt')):
            lst = list(rhs[0]); lst.append(rhs[1]); return lst
        if (head, b) == ('StmtList', ('Stmt',)):
            return [rhs[0]]

        # 语句分派
        if head == 'Stmt':
            return rhs[0]

        # for 语句
        if (head, b) == ('ForStmt', ('for', '(', 'OptExpr', ';', 'OptExpr', ';', 'OptExpr', ')', 'Stmt')):
            return For(rhs[2], rhs[4], rhs[6], rhs[8])
        if (head, b) == ('ForStmt', ('for', '(', 'DeclNoSemi', ';', 'OptExpr', ';', 'OptExpr', ')', 'Stmt')):
            return For(rhs[2], rhs[4], rhs[6], rhs[8])

        # 复合语句
        if (head, b) == ('Block', ('{', 'StmtList', '}')):
            return Block(rhs[1])
        if (head, b) == ('Block', ('{', '}')):
            return Block([])

        # 表达式语句
        if (head, b) == ('ExprStmt', ('Expr', ';')):
            return ExprStmt(rhs[0])
        if (head, b) == ('ExprStmt', (';',)):
            return ExprStmt(None)

        # 跳转
        if (head, b) == ('JumpStmt', ('break', ';')):
            return Break()
        if (head, b) == ('JumpStmt', ('continue', ';')):
            return Continue()

        # 声明
        if (head, b) == ('DeclStmt', ('DeclNoSemi', ';')):
            return rhs[0]
        if (head, b) == ('DeclNoSemi', ('TypeSpec', 'InitDeclList')):
            ts: TypeSpec = rhs[0]
            decl_elems: List[tuple[str, Optional[Expr]]] = rhs[1]
            return DeclStmt([VarDecl(ts, name, init) for (name, init) in decl_elems])
        if head == 'TypeSpec' and len(body) == 1 and body[0] in ('int', 'float', 'char', 'void'):
            return TypeSpec(body[0])
        if (head, b) == ('InitDeclList', ('InitDeclList', ',', 'InitDecl')):
            lst = list(rhs[0]); lst.append(rhs[2]); return lst
        if (head, b) == ('InitDeclList', ('InitDecl',)):
            return [rhs[0]]
        if (head, b) == ('InitDecl', ('id',)):
            assert isinstance(rhs[0], Id)
            return (rhs[0].name, None)
        if (head, b) == ('InitDecl', ('id', '=', 'Expr')):
            assert isinstance(rhs[0], Id)
            return (rhs[0].name, rhs[2])

        # 可选表达式
        if (head, b) == ('OptExpr', ('Expr',)):
            return rhs[0]
        if (head, b) == ('OptExpr', tuple()):
            return None

        # 表达式优先级
        if (head, b) == ('Expr', ('Assign',)):
            return rhs[0]

        # 赋值
        if (head, b) == ('Assign', ('id', '=', 'Assign')):
            assert isinstance(rhs[0], Id)
            return Assign(rhs[0], rhs[2])
        if (head, b) == ('Assign', ('Or',)):
            return rhs[0]

        # 逻辑或
        if (head, b) == ('Or', ('Or', '||', 'And')):
            return Binary('||', rhs[0], rhs[2])
        if (head, b) == ('Or', ('And',)):
            return rhs[0]

        # 逻辑与
        if (head, b) == ('And', ('And', '&&', 'Rel')):
            return Binary('&&', rhs[0], rhs[2])
        if (head, b) == ('And', ('Rel',)):
            return rhs[0]

        # 关系
        if head == 'Rel' and len(body) == 3 and body[0] == 'Rel' and body[2] == 'Add' and body[1] in ('<','<=','>','>=','==','!='):
            return Binary(body[1], rhs[0], rhs[2])
        if (head, b) == ('Rel', ('Add',)):
            return rhs[0]

        # 加法
        if head == 'Add' and len(body) == 3 and body[0] == 'Add' and body[2] == 'Mul' and body[1] in ('+','-'):
            return Binary(body[1], rhs[0], rhs[2])
        if (head, b) == ('Add', ('Mul',)):
            return rhs[0]

        # 乘法
        if head == 'Mul' and len(body) == 3 and body[0] == 'Mul' and body[2] == 'Unary' and body[1] in ('*','/'):
            return Binary(body[1], rhs[0], rhs[2])
        if (head, b) == ('Mul', ('Unary',)):
            return rhs[0]

        # 一元
        if head == 'Unary' and len(body) == 2 and body[1] == 'Unary' and body[0] in ('!','-','+'):
            op = {'!':'!','-':'u-','+':'u+'}[body[0]]
            return Unary(op, rhs[1])
        if (head, b) == ('Unary', ('Postfix',)):
            return rhs[0]

        # 后缀
        if head == 'Postfix' and len(body) == 2 and body[0] == 'Postfix' and body[1] in ('++','--'):
            return Postfix(body[1], rhs[0])
        if (head, b) == ('Postfix', ('Primary',)):
            return rhs[0]

        # 基元
        if (head, b) == ('Primary', ('(', 'Expr', ')')):
            return rhs[1]
        if (head, b) == ('Primary', ('id',)):
            return rhs[0]
        if (head, b) == ('Primary', ('num',)):
            return rhs[0]

        # 默认回退
        return rhs[0] if rhs else head
