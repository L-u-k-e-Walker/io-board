#!/usr/bin/env bash
# Full routing pipeline for io_board rev A.
#   placed board -> hand pre-route -> DSN -> Freerouting -> SES -> import -> checks
# Usage: tools/route.sh            (from anywhere; writes into routing/)
#        REUSE_SES=1 tools/route.sh   re-import the committed routing/io_board.ses instead of
#                                     running Freerouting (its result varies run to run)
# Needs: KiCad 10 (system python3 with pcbnew), Freerouting CLI 2.6.0 in ~/opt.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
R="$ROOT/routing"
FR="${FREEROUTING:-$HOME/opt/freerouting-cli/freerouting-cli}"
PY=/usr/bin/python3
cd "$ROOT/tools"

$PY preroute.py "$R/io_board_placed.kicad_pcb" "$R/io_board_prerouted.kicad_pcb" "$R/io_board.dsn"

if [[ "${REUSE_SES:-0}" == 1 ]]; then
  echo "reusing $R/io_board.ses"
else
  "$FR" -de "$R/io_board.dsn" -do "$R/io_board.ses" \
    --router.autorouter.max_passes=200 \
    --router.max_threads=16 \
    --router.autorouter.via_in_pad=false \
    --router.autorouter.via_touching_pad=false \
    --router.copper_to_edge_clearance_um=350 \
    --router.hole_clearance_um=250 \
    --router.optimizer.enabled=true \
    --router.optimizer.improvement_threshold="${OPT_THRESHOLD:-0.002}" \
    > "$R/freerouting.log" 2>&1
  grep -E "Auto-routing stage completed|Optimization stage completed|Applied|Ignoring|WARN|ERROR" "$R/freerouting.log" || true
fi

$PY import_ses.py "$R/io_board_prerouted.kicad_pcb" "$R/io_board.ses" "$R/io_board_routed.kicad_pcb" 2>&1 | grep -v -E "assert|memory leak"
$PY fix_necks.py "$R/io_board_routed.kicad_pcb" "$R/io_board_routed.kicad_pcb" 2>&1 | grep -v -E "assert|memory leak"
$PY check_board.py "$R/io_board_routed.kicad_pcb" 2>&1 | grep -v -E "assert|memory leak" | tail -25
