# -*- coding: utf-8 -*-
"""
for 语句翻译器：将 AST 转为 IR（四元式序列）。
- 控制流：使用 label/goto/ifz
- break/continue：通过当前循环上下文的 end/step 标签实现
- 声明：发射 decl 指令（类型在 arg1），若含初始化则发射赋值
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional

from .ir import IR
from ..errors import SemanticError
from ..parser.grammar import Program, Stmt, For, Block, ExprStmt, Break, Continue, DeclStmt, VarDecl, \
    Expr, Id, Literal, Binary, Unary, Assign, Postfix


@dataclass
class LoopCtx:
    step_label: str
    end_label: str


class Translator:
    def __init__(self) -> None:
        self.ir = IR()
        self.loop_stack: List[LoopCtx] = []

    # ---------------- 入口 ----------------
    def translate(self, prog: Program) -> IR:
        # 清空
        self.ir = IR()
        self.loop_stack = []
        for st in prog.items:
            self._gen_stmt(st)
        return self.ir

    # ---------------- 语句 ----------------
    def _gen_stmt(self, st: Stmt) -> None:
        if isinstance(st, For):
            self._gen_for(st)
            return
        if isinstance(st, Block):
            for sub in st.body:
                self._gen_stmt(sub)
            return
        if isinstance(st, DeclStmt):
            self._gen_decl_stmt(st)
            return
        if isinstance(st, ExprStmt):
            if st.expr is not None:
                self._gen_expr(st.expr)
            return
        if isinstance(st, Break):
            if not self.loop_stack:
                raise SemanticError('break 不在循环内')
            self.ir.emit_goto(self.loop_stack[-1].end_label)
            return
        if isinstance(st, Continue):
            if not self.loop_stack:
                raise SemanticError('continue 不在循环内')
            self.ir.emit_goto(self.loop_stack[-1].step_label)
            return
        # 未覆盖的语句类型
        raise SemanticError(f'不支持的语句类型: {type(st).__name__}')

    def _gen_decl_stmt(self, ds: DeclStmt) -> None:
        for d in ds.decls:
            # 声明
            self.ir.emit('decl', d.type.kind, None, d.name)
            # 初始化
            if d.init is not None:
                val = self._gen_expr(d.init)
                self.ir.emit('=', val, None, d.name)

    def _gen_for(self, node: For) -> None:
        # for (init; cond; step) body
        Lcond = self.ir.new_label('Lcond')
        Lbody = self.ir.new_label('Lbody')
        Lstep = self.ir.new_label('Lstep')
        Lend  = self.ir.new_label('Lend')

        # init（可能为声明或表达式）
        if node.init is not None:
            if isinstance(node.init, DeclStmt):
                self._gen_decl_stmt(node.init)
            else:
                self._gen_expr(node.init)
        # goto cond
        self.ir.emit_goto(Lcond)
        # body
        self.ir.emit_label(Lbody)
        # 循环上下文
        self.loop_stack.append(LoopCtx(step_label=Lstep, end_label=Lend))
        self._gen_stmt(node.body)
        self.loop_stack.pop()
        # step
        self.ir.emit_label(Lstep)
        if node.step is not None:
            self._gen_expr(node.step)
        # cond
        self.ir.emit_label(Lcond)
        if node.cond is not None:
            p = self._gen_expr(node.cond)
            # if not cond goto Lend
            self.ir.emit_ifz(p, Lend)
        # goto body
        self.ir.emit_goto(Lbody)
        # end
        self.ir.emit_label(Lend)

    # ---------------- 表达式 ----------------
    def _gen_expr(self, e: Expr) -> str:
        if isinstance(e, Id):
            return e.name
        if isinstance(e, Literal):
            return e.value
        if isinstance(e, Assign):
            if not isinstance(e.target, Id):
                raise SemanticError('赋值左侧必须是标识符')
            val = self._gen_expr(e.value)
            self.ir.emit('=', val, None, e.target.name)
            return e.target.name
        if isinstance(e, Binary):
            a = self._gen_expr(e.left)
            b = self._gen_expr(e.right)
            t = self.ir.new_temp()
            self.ir.emit(e.op, a, b, t)
            return t
        if isinstance(e, Unary):
            v = self._gen_expr(e.operand)
            t = self.ir.new_temp()
            if e.op == 'u-':
                self.ir.emit('neg', v, None, t)
            elif e.op == 'u+':
                # 一元 + 当作复制
                self.ir.emit('mov', v, None, t)
            else:
                # '!' 等
                self.ir.emit(e.op, v, None, t)
            return t
        if isinstance(e, Postfix):
            # 后缀 ++/--：返回自增/自减前的值
            # t = x; x = x (+/-) 1; result = t
            # 要求操作数为 Id
            if not isinstance(e.operand, Id):
                raise SemanticError('++/-- 目前仅支持标识符')
            x = e.operand.name
            t = self.ir.new_temp()
            self.ir.emit('mov', x, None, t)
            one = '1'
            t2 = self.ir.new_temp()
            if e.op == '++':
                self.ir.emit('+', x, one, t2)
            else:
                self.ir.emit('-', x, one, t2)
            self.ir.emit('=', t2, None, x)
            return t
        raise SemanticError(f'不支持的表达式类型: {type(e).__name__}')
