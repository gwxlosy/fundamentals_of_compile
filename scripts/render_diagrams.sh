#!/usr/bin/env bash
set -euo pipefail

# 需要先安装 mermaid-cli:
#   npm i -g @mermaid-js/mermaid-cli
# 然后执行本脚本：
#   bash scripts/render_diagrams.sh

ROOT_DIR=$(cd "$(dirname "$0")/.." && pwd)
SRC_DIR="$ROOT_DIR/docs/diagrams"
PNG_DIR="$SRC_DIR/png"
SVG_DIR="$SRC_DIR/svg"

mkdir -p "$PNG_DIR" "$SVG_DIR"

mmdc -i "$SRC_DIR/01_pipeline.mmd" -o "$PNG_DIR/01_pipeline.png"
mmdc -i "$SRC_DIR/02_lexer.mmd"    -o "$PNG_DIR/02_lexer.png"
mmdc -i "$SRC_DIR/03_lr1_construction.mmd" -o "$PNG_DIR/03_lr1_construction.png"

mmdc -i "$SRC_DIR/01_pipeline.mmd" -o "$SVG_DIR/01_pipeline.svg"
mmdc -i "$SRC_DIR/02_lexer.mmd"    -o "$SVG_DIR/02_lexer.svg"
mmdc -i "$SRC_DIR/03_lr1_construction.mmd" -o "$SVG_DIR/03_lr1_construction.svg"

echo "生成完成："
echo "  PNG: $PNG_DIR"
echo "  SVG: $SVG_DIR"
