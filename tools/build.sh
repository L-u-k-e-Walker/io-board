#!/usr/bin/env bash
# Whole rev B flow, board.toml -> MacroFab package:
#   design.py --pinmap   check board.toml, print the GPIO map, write firmware/pinmap.py
#   setup_rules.py       net classes and custom rules -> io_board.kicad_pro, io_board.kicad_dru
#   gen_schematic.py     io_board.kicad_sch from the model, checked against KiCad's netlist + ERC
#   gen_board.py         placed board, nets from the schematic -> routing/io_board_placed.kicad_pcb
#   route.sh             pre-route, Freerouting, import, neck fix, checks -> routing/io_board_routed.kicad_pcb
#   postroute.py         CCR tab copper, ground pours + stitching, silkscreen -> io_board.kicad_pcb
#   fab_outputs.py       ERC + DRC gate, BOM, Gerbers, drills, XYRS, PDFs -> fab/
#   cost.py              price estimate at 10, 100, 1000 boards -> docs/cost.md, README table
# Usage: tools/build.sh            (REUSE_SES=1 to keep the committed Freerouting result)
#        tools/images.sh           afterwards, to refresh the README pictures
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
R="$ROOT/routing"
PY=/usr/bin/python3
quiet() { grep -v -E "assert|memory leak" || true; }

cd "$ROOT/tools"
$PY design.py --pinmap
$PY setup_rules.py
$PY gen_schematic.py
$PY gen_board.py 2>&1 | quiet
"$ROOT/tools/route.sh"
$PY postroute.py "$R/io_board_routed.kicad_pcb" "$ROOT/io_board.kicad_pcb" 2>&1 | quiet
$PY fab_outputs.py 2>&1 | quiet
$PY cost.py
