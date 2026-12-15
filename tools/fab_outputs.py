"""Build the MacroFab package from io_board.kicad_sch and io_board.kicad_pcb.

Run:  /usr/bin/python3 tools/fab_outputs.py

Writes into fab/:
  io_board_erc.rpt             schematic ERC (all severities); the script stops on any violation
  io_board_drc.rpt / .json     final DRC (refill zones, schematic parity, all severities);
                               the script stops if anything is reported
  io_board_BOM.csv             generated from the design model (tools/design.py), then checked
                               line by line against the board (refs, values, MPN, footprint)
  gerbers/                     RS-274X Gerbers with X2 attributes, Protel extensions, gerber
                               job file; Excellon drills (mm, PTH and NPTH separate)
  io_board-*-drl_map.pdf       drill maps (PTH, NPTH), kept out of the zip
  io_board_gerbers.zip         gerbers/ zipped for upload
  io_board.XYRS                MacroFab XYRS: mils, origin = board bottom-left corner,
                               Side 1 = top, Type 1 = SMT / 2 = THT, size = footprint extent
                               without text; rows in reference order
  io_board_pos.csv             KiCad position file (mm), for reference
  io_board.ipc                 IPC-D-356 netlist for bare-board electrical test
  io_board_schematic.pdf       the full KiCad schematic
  io_board_assembly_top.pdf    fab layer: part outlines, numbered pads, references
  io_board_copper.pdf          one page per copper layer, for review
"""
import collections
import csv
import json
import shutil
import subprocess
import sys
import zipfile

import pcbnew

import design as D
import kicad_util as ku

ROOT = ku.PROJECT_DIR
BOARD = ROOT / "io_board.kicad_pcb"
SCH = ROOT / "io_board.kicad_sch"
FAB = ROOT / "fab"
GERB = FAB / "gerbers"
GERBER_LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
NM_PER_MIL = 25400.0
BOM_COLUMNS = ["Designator", "Quantity", "Value", "Manufacturer", "MPN", "Footprint", "Description"]


def cli(*args, ok=(0,)):
    r = subprocess.run(["kicad-cli", *map(str, args)], capture_output=True, text=True)
    if r.returncode not in ok:
        sys.exit(f"kicad-cli {' '.join(map(str, args))} failed:\n{r.stdout}\n{r.stderr}")
    return r.stdout


def erc():
    js = FAB / "io_board_erc.json"
    cli("sch", "erc", "--format", "json", "--severity-all", "-o", js, SCH, ok=(0, 5))
    cli("sch", "erc", "--format", "report", "--severity-all", "-o", FAB / "io_board_erc.rpt", SCH, ok=(0, 5))
    d = json.loads(js.read_text())
    js.unlink()
    n = sum(len(s["violations"]) for s in d["sheets"])
    print(f"ERC: {n or 'no'} violations")
    if n:
        sys.exit("ERC is not clean; see fab/io_board_erc.rpt")


def drc():
    js = FAB / "io_board_drc.json"
    common = ["pcb", "drc", "--refill-zones", "--schematic-parity", "--severity-all"]
    cli(*common, "--format", "json", "-o", js, BOARD, ok=(0, 5))
    cli(*common, "--format", "report", "-o", FAB / "io_board_drc.rpt", BOARD, ok=(0, 5))
    d = json.loads(js.read_text())
    sev = collections.Counter(v["severity"] for v in d["violations"])
    unc, par = len(d["unconnected_items"]), len(d.get("schematic_parity", []))
    print(f"DRC: {dict(sev) or 'no violations'}, unconnected {unc}, schematic parity issues {par}")
    if d["violations"] or unc or par:
        sys.exit("DRC is not clean; fix before generating fab outputs")


def board_origin(b):
    bb = b.GetBoardEdgesBoundingBox()
    return bb.GetX(), bb.GetBottom()


def field(fp, name):
    f = fp.GetField(name)
    return f.GetText() if f is not None else ""


def placeable(fp):
    """Parts the assembler places: not mounting holes or fiducials (board-only footprints)."""
    return not fp.GetAttributes() & pcbnew.FP_BOARD_ONLY


def refkey(ref):
    head = ref.rstrip("0123456789")
    return head, int(ref[len(head):] or 0)


def bom(b, d):
    """Write the BOM from the design model, then check every line against the board."""
    path = FAB / "io_board_BOM.csv"
    rows = D.bom_rows(d)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(BOM_COLUMNS)
        for refs, value, mfr, mpn, fpname, desc in rows:
            w.writerow([" ".join(refs), len(refs), value, mfr, mpn, fpname, desc])
    in_bom = {r: (value, mpn, fpname) for refs, value, mfr, mpn, fpname, desc in rows for r in refs}
    problems = []
    board_refs = set()
    for fp in b.GetFootprints():
        if not placeable(fp):
            continue
        ref = fp.GetReference()
        board_refs.add(ref)
        if ref not in in_bom:
            problems.append(f"{ref} is on the board but not in the BOM")
            continue
        for key, want, got in zip(("Value", "MPN", "Footprint"), in_bom[ref],
                                  (fp.GetValue(), field(fp, "MPN"), str(fp.GetFPID().GetLibItemName()))):
            if want != got:
                problems.append(f"{ref} {key}: BOM '{want}' vs board '{got}'")
    extra = set(in_bom) - board_refs
    if extra:
        problems.append(f"BOM refs not on the board: {sorted(extra, key=refkey)}")
    print(f"BOM: {len(rows)} lines, {len(in_bom)} parts; "
          f"{'matches the board' if not problems else 'PROBLEMS:'}")
    for p in problems:
        print("  ", p)
    if problems:
        sys.exit("BOM does not match the board")


def xyrs(b):
    x0, y1 = board_origin(b)
    rows = []
    for fp in b.GetFootprints():
        if not placeable(fp):
            continue
        p = fp.GetPosition()
        box = fp.GetBoundingBox(False)  # footprint extent without text, as MacroFab's sizes
        smd = bool(fp.GetAttributes() & pcbnew.FP_SMD)
        rows.append([fp.GetReference(),
                     f"{(p.x - x0) / NM_PER_MIL:.2f}", f"{(y1 - p.y) / NM_PER_MIL:.2f}",
                     f"{fp.GetOrientationDegrees() % 360:.0f}",
                     "2" if fp.IsFlipped() else "1", "1" if smd else "2",
                     f"{box.GetWidth() / NM_PER_MIL:.2f}", f"{box.GetHeight() / NM_PER_MIL:.2f}",
                     fp.GetValue(), str(fp.GetFPID().GetLibItemName()),
                     "0" if fp.IsDNP() else "1", field(fp, "MPN")])
    rows.sort(key=lambda r: refkey(r[0]))
    out = FAB / "io_board.XYRS"
    with out.open("w") as f:
        f.write("#Designator\tX-Loc\tY-Loc\tRotation\tSide\tType\tX-Size\tY-Size\tValue\tFootprint\tPopulate\tMPN\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    print(f"XYRS: {len(rows)} parts ({sum(r[5] == '1' for r in rows)} SMT, "
          f"{sum(r[5] == '2' for r in rows)} THT)")
    return rows


def gerbers():
    if GERB.exists():
        shutil.rmtree(GERB)
    GERB.mkdir(parents=True)
    cli("pcb", "export", "gerbers", "-o", f"{GERB}/", "--layers", GERBER_LAYERS,
        "--subtract-soldermask", BOARD)
    cli("pcb", "export", "drill", "-o", f"{GERB}/", "--format", "excellon", "--excellon-units", "mm",
        "--excellon-zeros-format", "decimal", "--excellon-separate-th", "--generate-map",
        "--map-format", "pdf", BOARD)
    # Drill maps are for people; keep them out of the upload so no layer gets mis-assigned.
    for m in GERB.glob("*drl_map*"):
        m.replace(FAB / m.name)
    z = FAB / "io_board_gerbers.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(GERB.iterdir()):
            zf.write(f, f.name)
    print(f"gerbers: {len(list(GERB.iterdir()))} files -> {z.name}")


def other_outputs():
    cli("pcb", "export", "pos", "-o", FAB / "io_board_pos.csv", "--format", "csv", "--units", "mm",
        "--side", "both", "--exclude-dnp", BOARD)
    cli("pcb", "export", "ipcd356", "-o", FAB / "io_board.ipc", BOARD)
    cli("sch", "export", "pdf", "-o", FAB / "io_board_schematic.pdf", SCH)
    # --scale 0 fits the board to the sheet; no frame, its title block would cover a corner.
    cli("pcb", "export", "pdf", "--mode-single", "-o", FAB / "io_board_assembly_top.pdf",
        "-l", "F.Fab,Edge.Cuts", "--sketch-pads-on-fab-layers", "--exclude-value",
        "--black-and-white", "--scale", "0", BOARD)
    cli("pcb", "export", "pdf", "--mode-multipage", "-o", FAB / "io_board_copper.pdf",
        "-l", "F.Cu,In1.Cu,In2.Cu,B.Cu", "--cl", "Edge.Cuts", "--scale", "0", BOARD)
    print("pos, IPC-D-356, schematic, assembly and copper PDFs written")


def main():
    FAB.mkdir(exist_ok=True)
    d = D.build()
    erc()
    drc()
    b = ku.load(BOARD)
    bom(b, d)
    xyrs(b)
    gerbers()
    other_outputs()


if __name__ == "__main__":
    main()
