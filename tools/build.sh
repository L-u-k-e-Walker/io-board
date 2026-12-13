#!/usr/bin/env bash
# Whole rev A flow, placed board -> MacroFab package:
#   route.sh            pre-route, Freerouting, import, neck fix, checks -> routing/io_board_routed.kicad_pcb
#   postroute.py        CCR heat-spreading copper, GND pours + stitching, silkscreen -> routing/io_board_post.kicad_pcb
#   sync_schematic.py   net / footprint names as the schematic has them -> io_board.kicad_pcb
#   fab_outputs.py      DRC gate, Gerbers, drills, XYRS, BOM check, PDFs -> fab/
# Usage: tools/build.sh   (REUSE_SES=1 to keep the committed Freerouting result)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
R="$ROOT/routing"
PY=/usr/bin/python3
quiet() { grep -v -E "assert|memory leak" || true; }

"$ROOT/tools/route.sh"
cd "$ROOT/tools"
$PY postroute.py "$R/io_board_routed.kicad_pcb" "$R/io_board_post.kicad_pcb" 2>&1 | quiet
$PY sync_schematic.py "$R/io_board_post.kicad_pcb" "$ROOT/io_board.kicad_pcb" 2>&1 | quiet
$PY fab_outputs.py 2>&1 | quiet
