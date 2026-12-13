"""Build the MacroFab package from io_board.kicad_pcb.

Run:  /usr/bin/python3 tools/fab_outputs.py

Writes into fab/:
  io_board_drc.rpt / .json     final DRC (refill zones, schematic parity, all severities);
                               the script stops if anything is reported
  gerbers/                     RS-274X Gerbers with X2 attributes, Protel extensions, gerber
                               job file; Excellon drills (mm, PTH and NPTH separate)
  io_board-*-drl_map.pdf       drill maps (PTH, NPTH), kept out of the zip
  io_board_gerbers.zip         gerbers/ zipped for upload
  io_board.XYRS                MacroFab XYRS: mils, origin = board bottom-left corner,
                               Side 1 = top, Type 1 = SMT / 2 = THT, size = footprint extent
                               without text; rows kept in the previous file's order
  io_board_pos.csv             KiCad position file (mm), for reference
  io_board_BOM.csv             checked against the board (refs, values, MPN, footprint)
  io_board.ipc                 IPC-D-356 netlist for bare-board electrical test
  io_board_assembly_top.pdf    fab layer: part outlines, numbered pads, references
  io_board_copper.pdf          one page per copper layer, for review
"""
import collections
import csv
import json
import pathlib
import shutil
import subprocess
import sys
import zipfile

import pcbnew

import kicad_util as ku

ROOT = ku.PROJECT_DIR
BOARD = ROOT / "io_board.kicad_pcb"
FAB = ROOT / "fab"
GERB = FAB / "gerbers"
GERBER_LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
NM_PER_MIL = 25400.0


def cli(*args):
    r = subprocess.run(["kicad-cli", *map(str, args)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"kicad-cli {' '.join(map(str, args))} failed:\n{r.stdout}\n{r.stderr}")
    return r.stdout


def drc():
    js = FAB / "io_board_drc.json"
    common = ["pcb", "drc", "--refill-zones", "--schematic-parity", "--severity-all"]
    cli(*common, "--format", "json", "-o", js, BOARD)
    cli(*common, "--format", "report", "-o", FAB / "io_board_drc.rpt", BOARD)
    d = json.loads(js.read_text())
    sev = collections.Counter(v["severity"] for v in d["violations"])
    unc, par = len(d["unconnected_items"]), len(d.get("schematic_parity", []))
    print(f"DRC: {dict(sev) or 'no violations'}, unconnected {unc}, schematic parity issues {par}")
    if d["violations"] or unc or par:
        sys.exit("DRC is not clean; fix before generating fab outputs")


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


def board_origin(b):
    xs, ys = [], []
    for d in b.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts:
            for p in (d.GetStart(), d.GetEnd()):
                xs.append(p.x)
                ys.append(p.y)
    return min(xs), max(ys)


def field(fp, name):
    f = fp.GetField(name) if hasattr(fp, "GetField") else None
    if f is None and hasattr(fp, "GetFieldByName"):
        f = fp.GetFieldByName(name)
    return f.GetText() if f is not None else ""


def placeable(fp):
    ref = fp.GetReference()
    return not (ref.startswith("H") or ref.startswith("FID"))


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
    out = FAB / "io_board.XYRS"
    old = {}
    if out.exists():
        for line in out.read_text().splitlines()[1:]:
            cols = line.split("\t")
            old[cols[0]] = cols
    # Keep the previous file's row order so a diff shows only real changes.
    order = {ref: i for i, ref in enumerate(old)}
    rows.sort(key=lambda r: order.get(r[0], len(order)))
    with out.open("w") as f:
        f.write("#Designator\tX-Loc\tY-Loc\tRotation\tSide\tType\tX-Size\tY-Size\tValue\tFootprint\tPopulate\tMPN\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    changed = [r[0] for r in rows if r[0] in old and old[r[0]] != r]
    print(f"XYRS: {len(rows)} parts ({sum(r[5] == '1' for r in rows)} SMT, "
          f"{sum(r[5] == '2' for r in rows)} THT); changed vs previous file: {changed or 'none'}")
    return rows


def bom_check(b):
    """The BOM is maintained by hand (descriptions, manufacturer); verify it against the board."""
    path = FAB / "io_board_BOM.csv"
    with path.open() as f:
        bom = list(csv.DictReader(f))
    in_bom = {}
    for line in bom:
        refs = line["Designator"].split()
        if len(refs) != int(line["Quantity"]):
            sys.exit(f"BOM quantity mismatch on line {line['Designator'][:20]}")
        for r in refs:
            in_bom[r] = line
    problems = []
    board_refs = set()
    for fp in b.GetFootprints():
        if not placeable(fp):
            continue
        ref = fp.GetReference()
        board_refs.add(ref)
        line = in_bom.get(ref)
        if line is None:
            problems.append(f"{ref} missing from BOM")
            continue
        for key, val in (("Value", fp.GetValue()), ("MPN", field(fp, "MPN")),
                         ("Footprint", str(fp.GetFPID().GetLibItemName()))):
            if line[key] != val:
                problems.append(f"{ref} {key}: BOM '{line[key]}' vs board '{val}'")
    extra = set(in_bom) - board_refs
    if extra:
        problems.append(f"BOM refs not on board: {sorted(extra)}")
    print(f"BOM: {len(bom)} lines, {len(in_bom)} refs; "
          f"{'matches the board' if not problems else 'PROBLEMS:'}")
    for p in problems:
        print("  ", p)
    if problems:
        sys.exit("BOM does not match the board")


def other_outputs():
    cli("pcb", "export", "pos", "-o", FAB / "io_board_pos.csv", "--format", "csv", "--units", "mm",
        "--side", "both", BOARD)
    cli("pcb", "export", "ipcd356", "-o", FAB / "io_board.ipc", BOARD)
    # --scale 0 fits the board to the sheet; no frame, its title block would cover a corner.
    cli("pcb", "export", "pdf", "--mode-single", "-o", FAB / "io_board_assembly_top.pdf",
        "-l", "F.Fab,Edge.Cuts", "--sketch-pads-on-fab-layers", "--exclude-value",
        "--black-and-white", "--scale", "0", BOARD)
    cli("pcb", "export", "pdf", "--mode-multipage", "-o", FAB / "io_board_copper.pdf",
        "-l", "F.Cu,In1.Cu,In2.Cu,B.Cu", "--cl", "Edge.Cuts", "--scale", "0", BOARD)
    print("pos, IPC-D-356, assembly and copper PDFs written")


def main():
    drc()
    b = ku.load(BOARD)
    bom_check(b)
    xyrs(b)
    gerbers()
    other_outputs()


if __name__ == "__main__":
    main()
