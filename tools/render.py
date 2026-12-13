"""Render KiCad board layers to PNG for review.

Usage (iob env):  python tools/render.py BOARD.kicad_pcb OUT.png LAYERS [--dpi N] [--crop x0,y0,x1,y1]
LAYERS is a comma list such as F.Cu,F.Silkscreen,Edge.Cuts. Crop is in board mm.
"""
import argparse, os, subprocess, tempfile
import pymupdf

ap = argparse.ArgumentParser()
ap.add_argument("board"); ap.add_argument("out"); ap.add_argument("layers")
ap.add_argument("--dpi", type=int, default=150)
ap.add_argument("--crop", default=None)
ap.add_argument("--theme", default="")
a = ap.parse_args()

with tempfile.TemporaryDirectory() as td:
    pdf = os.path.join(td, "b.pdf")
    cmd = ["kicad-cli", "pcb", "export", "pdf", "--mode-single", "-o", pdf, "-l", a.layers,
           "--drill-shape-opt", "2", "--bg-color", "#ffffff"]
    if a.theme:
        cmd += ["-t", a.theme]
    subprocess.run(cmd + [a.board], check=True, capture_output=True)
    doc = pymupdf.open(pdf)
    page = doc[0]
    zoom = a.dpi / 72.0
    clip = None
    if a.crop:
        # kicad-cli plots at scale 1 with the board origin at the page origin (A4 page, mm -> pt)
        x0, y0, x1, y1 = (float(v) for v in a.crop.split(","))
        k = 72.0 / 25.4
        clip = pymupdf.Rect(x0 * k, y0 * k, x1 * k, y1 * k)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip)
    pix.save(a.out)
    print(a.out, pix.width, "x", pix.height)
