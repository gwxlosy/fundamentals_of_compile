# -*- coding: utf-8 -*-
"""
语法与 AST 定义（面向 for 语句）。
- 定义 AST 结点数据类（语句、表达式、声明）
- 定义文法符号与产生式骨架（供 LR(1) 使用）
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional, Tuple, Union

# =======================
# AST 结点定义
# =======================

# 表达式
@dataclass
class Expr:
    pass

@dataclass
class Id(Expr):
    name: str

@dataclass
class Literal(Expr):
    value: str  # 源字面量文本（语义阶段可再解析类型/值）

@dataclass
class Binary(Expr):
    op: str
    left: Expr
    right: Expr

@dataclass
class Unary(Expr):
    op: str
    operand: Expr

@dataclass
class Assign(Expr):
    target: Id
    value: Expr

@dataclass
class Postfix(Expr):
    op: str  # ++ / --
    operand: Expr

# 声明
@dataclass
class TypeSpec:
    kind: str  # 'int' | 'float' | 'char' | 'void'

@dataclass
class VarDecl:
    type: TypeSpec
    name: str
    init: Optional[Expr]

# 语句
@dataclass
class Stmt:
    pass

@dataclass
class DeclStmt(Stmt):
    decls: List[VarDecl]

@dataclass
class ExprStmt(Stmt):
    expr: Optional[Expr]  # 可为空（对应 ";" 空语句）

@dataclass
class Block(Stmt):
    body: List[Stmt]

@dataclass
class Break(Stmt):
    pass

@dataclass
class Continue(Stmt):
    pass

@dataclass
class For(Stmt):
    init: Optional[Union[Expr, DeclStmt]]
    cond: Optional[Expr]
    step: Optional[Expr]
    body: Stmt

@dataclass
class Program:
    items: List[Stmt]


# =======================
# 文法符号与产生式（骨架）
# =======================

@dataclass
class Production:
    head: str
    body: List[str]


class Grammar:
    """LR 用的文法定义（仅符号与产生式）。
    不包含语义动作，语义在解析器层实现。
    """

    def __init__(self) -> None:
        # 终结符（与词法映射一致）
        self.terminals: List[str] = [
            'id', 'num',
            '=', ';', ',', '(', ')', '{', '}',
            'for', 'break', 'continue', 'return',
            'int', 'float', 'char', 'void',
            '++', '--', '+', '-', '*', '/',
            '<', '<=', '>', '>=', '==', '!=', '&&', '||', '!',
            '$',
        ]
        # 非终结符
        self.nonterminals: List[str] = [
            "S'", 'Program', 'StmtList', 'Stmt', 'ForStmt', 'Block', 'ExprStmt', 'JumpStmt', 'DeclStmt',
            'DeclNoSemi', 'TypeSpec', 'InitDeclList', 'InitDecl',
            'OptExpr', 'Expr', 'Assign', 'Or', 'And', 'Rel', 'Add', 'Mul', 'Unary', 'Postfix', 'Primary'
        ]
        # 产生式（左递归，适配 LR）
        self.productions: List[Production] = []
        self._build()

    def _build(self) -> None:
        P = self.productions
        def prod(h: str, *body: str) -> None:
            P.append(Production(h, list(body)))

        # 起始
        prod("S'", 'Program')
        prod('Program', 'StmtList')
        prod('StmtList', 'StmtList', 'Stmt')
        prod('StmtList', 'Stmt')

        # 语句
        prod('Stmt', 'ForStmt')
        prod('Stmt', 'Block')
        prod('Stmt', 'ExprStmt')
        prod('Stmt', 'JumpStmt')
        prod('Stmt', 'DeclStmt')

        # for 语句
        # 1) 普通：for ( OptExpr ; OptExpr ; OptExpr ) Stmt
        prod('ForStmt', 'for', '(', 'OptExpr', ';', 'OptExpr', ';', 'OptExpr', ')', 'Stmt')
        # 2) 声明初始化：for ( DeclNoSemi ; OptExpr ; OptExpr ) Stmt
        prod('ForStmt', 'for', '(', 'DeclNoSemi', ';', 'OptExpr', ';', 'OptExpr', ')', 'Stmt')

        # 复合语句
        prod('Block', '{', 'StmtList', '}')
        prod('Block', '{', '}')

        # 表达式语句
        prod('ExprStmt', 'Expr', ';')
        prod('ExprStmt', ';')

        # 跳转语句
        prod('JumpStmt', 'break', ';')
        prod('JumpStmt', 'continue', ';')

        # 声明语句与类型/声明器
        prod('DeclStmt', 'DeclNoSemi', ';')
        prod('DeclNoSemi', 'TypeSpec', 'InitDeclList')
        prod('TypeSpec', 'int')
        prod('TypeSpec', 'float')
        prod('TypeSpec', 'char')
        prod('TypeSpec', 'void')
        prod('InitDeclList', 'InitDeclList', ',', 'InitDecl')
        prod('InitDeclList', 'InitDecl')
        prod('InitDecl', 'id')
        prod('InitDecl', 'id', '=', 'Expr')

        # 可选表达式
        prod('OptExpr', 'Expr')
        prod('OptExpr')  # ε

        # 表达式优先级（左递归）
        prod('Expr', 'Assign')

        # 赋值：id = Assign | Or
        prod('Assign', 'id', '=', 'Assign')
        prod('Assign', 'Or')

        # 逻辑或
        prod('Or', 'Or', '||', 'And')
        prod('Or', 'And')

        # 逻辑与
        prod('And', 'And', '&&', 'Rel')
        prod('And', 'Rel')

        # 关系运算
        prod('Rel', 'Rel', '<', 'Add')
        prod('Rel', 'Rel', '<=', 'Add')
        prod('Rel', 'Rel', '>', 'Add')
        prod('Rel', 'Rel', '>=', 'Add')
        prod('Rel', 'Rel', '==', 'Add')
        prod('Rel', 'Rel', '!=', 'Add')
        prod('Rel', 'Add')

        # 加法/乘法
        prod('Add', 'Add', '+', 'Mul')
        prod('Add', 'Add', '-', 'Mul')
        prod('Add', 'Mul')

        prod('Mul', 'Mul', '*', 'Unary')
        prod('Mul', 'Mul', '/', 'Unary')
        prod('Mul', 'Unary')

        # 一元
        prod('Unary', '!', 'Unary')
        prod('Unary', '-', 'Unary')
        prod('Unary', '+', 'Unary')
        prod('Unary', 'Postfix')

        # 后缀 ++/--
        prod('Postfix', 'Postfix', '++')
        prod('Postfix', 'Postfix', '--')
        prod('Postfix', 'Primary')

        # 基元
        prod('Primary', '(', 'Expr', ')')
        prod('Primary', 'id')
        prod('Primary', 'num')

    def all_symbols(self) -> List[str]:
        return self.terminals + self.nonterminals
