"""Board layout picture for the README (docs/img/board_layout.png): routed copper on a dark background.

Run (iob env):  python tools/render_layout.py [BOARD] [OUT.png] [--width PX]

Top copper is red and bottom copper blue, with the silkscreen and board outline on top, like
KiCad's own colours. The ground pours on the outer layers are left out of the picture (the board
file is not changed), because they would cover the traces; the inner layers are planes and are
not shown either.
"""
import argparse
import pathlib
import re
import subprocess
import tempfile

import pymupdf
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
POUR_NETS = {"/GND", "/GND_ISO"}
OUTER = {"F.Cu", "B.Cu"}
LAYERS = "B.Cu,F.Cu,F.Silkscreen,Edge.Cuts"
BG = "#10141a"
MARGIN_MM = 3.0


def blocks(text, start):
    """Yield (begin, end) of every top-level s-expression that starts with `start` (e.g. '(zone')."""
    i = 0
    while True:
        i = text.find("\n\t" + start, i)
        if i < 0:
            return
        b = i + 2
        depth, j, quoted = 0, b, False
        while True:
            c = text[j]
            if quoted:
                if c == "\\":
                    j += 1
                elif c == '"':
                    quoted = False
            elif c == '"':
                quoted = True
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        yield b, j + 1
        i = j + 1


def without_pours(text):
    """The board text minus the ground pours on the outer copper layers."""
    cut = []
    for b, e in blocks(text, "(zone"):
        z = text[b:e]
        net = re.search(r'\(net "([^"]*)"\)', z)
        layers = set(re.findall(r'"([FB]\.Cu)"', z.split("(polygon", 1)[0])) | (
            OUTER if '"F&B.Cu"' in z.split("(polygon", 1)[0] else set())
        if net and net.group(1) in POUR_NETS and layers:
            cut.append((b, e))
    out, last = [], 0
    for b, e in cut:
        out.append(text[last:b].rstrip("\t"))
        last = e
    out.append(text[last:])
    return "".join(out), len(cut)


def outline_mm(text):
    """Bounding box of the Edge.Cuts drawings, in mm."""
    xs, ys = [], []
    for b, e in blocks(text, "(gr_"):
        g = text[b:e]
        if '(layer "Edge.Cuts")' not in g:
            continue
        for x, y in re.findall(r"\((?:start|end|mid|center|xy) (-?[\d.]+) (-?[\d.]+)\)", g):
            xs.append(float(x))
            ys.append(float(y))
    return min(xs), min(ys), max(xs), max(ys)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board", nargs="?", default=str(ROOT / "io_board.kicad_pcb"))
    ap.add_argument("out", nargs="?", default=str(ROOT / "docs" / "img" / "board_layout.png"))
    ap.add_argument("--width", type=int, default=2400, help="picture width in pixels")
    a = ap.parse_args()

    text = pathlib.Path(a.board).read_text()
    stripped, n = without_pours(text)
    x0, y0, x1, y1 = outline_mm(text)
    with tempfile.TemporaryDirectory() as td:
        board = pathlib.Path(td) / "layout.kicad_pcb"
        board.write_text(stripped)
        pdf = pathlib.Path(td) / "layout.pdf"
        subprocess.run(["kicad-cli", "pcb", "export", "pdf", "--mode-single", "-o", str(pdf), "-l", LAYERS,
                        "--drill-shape-opt", "2", "--bg-color", BG, str(board)],
                       check=True, capture_output=True)
        page = pymupdf.open(pdf)[0]
        # Plotted at scale 1 with the board origin at the page origin, so nothing exists left of or
        # above (0, 0): render the board's own box and add the margin around the picture afterwards.
        k = 72.0 / 25.4
        cx0, cy0 = max(0.0, x0 - MARGIN_MM), max(0.0, y0 - MARGIN_MM)
        clip = pymupdf.Rect(cx0 * k, cy0 * k, (x1 + MARGIN_MM) * k, (y1 + MARGIN_MM) * k)
        px_mm = a.width / (x1 - x0 + 2 * MARGIN_MM)
        zoom = px_mm / k
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    pad_l = round((cx0 - (x0 - MARGIN_MM)) * px_mm)
    pad_t = round((cy0 - (y0 - MARGIN_MM)) * px_mm)
    canvas = Image.new("RGB", (img.width + pad_l, img.height + pad_t), BG)
    canvas.paste(img, (pad_l, pad_t))
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    canvas.save(a.out, optimize=True)
    print(f"wrote {a.out} ({canvas.width} x {canvas.height}), {n} ground pours left out")


if __name__ == "__main__":
    main()
