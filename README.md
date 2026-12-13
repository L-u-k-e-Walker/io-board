# 16x 4-20 mA In / 8x 24 V Out I/O Board - rev A

Status: routed, DRC-clean, ready to order. The MacroFab package is in `fab/`.
Board 196 x 132 mm, 4 layers, 1.6 mm. Signals and power are on F.Cu/B.Cu, In1 is a solid GND
plane and In2 a solid +24 V plane.

## Ordering from MacroFab
Upload:
- `fab/io_board_gerbers.zip`: Gerber X2 for 4 copper layers, mask, paste, silk and outline, plus Excellon drills (mm, PTH and NPTH separate)
- `fab/io_board.XYRS`: placement in mils, origin at the board's bottom-left corner
- `fab/io_board_BOM.csv`

Board settings: 4 layers, 1.6 mm FR-4, 1 oz copper on all four layers. Ask for 1 oz inner
copper because In2 carries the output current. Lead-free HASL works; ENIG gives flatter pads for
the 0.5 mm-pitch ADS1115s.

Smallest features (all within MacroFab's standard 5 mil trace/space):

| Feature | Value |
|---|---|
| Track | 0.25 mm |
| Copper-to-copper gap | 0.20 mm (between ADS1115 pads) |
| Via | 0.6 mm, 0.3 mm drill, 0.15 mm annular ring |
| Copper to board edge | 0.3 mm or more |

Assembly: 195 placements (168 SMT, 27 THT), all on the top side.

Before ordering:
- Check MacroFab stock for every MPN.
- Tell MacroFab how to mount U2. The SC0915 Pico has no headers and the footprint is through-hole. Either solder the castellated edge to the pads or use 2x 1x20 headers or sockets, as the BOM note says.
- J2-J25 are MKDSN 1,5 (1729128) on the MKDS 1,5 footprint. Pitch and pins are the same, but confirm the body outline: the input blocks sit 0.84 mm apart.

Already checked:
- NSI45030AZT1G pinout. onsemi CASE 318E style 2 gives pin 1 = anode, pin 2/tab = cathode, pin 3 = NC, which matches the footprint. The tab copper is on the cathode net (LOOPn on the high side, SHn on the low side).

## Spec
- 16 loop-powered 4-20 mA inputs: 24 V -> 30 mA CCR -> LOOP+ ... SIG- -> 30 mA CCR -> 120R 0.1% shunt -> GND.
  4x ADS1115 (0x48-0x4B), 0.48-2.40 V, ~1 uA/LSB. Shorted or miswired loops are held to ~30 mA.
- 8 low-side 24 V outputs, 2 A each / 8 A total, AOD4184A + flyback diode + LED, 74HCT541 5 V gate drive.
- Raspberry Pi Pico over USB to a PC. GP4/5 I2C, GP6-13 OUT1-8, GP14 OE_N (low = outputs enabled), GP15 status LED, GP16-19 ADC ALERT.
- 24 V in: 10 A fuse, SMCJ28A TVS (reverse polarity blows the fuse), RECOM R-78C5.0-1.0 for 5 V.

## Layout notes (rev A routing)
- Placement is as delivered except C2, which overlapped the R-78C body. It moved 1.2 mm to (57.0, 57.8) mm.
- **Power copper** is placed by script before autorouting and is locked (`tools/preroute.py`):
  - **Outputs:** drain to terminal is 2.5 mm, drain to flyback diode 2.0 mm. Each source drops to the GND plane through a 1.0 mm track and 3 vias. Each flyback cathode reaches the +24 V plane through a 1.8 mm track and 2 vias.
  - **Input:** VIN_RAW is 5 mm wide from J1 to F1. +24 V runs 3 mm wide to C1 and D1, with 9 vias (0.8 mm, 0.4 mm drill) into the +24 V plane.
  - **ADS1115 ground pins:** each one drops to a via under its package, so the autorouter cannot neck the CHn_ADC traces between pins.
- **Autorouting** used Freerouting 2.6.0 on F.Cu and B.Cu only, with no vias in or touching pads. It left 0 nets unrouted. The router necked two short runs at ADS1115 pins (CH1, CH12); `tools/fix_necks.py` re-routed them at the full 0.25 mm.
- **GND pours** on F.Cu and B.Cu are stitched to In1 by 268 vias on a 7 mm grid. F.Cu has no copper between the Pico's pin rows, where the module's underside test pads sit.
- **CCR heat spreading:** each NSI45030AZ tab has a copper zone, about 114 mm² on the high side and 76 mm² on the low side.
  - The worst sustained fault is LOOP+ shorted to GND: 24 V x 30 mA = 0.72 W in the high-side CCR.
  - The datasheet gives RθJA = 131 °C/W at 100 mm² of 1 oz copper, so Tj is about ambient + 95 °C.
  - That is within the part's 954 mW rating (derate 7.6 mW/°C) up to about 55 °C ambient. The CCR's negative temperature coefficient also lowers the current as it heats.
- **Silkscreen:**
  - The back-side "- +" polarity text was not mirrored, so "-" sat over LOOP+. It is now mirrored, and every input terminal also has "+"/"-" on the front.
  - The references were re-placed at 0.8 mm; all of them found a clean spot.
- **Custom DRC rules** are in `io_board.kicad_dru`:
  - Terminal-block courtyards may overlap, because the bodies are 0.84 mm apart by design.
  - U1's through-hole pins may connect with a single thermal spoke on F.Cu.
- **Library-footprint checks are off.** The board keeps its own footprint copies. Their copper matches the KiCad 10 libraries except in three places, none of which matters for the build:
  - MKDS pin 1 has a square corner instead of a rounded one.
  - The DPAK paste openings are the same but described as numbered sub-pads.
  - The MSOP-10 lands are 1.4 x 0.3 mm at ±2.2 mm, close to TI's DGS land pattern.
- **Schematic sync:** board net names and footprint library IDs now match the schematic (`/GND`, `Package_SO:...`), so "Update PCB from Schematic" finds nothing to change. Before renaming, every pin was checked to be on the same net on both sides (535 pins, 120 nets).

## Verification (KiCad 10.0.9)
- **DRC** (zones refilled, all severities): 0 violations, 0 unconnected, 0 schematic-parity issues (`fab/io_board_drc.rpt`).
- **Gerbers and drills** were re-read with an independent parser (gerbonara):
  - All 11 layers and both drill files were identified.
  - PTH: 0.3 mm x445, 0.4 mm x53, 1.0 mm x43, 1.3 mm x50. NPTH: 4 at 3.2 mm.
- **XYRS** is identical to the delivered file except C2 Y (2874.02 -> 2921.26 mil).
- **BOM:** every line matches the board (refs, values, MPN, footprint).
- **Reproducibility:** rebuilding from the placed board and the committed Freerouting session gives identical tracks, vias, placement and silkscreen.

## Files
- `io_board.kicad_pro` / `.kicad_sch` / `.kicad_pcb`: the design; open the `.kicad_pro` in KiCad 10.
- `fab/`: the MacroFab upload files, plus the DRC report, IPC-D-356 netlist, KiCad position file, drill maps, assembly and copper PDFs, and the schematic PDF.
- `routing/io_board_placed.kicad_pcb`: the delivered placement, which is the input to the scripted flow.
- `routing/io_board.dsn`, `routing/io_board.ses`, `routing/freerouting.log`: the Freerouting job, its result and its log.
- `tools/`: the scripts below.

## Rebuilding
Requirements:
- KiCad 10. The scripts import `pcbnew`, so run them with `/usr/bin/python3`, not the conda Python.
- For a fresh autoroute only: Freerouting CLI 2.6.0 at `~/opt/freerouting-cli/`.
- For `tools/render.py` only: the conda env `iob` (`environment.yml`).

Commands:
```
REUSE_SES=1 tools/build.sh   # rebuild everything from the committed routing, ~20 s
tools/build.sh               # same, with a fresh Freerouting run (several minutes; results vary per run)
```
`build.sh` overwrites `io_board.kicad_pcb` and `fab/`. If you edit the board by hand in KiCad, run only
`/usr/bin/python3 tools/fab_outputs.py`. It refuses to write the package unless DRC is clean.

| Script | Does |
|---|---|
| `setup_rules.py` | net classes and design rules into `io_board.kicad_pro` |
| `route.sh` | `preroute.py` -> Freerouting -> `import_ses.py` -> `fix_necks.py` -> `check_board.py` |
| `postroute.py` | CCR tab copper, GND pours and stitching, silkscreen fixes, reference placement |
| `sync_schematic.py` | gives the board the schematic's net and footprint names (checks connectivity first) |
| `fab_outputs.py` | DRC gate, Gerbers, drills, XYRS, BOM check, IPC-D-356, PDFs, zip |
| `render.py` | PNG previews of board layers |
