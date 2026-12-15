#!/usr/bin/env bash
# README pictures in docs/img/, from the finished board (run tools/build.sh first) and the design model:
#   render_3d.py      3D renders: board_iso.png (angled) and board_top.png (overhead)    KiCad's Python (pcbnew)
#   render_layout.py  routed copper on a dark background: board_layout.png              iob env (pymupdf, Pillow)
#   diagrams.py       block, wiring and channel diagrams (SVG)                          any Python 3.11+
#   schematic.py      six readable schematic sheets (SVG), checked pin by pin against the KiCad netlist
# Usage: conda activate iob && tools/images.sh      (or set IOB_PY to a Python that has pymupdf and Pillow)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY=/usr/bin/python3
IOB_PY="${IOB_PY:-python}"
quiet() { grep -v -E "assert|memory leak" || true; }

cd "$ROOT"
$PY tools/render_3d.py 2>&1 | quiet
"$IOB_PY" tools/render_layout.py
$PY tools/diagrams.py
$PY tools/schematic.py
