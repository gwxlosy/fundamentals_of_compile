# -*- coding: utf-8 -*-
"""
支持 `python -m cfor` 作为入口，内部委托给 cfor.cli.main。
"""
from __future__ import annotations
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

