# The manufacturing files, explained

Every file here is in [`../fab/`](../fab). `tools/fab_outputs.py` generates all of them from
`io_board.kicad_pcb` in one run, so they always come from the same version of the board.

**Quick answer:** a fab needs the Gerber zip. An assembler also needs the BOM and a placement
file. Everything else helps people check the job.

| File | Needed for | Read by |
|---|---|---|
| `io_board_gerbers.zip` | fabrication | the fab's CAM software |
| `io_board_BOM.csv` | assembly | the assembler's purchasing team |
| `io_board.XYRS` | assembly (MacroFab) | the pick-and-place machine |
| `io_board_pos.csv` | assembly (most other vendors) | the pick-and-place machine |
| `io_board.ipc` | optional: electrical test | the fab's flying-probe tester |
| `io_board_assembly_top.pdf` | optional: assembly reference | the operator who checks placement |
| `io_board-PTH-drl_map.pdf`, `io_board-NPTH-drl_map.pdf` | optional: drill reference | people |
| `io_board_copper.pdf` | optional: layer reference | people |
| `io_board_schematic.pdf` | optional: DFM questions | the vendor's engineer |
| `io_board_erc.rpt`, `io_board_drc.rpt`, `io_board_drc.json` | your own records | you |

## Gerber files: the board itself

A Gerber file is a 2D drawing of one layer of the board, in a plain-text format (RS-274X)
that every fab reads. These use the newer **Gerber X2** variant, which also records each
file's layer type, so the fab's software can sort them without guessing. The zip holds one
file per layer:

| File | Layer | What it controls |
|---|---|---|
| `io_board-F_Cu.gtl` | top copper | tracks and pads on the top side |
| `io_board-In1_Cu.g1` | inner layer 1 | the GND plane, with a separate island for the isolated ground |
| `io_board-In2_Cu.g2` | inner layer 2 | the +24 V power plane, with a separate island for the isolated 3.3 V |
| `io_board-B_Cu.gbl` | bottom copper | tracks and ground pour underneath |
| `io_board-F_Mask.gts`, `-B_Mask.gbs` | solder mask | where the green coating is **removed** (over pads) |
| `io_board-F_Silkscreen.gto`, `-B_Silkscreen.gbo` | silkscreen | the printed labels |
| `io_board-F_Paste.gtp`, `-B_Paste.gbp` | solder paste | openings in the paste stencil (the bottom one is empty) |
| `io_board-Edge_Cuts.gm1` | outline | the board's shape, cut by a router |
| `io_board-PTH.drl`, `-NPTH.drl` | drills | every hole, plated and non-plated (Excellon format, mm) |
| `io_board-job.gbrjob` | job file | layer order, board size, thickness |

What goes wrong:
- **A layer missing from the zip**, often the outline or the drill file. The vendor's preview shows it straight away.
- **Inner layers in the wrong order.** On a 4-layer board the order is top, In1, In2, bottom. Check that the vendor's preview names `.g1` as layer 2 and `.g2` as layer 3.
- **Solder mask read the wrong way round.** The mask file marks openings, not coating. Pads should show bare in the preview.
- **Drill units.** These drill files are metric, with decimal coordinates. If the preview shows holes scattered or scaled, the units were misread.

## BOM: what to buy

`io_board_BOM.csv` is the parts list, with one line per unique part:

```
Designator,Quantity,Value,Manufacturer,MPN,Footprint,Description
R511 R512,2,4.7k,Yageo,RC0603FR-074K7L,R_0603_1608Metric,...
```

- **Designator:** the parts' names on the board (R511, R512, ...). They must match the placement file exactly.
- **MPN:** the manufacturer part number. This is the field that matters: the assembler buys exactly this part, or asks you to approve a substitute.
- **Value and Footprint** help the assembler spot mistakes, such as an MPN whose package doesn't match the pads.

What goes wrong:
- **Out of stock.** If an MPN is out of stock, the vendor proposes an alternative. Check the alternative's package and ratings against the original's datasheet.
- **Missing DNP marks.** DNP means "do not populate". Mark parts the vendor should leave off; this board has none.
- **Out of date.** The BOM can fall behind the board after a late change. `fab_outputs.py` checks every BOM line against the board before writing anything.

## Placement file: where each part goes

A placement file gives every part's centre, rotation and side, so the machine can place it.
It goes by several names: centroid, pick-and-place, CPL or XYRS. There are two here, with the
same data in different formats:

- **`io_board.XYRS`:** MacroFab's tab-separated format, in mils (1/1000 inch). The origin is the bottom-left corner of the board. Columns: designator, X, Y, rotation, side (1 = top), type (1 = surface-mount, 2 = through-hole), part size, value, footprint, populate flag and MPN. It doubles as MacroFab's BOM.
- **`io_board_pos.csv`:** KiCad's standard position file, in mm. Most other assemblers accept it, sometimes after renaming the column headers; see [vendors.md](vendors.md). It lists only the parts to place. The three fiducials (FID1-3), copper dots the machine's camera uses to line up the board, are in the Gerbers but not in either placement file, because nothing is placed on them.

What goes wrong:
- **Rotation conventions differ.** Different vendors and footprint libraries define 0° differently for some packages. Diodes, ICs and SOT-223 regulators can come out rotated or reversed. Always check the vendor's parts preview: every pin 1 dot, diode bar and polarity mark should land on its silkscreen marking.
- **Wrong origin or units.** Every part lands in the right pattern but shifted off the board. The preview shows this straight away.

## The optional files

- **`io_board.ipc` (IPC-D-356 netlist):** lists which pads should be connected to which. The fab's flying-probe tester checks every bare board against it for shorts and opens. Upload it if the vendor accepts one; it costs nothing and catches fabrication defects.
- **`io_board_assembly_top.pdf`:** the outline and reference of every part, for anyone checking placement by eye. It is also useful when you hand-assemble.
- **Drill maps** (`-drl_map.pdf`): each hole size as a symbol, with a table. They are for people, not machines.
- **`io_board_copper.pdf`:** all four copper layers, one per page.
- **`io_board_schematic.pdf`:** lets the vendor's engineer answer their own polarity and substitution questions.
- **`io_board_erc.rpt`, `io_board_drc.rpt`:** proof that the schematic's electrical rules check and the board's design-rule check passed when the files were made. Keep them with the order.

## Making these files for your own design

In KiCad 10 (other tools have the same items under similar names):

1. **Gerbers:** in the PCB editor, File → Fabrication Outputs → Gerbers. Select the copper, mask, silkscreen, paste and Edge.Cuts layers. Then click Generate Drill Files in the same dialog, and zip the folder.
2. **Placement:** File → Fabrication Outputs → Component Placement, as CSV in mm.
3. **BOM:** from the schematic editor, Tools → Generate BOM, or export one from the PCB editor. Make sure every part has an MPN field.
4. **Netlist and drawings (optional):** IPC-D-356 is under Fabrication Outputs; the PDFs come from File → Plot.

Or script it with `kicad-cli pcb export gerbers|drill|pos|ipcd356|pdf`, the way
[`tools/fab_outputs.py`](../tools/fab_outputs.py) does. Then the files can't drift apart.
