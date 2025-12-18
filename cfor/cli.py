# -*- coding: utf-8 -*-
"""
命令行入口：
  python -m cfor.cli path/to/file.c [-o out.ir] [--ast]
或（已做兼容）
  python cfor/cli.py path/to/file.c [-o out.ir] [--ast]

读取 C 源文件，解析 for 语句并翻译为 IR（四元式），输出到控制台或文件。
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

# 兼容直接运行脚本：python cfor/cli.py ...
if __package__ is None or __package__ == "":
    import os
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    from cfor.parser.parser import Parser as CParser
    from cfor.semantic.translator import Translator
else:
    # 正常包内相对导入：python -m cfor.cli ...
    from .parser.parser import Parser as CParser
    from .semantic.translator import Translator


def run_translate(text: str, dump_ast: bool = False) -> str:
    parser = CParser()
    prog = parser.parse_program(text)
    if dump_ast:
        # 简易 AST 文本（dataclass 默认 __repr__）
        return repr(prog)
    trans = Translator()
    ir = trans.translate(prog)
    return ir.dump()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='cfor: C for 循环翻译为 IR')
    ap.add_argument('input', help='输入 C 源文件路径')
    ap.add_argument('-o', '--out', help='输出 IR 文件路径（省略则打印到标准输出）')
    ap.add_argument('--ast', action='store_true', help='输出 AST 文本而非 IR')
    args = ap.parse_args(argv)

    p = Path(args.input)
    if not p.exists():
        print(f"文件不存在: {p}", file=sys.stderr)
        return 2
    text = p.read_text(encoding='utf-8')
    try:
        out = run_translate(text, dump_ast=args.ast)
    except Exception as e:
        print(str(e), file=sys.stderr)
        return 1

    if args.out:
        Path(args.out).write_text(out, encoding='utf-8')
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
