# Vendors: what each one wants

These are four common choices for small quantities, with the files from [`../fab/`](../fab)
each one needs. Vendors change their upload pages and options often. This page was written
in December 2026; check the vendor's current help pages before you order.

| | MacroFab | JLCPCB | PCBWay | OSH Park |
|---|---|---|---|---|
| Based in | USA | China | China | USA |
| Makes | bare boards and turnkey assembly | bare boards and assembly | bare boards and turnkey assembly | bare boards only |
| Parts sourcing | buys from US distributors | mainly its own LCSC stock, plus global sourcing | buys from global distributors | n/a |
| Placement file | `io_board.XYRS` as is | `io_board_pos.csv`, headers renamed | `io_board_pos.csv` as is | n/a |
| Extra work for this board | none, the files were made for it | BOM and CPL in its format; check rotations | little | choose a different inner copper weight, or accept 0.5 oz |

## MacroFab (turnkey, the files were made for it)

1. Create a PCB and upload **`io_board_gerbers.zip`**. MacroFab reads RS-274X Gerbers and
   recognises layers from their file extensions.
2. Upload **`io_board.XYRS`**. It is both the placement file and the parts list: every row
   carries its MPN. If the platform asks for a separate BOM, use `io_board_BOM.csv`.
3. Set 4 layers, 1.6 mm, and 1 oz copper on every layer; see the spec card in
   [README.md](README.md).
4. Go through MacroFab's part matching. Resolve every line that is unmatched or out of
   stock; [checklist.md](checklist.md) lists what to watch for.
5. Read the board and placement previews, then order.

MacroFab's XYRS columns: designator, X, Y (mils, origin at the board's bottom-left), rotation,
side (1 top / 2 bottom), type (1 surface-mount / 2 through-hole), X and Y size, value,
footprint, populate (1 / 0) and MPN.

## JLCPCB (low cost; more preparation)

1. Upload **`io_board_gerbers.zip`** for the bare board. Choose 4 layers, 1.6 mm, outer 1 oz
   and **inner 1 oz**.
2. Turn on assembly, top side only. JLCPCB wants its own BOM and placement (CPL) formats:
   - **BOM:** columns `Comment` (value), `Designator`, `Footprint` and `LCSC Part #`. The LCSC part number is what JLCPCB matches on, so look each part up on lcsc.com. Lines without one go to global sourcing, if JLCPCB offers it for that part, or you consign the parts.
   - **CPL:** take `io_board_pos.csv`. Rename the headers `Ref` → `Designator`, `PosX` → `Mid X`, `PosY` → `Mid Y`, `Rot` → `Rotation` and `Side` → `Layer`. The units are already mm, and the file holds only parts to place (no fiducials or mounting holes).
3. **Check every rotation in JLCPCB's placement preview.** JLCPCB's 0° differs from KiCad's for
   some packages. On this board, check the SOT-223 current regulators, the SOT-23 clamps, the
   DPAK MOSFETs, every diode and LED, and the ICs (MSOP, TSSOP and wide SOIC). Correct each
   one in the preview until its polarity mark lands on the silkscreen mark.
4. The parts most likely to need sourcing outside LCSC's basic stock are the Phoenix terminal
   blocks, the RECOM R-78C regulator, the onsemi NSI45030AZ, the MAX31856, ISOW7741 and ISO6740,
   the 0.1 % resistors and the Pico.
   Through-hole parts are soldered as a separate, extra-cost step.

## PCBWay (turnkey; accepts the standard files)

1. Upload **`io_board_gerbers.zip`**. PCBWay needs at least the copper, silkscreen and paste
   layers, which are all in the zip.
2. Upload **`io_board_BOM.csv`**. It has the manufacturer and MPN that turnkey orders need.
3. Upload **`io_board_pos.csv`** as the centroid file. It is in mm, with designators, X, Y,
   rotation and side, which is what PCBWay asks for. It also lists the 35 through-hole parts;
   leave them in, and PCBWay will handle them as a through-hole step.
4. Set 4 layers, 1.6 mm, inner copper 1 oz, then wait for the engineering review and the parts
   quote.

## OSH Park (bare boards, made in the USA)

- Upload **`io_board_gerbers.zip`**, or the `io_board.kicad_pcb` file directly.
- The 4-layer service is fixed: FR408, ENIG finish, purple mask, sold in sets of three, priced
  by board area. Copper is **1 oz outer and 0.5 oz inner**, with no option to change it.
- **The inner-copper difference:** this board's inner +24 V plane was designed for 1 oz. At
  0.5 oz a wide plane like this will probably still carry 8 A comfortably, but that hasn't been
  checked. Use OSH Park boards for bench testing at moderate output current, or choose a fab
  that offers 1 oz inner copper.
- You'll also need a solder-paste stencil (from OSH Stencils or similar) cut from
  `io_board-F_Paste.gtp`, if you reflow.

## Any other fab

Any fab that accepts RS-274X Gerbers and Excellon drills can make the bare board from
`io_board_gerbers.zip`. Most assemblers accept `io_board_BOM.csv` plus `io_board_pos.csv`,
sometimes after renaming column headers. If yours wants a different format, the information
is all in those two files; only the layout changes.
