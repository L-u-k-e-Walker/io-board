# Design notes, verification and rebuild

Background for people changing the board. For what it does and how to use it, see the [README](../README.md).

## How the design is generated

The board is generated from [`board.toml`](../board.toml) by scripts, so a change of channel counts
rebuilds everything consistently:

1. **`design.py`** builds the design model: every part, the net on each of its pins, and the GPIO allocation. It checks the counts against the ADC addresses and the Pico's 26 GPIO, and writes `firmware/pinmap.py`.
2. **`setup_rules.py`** writes the net classes and custom DRC rules into `io_board.kicad_pro` and `io_board.kicad_dru`.
3. **`gen_schematic.py`** writes `io_board.kicad_sch` from the model. It checks KiCad's netlist pin by pin against the model and runs ERC.
4. **`gen_board.py`** places every footprint at the positions from `layout.py`, takes the nets from the schematic's netlist, and writes `routing/io_board_placed.kicad_pcb` with the outline, rule areas and silkscreen.
5. **`route.sh`** pre-routes the power copper (`preroute.py`), runs Freerouting, imports the result (`import_ses.py`), repairs necked traces (`fix_necks.py`) and checks the vias and track widths (`check_board.py`).
6. **`postroute.py`** adds the ground pours, stitching vias, current-limiter heat-spreading copper and silkscreen fixes, and writes `io_board.kicad_pcb`.
7. **`fab_outputs.py`** refuses to continue unless ERC and DRC are clean and the BOM matches the board, then writes `fab/`.
8. **`cost.py`** prices the board at 10, 100 and 1000 boards from [`prices.toml`](prices.toml) and rewrites the tables in [`cost.md`](cost.md) and the README's cost summary.

`images.sh` then redraws the README pictures: 3D renders (`render_3d.py`), the board layout
(`render_layout.py`), the diagrams (`diagrams.py`) and the schematic sheets (`schematic.py`, checked
against the netlist).

## Layout notes (rev D)

- **Floor plan** (`layout.py`): 4-20 mA inputs top left, 0-10 V inputs to their right, the isolated thermocouple section bottom left, outputs and power entry bottom right. The channel pitches are 11 mm (current, thermocouple), 16 mm (voltage) and 13 mm (outputs). The board is as wide as the channels need.
  - **Classic plan** (rev B, 8/8/8/8): the Pico lies across the middle with its USB end over the left edge, and the board is 150 mm tall.
  - **Compact plan** (rev C/D, 2/2/2/8): when the inputs leave at least 66 mm free at the right of the top edge, the Pico (USB over the right edge), the 5 V regulator, the VSYS diode and the I²C pull-ups move there, turned 180° as a group, and everything below them moves up 26 mm. The board is 124 mm tall. `layout.py` picks the plan by itself, so rev B's placement is unchanged.
  - Rev D is 184 × 124 mm: the eight outputs and the thermocouple section set the width.
- **Isolation barrier:**
  - A 4.5 mm copper-free rule area on all four layers separates the thermocouple section from the rest. The island is wide enough for its thermocouple columns and for every isolator, whichever is larger.
  - A DRC rule keeps every isolated net 4 mm from all other copper on every layer.
  - Only the isolators bridge the strip: the ISOW7741 and the ISO6740, whose pad rows are 7.3 mm apart.
  - The inner planes are split the same way: In1 carries GND and GND_ISO, and In2 carries +24V and +3V3_ISO.
- **Isolated supply** (ISOW7741, following TI's layout guidance): each 10 nF 0402 bypass capacitor sits within about 1 mm of its pin, with 1 µF and 47 µF next to it. Ferrite beads separate the converter's output from the island's 3.3 V and ground, to keep its switching noise out of the thermocouple inputs.
- **Power copper** is placed by script before autorouting and is locked (`preroute.py`). The outputs and the power entry keep rev A's geometry:
  - **Outputs:** drain to terminal is 2.5 mm, drain to flyback diode 2.0 mm. Each source drops to the GND plane through a 1.0 mm track and 3 vias. Each flyback cathode reaches the +24 V plane through 2 vias.
  - **Input:** VIN_RAW is 5 mm wide from J1 to F1. +24 V runs 3 mm wide to C1 and D1, with 9 vias (0.8 mm, 0.4 mm drill) into the +24 V plane.
  - **ADS1115 ground pins** drop to a via under the package through a 0.24 mm stub. The stub runs between the 0.35 mm pads of pins 2 and 4, and 0.24 mm keeps the 0.2 mm clearance.
- **Autorouting** used Freerouting 2.6.0 on F.Cu and B.Cu only, with no vias in or touching pads. It left 0 connections unrouted, after a 14-second route and 2 minutes of optimisation (rev B took 4 and 35 minutes).
- **Neck repair:** Freerouting narrowed 11 short runs where traces enter fine-pitch pins. `fix_necks.py` re-routed 9 of them at full width onto the pad axis, keeping each repair only if DRC stays clean. The other two, both on the isolated SPI clock (four segments, the longest 0.29 mm), stay 0.187 mm wide, above the 0.15 mm DRC minimum and MacroFab's 5 mil (0.127 mm).
- **Ground pours** on F.Cu and B.Cu (GND on the main area, GND_ISO on the island) are stitched to In1 by 241 + 23 vias on a 7 mm grid. F.Cu has no copper between the Pico's pin rows, where the module's underside test pads sit.
- **Thermal reliefs:** where tracks pass on both sides of an SMD pad on a pour, `postroute.py` adds a short stub from the pad into the pour so it connects with two spokes. No pad on rev D needed this (one did on rev B). The Pico's and PS1's ground pins also land on the In1 plane, so one spoke on an outer layer is allowed for them.
- **CCR heat spreading:** each NSI45030AZ tab has a copper zone, about 114 mm² on the high side and 76 mm² on the low side.
  - The worst sustained fault is LOOP+ shorted to GND: 24 V × 30 mA = 0.72 W in the high-side CCR.
  - The datasheet gives RθJA = 131 °C/W at 100 mm² of 1 oz copper, so Tj is about ambient + 95 °C.
  - That is within the part's 954 mW rating (derate 7.6 mW/°C) up to about 55 °C ambient. The CCR's negative temperature coefficient also lowers the current as it heats.
- **Silkscreen:** every terminal is labelled on the front, screw by screw. The barrier is outlined, with the lines broken where the isolators straddle it. All 138 references found a clean spot. With fewer than four channels of a kind, the input section titles are shortened so they don't overhang their columns.
- **Custom DRC rules** (`setup_rules.py`, written to `io_board.kicad_dru`):
  - isolated nets keep 4 mm from all other copper
  - terminal-block courtyards may overlap, because the bodies are 0.76-0.84 mm apart by design
  - pads of the ADS1115 MSOP-10 may sit 0.15 mm apart, as in the library land pattern; tracks still keep 0.2 mm
  - through-hole ground pins of the Pico and PS1 may connect to an outer-layer pour with one spoke

## Verification (KiCad 10.0.9)

- **ERC:** 0 violations (`fab/io_board_erc.rpt`).
- **DRC** (zones refilled, all severities, schematic parity): 0 violations, 0 unconnected, 0 parity issues (`fab/io_board_drc.rpt`).
- **Schematic against the model:** `gen_schematic.py` matches every pin in KiCad's netlist to the design model, and `schematic.py` checks the README sheets the same way (423 pins on 138 parts).
- **Drill files** were re-read with an independent parser and match the board hole for hole:
  - PTH: 0.3 mm ×388, 0.4 mm ×53, 1.0 mm ×43, 1.3 mm ×32.
  - NPTH: 3.2 mm ×4.
  - All 11 Gerber layers carry their X2 file function and are complete.
- **BOM:** 37 lines, 138 parts; every footprint's value, MPN and package matches its line.
- **XYRS:** 138 placements, 121 SMT and 17 through-hole.
- **CCR pinout:** NSI45030AZT1G (onsemi CASE 318E style 2) has pin 1 = anode, pin 2/tab = cathode, pin 3 = NC, which matches the SOT-223-3_TabPin2 footprint.
- **Firmware:** 40 end-to-end tests run the unchanged firmware against simulated ADS1115 and MAX31856 chips (`host/test_sim.py`), on this board and on rev B's 8/8/8/8 with ALERT lines.
- **Other channel counts:** fifteen combinations, from 1/1/1/1 to 8/8/8/8 and including 16/0/0/8 and 12/4/4/4, generate an ERC-clean schematic and a placed board with no courtyard, clearance or edge violations. After the compact plan was added, the combinations that use it (1/1/1/1, 2/2/2/2, 0/8/8/8, 8/0/8/8, 0/0/8/8, 4/0/0/8) were placed and checked again, with the Qwiic connector on. Two have been routed: 8/8/8/8 (rev B) and 2/2/2/8 (rev D).
- **Reproducibility:** rebuilding with `REUSE_SES=1 tools/build.sh` gives the same placement, routing and silkscreen, and DRC stays clean. The files still differ in git: KiCad gives every item a new random ID, and its multi-threaded zone filler can change a pour's area by a few hundredths of a mm².

## Files

- `board.toml`: channel counts and options.
- `io_board.kicad_pro` / `.kicad_sch` / `.kicad_pcb` / `.kicad_dru`: the design, all generated. Open the `.kicad_pro` in KiCad 10.
- `IOB.kicad_sym`: the project's own symbols (Pico, CCR, MAX31856, and the MOSFET in gate-drain-source pin order). `IOB.pretty/`: the Pico footprint.
- `fab/`: the MacroFab upload files, plus the ERC and DRC reports, IPC-D-356 netlist, KiCad position file, drill maps, assembly and copper PDFs, and the schematic PDF.
- `routing/io_board_placed.kicad_pcb`: the placed board, input to the routing flow.
- `routing/io_board.dsn`, `routing/io_board.ses`, `routing/freerouting.log`: the Freerouting job, its result and its log.
- `firmware/`, `host/`: the Pico firmware, and the PC tool, simulator and tests.
- `docs/circuit.md`, `docs/cost.md`, `docs/thermocouples.md`: how each channel works and the full schematic, the cost estimate, and the thermocouple guide.
- `docs/img/`: the pictures in the README and these pages (`tools/images.sh`).
- `manufacturing/`: how to order boards, what each fab file is, vendor notes, bring-up checklist.

## Rebuilding

Requirements:
- KiCad 10. The board scripts import `pcbnew`, so run them with `/usr/bin/python3`, not the conda Python.
- For a fresh autoroute only: Freerouting CLI 2.6.0 at `~/opt/freerouting-cli/` (or set `FREEROUTING`).
- For `render_layout.py`, `render.py` and the PC tools: the conda env `iob` (`environment.yml`).

Commands:
```
REUSE_SES=1 tools/build.sh   # rebuild everything from the committed routing, a few minutes
tools/build.sh               # same, with a fresh Freerouting run (about 45 minutes; results vary per run)
conda activate iob && tools/images.sh   # the README pictures
```
`build.sh` overwrites `io_board.kicad_sch`, `io_board.kicad_pcb`, `firmware/pinmap.py`, `fab/`
and the cost tables in `docs/cost.md` and the README.
After a change of channel counts, the committed `routing/io_board.ses` no longer fits, so run
without `REUSE_SES`. If you edit the board by hand in KiCad, run only
`/usr/bin/python3 tools/fab_outputs.py`; it refuses to write the package unless ERC and DRC are clean.

| Script | Does |
|---|---|
| `design.py` | design model from `board.toml`: parts, nets, GPIO map, count checks; `--pinmap` writes `firmware/pinmap.py` |
| `layout.py` | floor plan: outline, isolation barrier, every part's position |
| `setup_rules.py` | net classes and custom design rules into `io_board.kicad_pro` / `.kicad_dru` |
| `gen_schematic.py` | the KiCad schematic, checked against the model, plus ERC |
| `gen_board.py` | the placed board: footprints, nets, outline, rule areas, silkscreen |
| `route.sh` | `preroute.py` -> Freerouting -> `import_ses.py` -> `fix_necks.py` -> `check_board.py` |
| `postroute.py` | ground pours and stitching, CCR tab copper, thermal stubs, silkscreen fixes, reference placement |
| `fab_outputs.py` | ERC / DRC / BOM gate, Gerbers, drills, XYRS, BOM, IPC-D-356, PDFs, zip |
| `cost.py` | price estimate at 10, 100 and 1000 boards from `docs/prices.toml` -> `docs/cost.md`, README (standard library only) |
| `images.sh` | runs the four picture scripts below |
| `render_3d.py` | the 3D renders in `docs/img/` |
| `render_layout.py` | the board layout picture (conda env `iob`) |
| `diagrams.py` | the README diagrams (plain Python, no dependencies) |
| `schematic.py` | the six readable schematic sheets, checked pin by pin against the netlist (needs `kicad-cli`) |
| `render.py` | PNG previews of any board layers, for review (conda env `iob`) |
| `kicad_util.py`, `sexpr.py` | shared helpers for pcbnew and KiCad's file format |
