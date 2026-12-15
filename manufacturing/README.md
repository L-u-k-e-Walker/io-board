# Getting a board like this made

This folder explains how to turn a PCB design into boards in your hands. It uses this board as
the worked example, but the steps and file types apply to any design. No prior experience is
assumed.

| Page | What's in it |
|---|---|
| this page | the routes to a finished board, the order of steps, and this board's spec card |
| [files.md](files.md) | every manufacturing file: what it is, who reads it, what goes wrong |
| [vendors.md](vendors.md) | what MacroFab, JLCPCB, PCBWay and OSH Park each want, with this board's files |
| [checklist.md](checklist.md) | checks before you pay, and a bring-up procedure for when the boards arrive |

## Two jobs: fabrication and assembly

A finished board is made in two steps, often by the same company:

1. **Fabrication** makes the bare board: the fibreglass, copper layers, holes, solder mask and
   white printing. The fab works only from the **Gerber** and **drill** files.
2. **Assembly** solders the parts on. The assembler also needs to know which part goes where
   and which way round: a **BOM** (bill of materials, the parts list) and a **placement file**
   (each part's X/Y position, rotation and side; also called a centroid, pick-and-place, CPL or
   XYRS file).

## Three ways to get one

| Route | You send | You get | Good when |
|---|---|---|---|
| **Turnkey assembly** | Gerbers + drills, BOM, placement file | finished boards | you want working hardware with little effort; the assembler buys every part |
| **Partial turnkey / consigned** | the same, plus a box of parts | finished boards | a part is hard to find, or you already own expensive parts such as the Pico |
| **Bare boards** | Gerbers + drills (and optionally a solder-paste stencil) | blank PCBs | you will solder the parts yourself, or you want the cheapest first look at the layout |

For this board, turnkey from MacroFab is the shortest path: the files in [`../fab/`](../fab)
were written in MacroFab's format.

## The steps

1. **Freeze the design.** The design checks must pass: DRC (design rule check) clean, board
   matches schematic. For this board, `tools/fab_outputs.py` won't write the files unless they do.
2. **Generate the files.** Gerbers, drills, BOM and placement file from the same version of the
   board. Old files mixed with new ones is the most common ordering mistake.
3. **Choose a vendor and the board options.** Copy the spec card below into the order form.
4. **Upload and read the vendor's preview.** Every vendor renders your Gerbers. Look at each
   layer, then the parts overlay if they assemble. This is the cheapest place to catch a
   problem; see [checklist.md](checklist.md).
5. **Settle the parts.** The assembler matches each BOM line to a part it can buy. Approve or
   reject every substitution; don't accept a "similar" part for anything in the signal or power
   path without reading its datasheet.
6. **Answer the engineering questions.** A person at the vendor reviews the job (DFM, "design
   for manufacture") and may email questions about polarity, missing parts or tight spacing.
   Reply quickly: the clock usually stops until you do.
7. **Bring the boards up carefully** when they arrive; see [checklist.md](checklist.md).

Start with a small quantity. Assembly has a fixed setup cost, so the first 2-5 boards cost
nearly as much as 10. They are for finding the mistakes that only real hardware shows.
[docs/cost.md](../docs/cost.md) estimates what 10, 100 and 1000 boards cost.

## This board's spec card

Copy these into the vendor's order form.

| Option | Value |
|---|---|
| Layers | **4**: F.Cu (top), In1 (GND plane, split off for the isolated ground), In2 (+24 V plane, split off for the isolated 3.3 V), B.Cu (bottom) |
| Size | 184.1 × 124.1 mm, single board, not panelised |
| Thickness | 1.6 mm |
| Material | FR-4, standard Tg |
| Copper weight | **1 oz (35 µm) on all four layers.** The design assumes it: the inner +24 V plane carries up to 8 A of output current. Many fabs default to 0.5 oz inner copper on 4-layer boards, so select 1 oz inner explicitly. |
| Smallest track / gap | 0.25 mm / 0.2 mm almost everywhere. The minimums are a few 0.187 mm necks at fine-pitch pins and the ADC's own 0.15 mm pad gaps (7.4 / 5.9 mil, standard at every fab) |
| Smallest hole | 0.3 mm drill (vias with a 0.6 mm pad) |
| Holes | 516 plated (0.3-1.3 mm), 4 non-plated 3.2 mm mounting holes |
| Surface finish | ENIG preferred (flat pads suit the 0.5 mm-pitch ADC and 0.65 mm-pitch converter packages); lead-free HASL also works |
| Solder mask, silkscreen | both sides, any colour |
| Special features | none: no impedance control, blind or buried vias, castellations or edge plating |
| Parts | 138 placements, all on the top side: 121 surface-mount, 17 through-hole (15 terminal blocks, the 5 V regulator, the Pico) |
| Unique parts | 37 BOM lines |
