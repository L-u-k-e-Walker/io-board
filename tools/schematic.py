"""Draw the whole circuit as readable, fully wired schematic sheets (docs/img/schematic_*.svg).

Run:  python3 tools/schematic.py          (any Python 3.11+, needs kicad-cli on PATH)

The KiCad schematic (io_board.kicad_sch) is generated, correct, and joins every part with net
labels, so it is hard to follow. These sheets draw the same circuit with wires, in signal order:

  schematic_1_power_mcu.svg     24 V entry, 5 V regulator, Raspberry Pi Pico, I2C and Qwiic
  schematic_2_current.svg       the 4-20 mA inputs and their ADS1115 ADCs
  schematic_3_voltage.svg       the 0-10 V inputs, their sensor supplies and ADS1115 ADCs
  schematic_4_isolation.svg     the isolated 3.3 V supply and SPI across the barrier
  schematic_5_thermocouples.svg the MAX31856 thermocouple converters (isolated side)
  schematic_6_outputs.svg       the 74AHCT541 gate buffer and the 24 V low-side outputs

Channel counts and references come from the design model (tools/design.py, board.toml).
Every pin the drawing connects is checked against KiCad's own netlist of io_board.kicad_sch:
the script stops without writing anything if a pin is drawn on the wrong net, or a part or a
pin is missing.
"""
import math
import pathlib
import re
import subprocess
import sys
import tempfile

import design as D
import sexpr as S
from diagrams import BLACK, BLUE, GREEN, INK, MUTED, ORANGE, RED, Svg

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCH = ROOT / "io_board.kicad_sch"
OUT = ROOT / "docs" / "img"
PINK = "#ad1457"     # 5 V / 3.3 V rails
PURPLE = "#6a1b9a"   # isolated side
WIRE = 1.8


# ---------------------------------------------------------------- netlist and model

def load_netlist():
    """{(ref, pin): net}, {ref: value}, {(ref, pin): pin name}. Nets lose KiCad's '/'; no-connects -> 'NC'."""
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "sch.net"
        r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                            "-o", str(out), str(SCH)], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"netlist export failed:\n{r.stdout}\n{r.stderr}")
        root = S.parse(out.read_text())[0]
    pins, names = {}, {}
    for n in S.find_all(S.find(root, "nets"), "net"):
        name = S.find(n, "name")[1]
        name = "NC" if name.startswith("unconnected-") else name.lstrip("/")
        for nd in S.find_all(n, "node"):
            key = (S.find(nd, "ref")[1], S.find(nd, "pin")[1])
            pins[key] = name
            pf = S.find(nd, "pinfunction")
            if pf:
                names[key] = pf[1]
    values = {S.find(c, "ref")[1]: S.find(c, "value")[1]
              for c in S.find_all(S.find(root, "components"), "comp")}
    return pins, values, names


PINS, VALUES, PINNAMES = load_netlist()
M = D.build()


def mnet(ref, pin):
    """The model's net on a pin ('NC' if unconnected)."""
    return M.part(ref).pins.get(str(pin)) or "NC"


def pname(ref, pin):
    """Readable pin name from KiCad: V_{IO}_1 -> VIO, ~{CS}_9 -> /CS."""
    s = PINNAMES.get((ref, str(pin)), str(pin))
    s = re.sub(rf"_{re.escape(str(pin))}$", "", s)
    s = re.sub(r"~\{([^}]*)\}", r"/\1", s)
    s = re.sub(r"_\{([^}]*)\}", r"\1", s)
    return s.replace("{", "").replace("}", "")


def pinrow(ref, pin):
    return (pin, pname(ref, pin), mnet(ref, pin))


def R(prefix, base, role, ch):
    return D.ref(prefix, base, role, ch)


SHEETNO = {}          # sheet name -> number, filled in by main() before any sheet is drawn


def sh(*names):
    """Sheet numbers for cross-references, e.g. sh('current', 'voltage') -> '2, 3'."""
    return ", ".join(str(SHEETNO[n]) for n in names if n in SHEETNO)


def head(name, text):
    return f"Schematic {SHEETNO[name]} of {len(SHEETNO)}: {text}"


def fmt(v):
    """Netlist value -> readable value: 120R 0.1% -> 120 Ω 0.1 %, 4.7k -> 4.7 kΩ, 10uF 25V -> 10 µF 25 V."""
    v = re.sub(r"^(\d+(?:\.\d+)?)R\b", r"\1 Ω", v)
    v = re.sub(r"^(\d+(?:\.\d+)?)([kM])\b", r"\1 \2Ω", v)
    v = re.sub(r"(\d)([unp])F", lambda m: f"{m.group(1)} {'µ' if m.group(2) == 'u' else m.group(2)}F", v)
    v = re.sub(r"(\d)V\b", r"\1 V", v)
    v = re.sub(r"^(\d+(?:\.\d+)?)(m?A)\b", r"\1 \2", v)
    return re.sub(r"(\d)%", r"\1 %", v)


def val(ref):
    return fmt(VALUES[ref])


def span(refs):
    """'R101-R108' for a run of references (all with the same value)."""
    refs = list(refs)
    vals = {VALUES[r] for r in refs}
    if len(vals) != 1:
        sys.exit(f"{refs} do not share one value: {vals}")
    return refs[0] if len(refs) == 1 else f"{refs[0]}-{refs[-1]}"


def is_iso(net):
    return M.is_iso_net(net) or net in ("LED_ISO",)


def ncol(net):
    if net in ("+24V", "VIN_RAW", "PWR_LED") or re.fullmatch(r"V\d+_PWR", net):
        return RED
    if net in ("+5V", "+3V3", "VSYS"):
        return PINK
    if net == "GND":
        return BLACK
    if is_iso(net):
        return PURPLE
    if re.fullmatch(r"[IV]\d+_\w+", net):
        return BLUE
    if re.fullmatch(r"(OUT|GATE|GDRV|LED)\d+", net):
        return ORANGE
    return GREEN


# ---------------------------------------------------------------- drawing

class Sch(Svg):
    def __init__(self, w, h, title, sub):
        super().__init__(w, h)
        self.markers = set()
        self.conns = {}
        self.text(w / 2, 34, title, 22, INK, "middle", "bold")
        self.text(w / 2, 58, sub, 14, MUTED, "middle")

    # bookkeeping: what the drawing claims, checked against the netlist at the end
    def conn(self, ref, pin, net):
        key = (ref, str(pin))
        if self.conns.get(key, net) != net:
            sys.exit(f"{key} drawn on both {self.conns[key]} and {net}")
        self.conns[key] = net

    def small(self, x, y, s, anchor="middle", color=MUTED, size=11, weight="normal"):
        self.text(x, y, s, size, color, anchor, weight)

    def wire(self, pts, net):
        self.line(pts, ncol(net), WIRE)

    def junc(self, x, y, net):
        self.dot(x, y, ncol(net), 3.2)

    def gsym(self, x, y, net="GND"):
        """Ground symbol hanging from (x, y): black bars for GND, purple open triangle for GND_ISO."""
        if net == "GND":
            self.line([(x, y), (x, y + 5)], BLACK, WIRE)
            for i, hw in enumerate((10, 6, 2)):
                self.line([(x - hw, y + 5 + i * 4), (x + hw, y + 5 + i * 4)], BLACK, 1.8)
        else:
            self.line([(x, y), (x, y + 5)], PURPLE, WIRE)
            self.add(f"<polygon points='{x - 9},{y + 5} {x + 9},{y + 5} {x},{y + 14}' fill='white' "
                     f"stroke='{PURPLE}' stroke-width='1.8' stroke-linejoin='round'/>")

    def flag(self, x, y, net, up=True, text=None):
        """Power flag: a short stub and a bar with the rail name."""
        d = -1 if up else 1
        c = ncol(net)
        self.line([(x, y), (x, y + 8 * d)], c, WIRE)
        self.line([(x - 8, y + 8 * d), (x + 8, y + 8 * d)], c, 2.2)
        self.text(x, y + 20 * d + (4 if not up else 0), text or net, 12, c, "middle", "bold")

    def tag(self, x, y, net, toward="right", text=None):
        """Net label attached at (x, y), extending left or right."""
        s = text or net
        w = len(s) * 7 + 16
        c = ncol(net)
        if toward == "right":
            pts = [(x, y - 8), (x + w - 8, y - 8), (x + w, y), (x + w - 8, y + 8), (x, y + 8)]
            tx = x + (w - 8) / 2
        else:
            pts = [(x, y - 8), (x - w + 8, y - 8), (x - w, y), (x - w + 8, y + 8), (x, y + 8)]
            tx = x - (w - 8) / 2
        self.add(f"<polygon points='{' '.join(f'{a},{b}' for a, b in pts)}' fill='white' stroke='{c}' stroke-width='1.4'/>")
        self.text(tx, y + 4, s, 11.5, c, "middle", "bold")
        return x + w if toward == "right" else x - w

    def head(self, x, y, ux, uy, color=INK, size=5):
        """Filled arrowhead with its tip at (x, y), pointing along (ux, uy)."""
        px, py = -uy, ux
        pts = [(x, y), (x - size * ux + size * 0.6 * px, y - size * uy + size * 0.6 * py),
               (x - size * ux - size * 0.6 * px, y - size * uy - size * 0.6 * py)]
        self.add(f"<polygon points='{' '.join(f'{a:.1f},{b:.1f}' for a, b in pts)}' fill='{color}'/>")

    def nc(self, x, y):
        for d in (-1, 1):
            self.line([(x - 4, y - 4 * d), (x + 4, y + 4 * d)], MUTED, 1.6)

    def _ends(self, ref, ends):
        for pin, net in ends:
            self.conn(ref, pin, net)

    def _lab(self, x, y, lab, ref, text, half):
        lines = [ref] + ([text] if text else [])
        if lab == "none":
            return
        if lab == "above":
            for i, s in enumerate(reversed(lines)):
                self.small(x, y - half - 4 - i * 13, s, color=INK if s == ref else MUTED)
        elif lab == "below":
            for i, s in enumerate(lines):
                self.small(x, y + half + 13 + i * 13, s, color=INK if s == ref else MUTED)
        else:
            dx = half + 4 if lab == "right" else -half - 4
            anchor = "start" if lab == "right" else "end"
            y0 = y + 4 - (len(lines) - 1) * 6.5
            for i, s in enumerate(lines):
                self.small(x + dx, y0 + i * 13, s, anchor, INK if s == ref else MUTED)

    def res(self, x, y, vert, ref, ends, lab=None, value=True, half=18, text=None):
        self._ends(ref, ends)
        c = INK
        if vert:
            self.add(f"<rect x='{x - 5}' y='{y - 11}' width='10' height='22' fill='white' stroke='{c}' stroke-width='1.6'/>")
            self.line([(x, y - half), (x, y - 11)], c, 1.6)
            self.line([(x, y + 11), (x, y + half)], c, 1.6)
        else:
            self.add(f"<rect x='{x - 11}' y='{y - 5}' width='22' height='10' fill='white' stroke='{c}' stroke-width='1.6'/>")
            self.line([(x - half, y), (x - 11, y)], c, 1.6)
            self.line([(x + 11, y), (x + half, y)], c, 1.6)
        t = text if text is not None else (val(ref) if value else "")
        self._lab(x, y, lab or ("right" if vert else "above"), ref, t, 7 if vert else 6)

    def fuse(self, x, y, ref, ends, lab="above", text=None):
        self._ends(ref, ends)
        self.add(f"<rect x='{x - 12}' y='{y - 5}' width='24' height='10' fill='white' stroke='{INK}' stroke-width='1.6'/>")
        self.line([(x - 18, y), (x + 18, y)], INK, 1.4)
        self._lab(x, y, lab, ref, text if text is not None else val(ref) + " fuse", 6)

    def ptc(self, x, y, ref, ends, lab="above", value=False):
        """Resettable fuse (PTC), horizontal, leads end at x +- 22."""
        self._ends(ref, ends)
        self.add(f"<rect x='{x - 12}' y='{y - 5}' width='24' height='10' fill='white' stroke='{INK}' stroke-width='1.6'/>")
        self.line([(x - 22, y), (x - 12, y)], INK, 1.6)
        self.line([(x + 12, y), (x + 22, y)], INK, 1.6)
        self.line([(x - 13, y + 9), (x + 9, y - 9), (x + 14, y - 9)], INK, 1.3)
        self._lab(x, y, lab, ref, val(ref) if value else "", 9)

    def bead(self, x, y, ref, ends, lab="above"):
        """Ferrite bead, horizontal, leads end at x +- 20."""
        self._ends(ref, ends)
        self.add(f"<rect x='{x - 10}' y='{y - 5}' width='20' height='10' rx='2' fill='{INK}' stroke='{INK}' stroke-width='1.2'/>")
        self.line([(x - 20, y), (x - 10, y)], INK, 1.6)
        self.line([(x + 10, y), (x + 20, y)], INK, 1.6)
        self._lab(x, y, lab, ref, "ferrite", 6)

    def cap(self, x, y, ref, ends, lab="right", value=True, polar=False):
        """Vertical capacitor centred on (x, y); leads end at y +- 15."""
        self._ends(ref, ends)
        self.line([(x, y - 15), (x, y - 3)], INK, 1.6)
        self.line([(x, y + 3), (x, y + 15)], INK, 1.6)
        self.line([(x - 9, y - 3), (x + 9, y - 3)], INK, 2.4)
        self.line([(x - 9, y + 3), (x + 9, y + 3)], INK, 2.4)
        if polar:
            self.small(x - 11, y - 6, "+", "middle", INK, 11, "bold")
        self._lab(x, y, lab, ref, val(ref) if value else "", 11)

    def diode(self, x, y, d, ref, anode, cathode, kind="std", lab=None, value=True, text=None):
        """Diode centred on (x, y), anode -> cathode pointing d (up/down/left/right); leads end at +-15."""
        self._ends(ref, (anode, cathode))
        ux, uy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[d]
        px, py = -uy, ux
        a = (x - 6 * ux, y - 6 * uy)
        k = (x + 6 * ux, y + 6 * uy)
        self.line([(x - 15 * ux, y - 15 * uy), a], INK, 1.6)
        self.line([k, (x + 15 * ux, y + 15 * uy)], INK, 1.6)
        fill = "#c8f0c8" if kind == "led" else "white"
        tri = [(a[0] + 7 * px, a[1] + 7 * py), (a[0] - 7 * px, a[1] - 7 * py), k]
        self.add(f"<polygon points='{' '.join(f'{p:.1f},{q:.1f}' for p, q in tri)}' fill='{fill}' "
                 f"stroke='{INK}' stroke-width='1.6' stroke-linejoin='round'/>")
        b1 = (k[0] + 7 * px, k[1] + 7 * py)
        b2 = (k[0] - 7 * px, k[1] - 7 * py)
        self.line([b1, b2], INK, 2)
        if kind == "schottky":
            self.line([b1, (b1[0] + 3 * ux, b1[1] + 3 * uy), (b1[0] + 3 * ux - 3 * px, b1[1] + 3 * uy - 3 * py)], INK, 1.4)
            self.line([b2, (b2[0] - 3 * ux, b2[1] - 3 * uy), (b2[0] - 3 * ux + 3 * px, b2[1] - 3 * uy + 3 * py)], INK, 1.4)
        elif kind == "tvs":
            self.line([b1, (b1[0] - 3 * ux + 2 * px, b1[1] - 3 * uy + 2 * py)], INK, 1.4)
            self.line([b2, (b2[0] + 3 * ux - 2 * px, b2[1] + 3 * uy - 2 * py)], INK, 1.4)
        elif kind == "led":
            for o in (-4, 3):
                sx, sy = x + o * ux - 8 * px, y + o * uy - 8 * py
                dx, dy = -0.8 * px + 0.6 * ux, -0.8 * py + 0.6 * uy
                ex, ey = sx + 9 * dx, sy + 9 * dy
                self.line([(sx, sy), (ex - 3 * dx, ey - 3 * dy)], GREEN, 1.3)
                self.head(ex, ey, dx, dy, GREEN, 4)
        self._lab(x, y, lab or ("right" if uy else "above"), ref,
                  text if text is not None else (val(ref) if value else ""), 8)

    def clamp(self, x, y, ref, net):
        """BAT54S pair on a horizontal line at y: GND -|>|- net -|>|- +3V3, common pin at x."""
        self.conn(ref, 1, "GND")
        self.conn(ref, 3, net)
        self.conn(ref, 2, "+3V3")
        for cx in (x - 25, x + 25):
            self.add(f"<polygon points='{cx - 6},{y - 7} {cx - 6},{y + 7} {cx + 6},{y}' fill='white' stroke='{INK}' "
                     f"stroke-width='1.6' stroke-linejoin='round'/>")
            self.line([(cx + 6, y - 7), (cx + 6, y + 7)], INK, 2)
            self.line([(cx - 15, y), (cx - 6, y)], INK, 1.6)
            self.line([(cx + 6, y), (cx + 15, y)], INK, 1.6)
        self.wire([(x - 10, y), (x + 10, y)], net)
        self.wire([(x - 40, y), (x - 50, y), (x - 50, y + 2)], "GND")
        self.gsym(x - 50, y + 2)
        self.wire([(x + 40, y), (x + 48, y)], "+3V3")
        self.small(x + 51, y + 4, "+3V3", "start", PINK, 11, "bold")

    def ccr(self, x, y, d, ref, anode, cathode, lab="above"):
        """Constant-current regulator (NSI45030AZ) as a current source: circle with an arrow in the
        direction of current flow; leads end at +-18. Its third pin is not connected."""
        self._ends(ref, (anode, cathode))
        self.conn(ref, 3, "NC")
        ux, uy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[d]
        self.line([(x - 18 * ux, y - 18 * uy), (x - 9 * ux, y - 9 * uy)], INK, 1.6)
        self.line([(x + 9 * ux, y + 9 * uy), (x + 18 * ux, y + 18 * uy)], INK, 1.6)
        self.add(f"<circle cx='{x}' cy='{y}' r='9' fill='white' stroke='{INK}' stroke-width='1.6'/>")
        self.line([(x - 6 * ux, y - 6 * uy), (x + 1 * ux, y + 1 * uy)], INK, 1.6)
        self.head(x + 6 * ux, y + 6 * uy, ux, uy, INK, 6)
        self._lab(x, y, lab, ref, "", 9)

    def mosfet(self, x, y, ref):
        """N-channel MOSFET; gate pin at (x-30, y), drain (x+14, y-24), source (x+14, y+24)."""
        c = INK
        self.line([(x - 30, y), (x - 7, y)], c, 1.6)
        self.line([(x - 7, y - 12), (x - 7, y + 12)], c, 2)
        for y0, y1 in ((-13, -6), (-3, 3), (6, 13)):
            self.line([(x, y + y0), (x, y + y1)], c, 2.4)
        self.line([(x, y - 9), (x + 14, y - 9), (x + 14, y - 24)], c, 1.6)
        self.line([(x, y + 9), (x + 14, y + 9), (x + 14, y + 24)], c, 1.6)
        self.line([(x + 14, y + 9), (x + 14, y), (x + 7, y)], c, 1.6)
        self.head(x + 2, y, -1, 0, c, 6)
        self.add(f"<circle cx='{x + 2}' cy='{y}' r='19' fill='none' stroke='{c}' stroke-width='1.2'/>")
        return (x - 30, y), (x + 14, y - 24), (x + 14, y + 24)

    def ic(self, x, y, w, ref, left=(), right=(), top=(), bottom=(), pitch=24, title=None, sub=None, h=None):
        """Box with pins; each side lists (pin, name, net) or None for a gap; top/bottom entries are
        (dx, pin, name, net). Returns {pin: (x, y)} for the outer end of each pin's stub; 'NC' pins
        are drawn with a cross."""
        rows = max(len(left), len(right))
        h = h or (rows + 1) * pitch
        self.add(f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='3' fill='#fbfbf4' stroke='{INK}' stroke-width='1.8'/>")
        ends = {}

        def pin(px, py, ox, oy, num, name, net):
            ex, ey = px + ox * 20, py + oy * 20
            self.line([(px, py), (ex, ey)], INK, 1.6)
            self.conn(ref, num, net)
            if net == "NC":
                self.nc(ex, ey)
            ends[str(num)] = (ex, ey)
            if ox:
                self.small(px + ox * 10, py - 4, str(num), "middle", MUTED, 10)
                self.text(px - ox * 5, py + 4, name, 11, INK, "end" if ox > 0 else "start")
            else:
                self.small(px + 9, py + oy * 13, str(num), "start", MUTED, 10)
                self.text(px, py - oy * 8 + (4 if oy < 0 else 0), name, 11, INK, "middle")

        for i, p in enumerate(left):
            if p:
                pin(x, y + pitch * (i + 1), -1, 0, *p)
        for i, p in enumerate(right):
            if p:
                pin(x + w, y + pitch * (i + 1), 1, 0, *p)
        for px, *p in top:
            pin(x + px, y, 0, -1, *p)
        for px, *p in bottom:
            pin(x + px, y + h, 0, 1, *p)
        cx = x + w / 2
        self.text(cx, y + h / 2 - 8, ref, 14, INK, "middle", "bold")
        if title:
            self.text(cx, y + h / 2 + 9, title, 12, INK, "middle")
        if sub:
            self.text(cx, y + h / 2 + 25, sub, 11, MUTED, "middle")
        return ends

    def terminal(self, x, y, ref, pins, gap, side="right", mark_size=12):
        """Screw terminal: pins = ((pin, mark, net), ...) top to bottom, gap px apart. Returns stub ends."""
        h = gap * (len(pins) - 1) + 24
        self.add(f"<rect x='{x}' y='{y - 12}' width='22' height='{h}' rx='2' fill='#e6f4ea' stroke='#1e5631' stroke-width='1.6'/>")
        ends = []
        d = 1 if side == "right" else -1
        bx = x + 22 if side == "right" else x
        for i, (num, mark, net) in enumerate(pins):
            py = y + gap * i
            self.conn(ref, num, net)
            self.add(f"<circle cx='{x + 11}' cy='{py}' r='5' fill='#e8e8e8' stroke='#555' stroke-width='1.2'/>")
            self.line([(bx, py), (bx + 14 * d, py)], INK, 1.6)
            self.small(bx + 7 * d, py - 4, str(num), "middle", MUTED, 10)
            if mark:
                self.small(x - 5 * d + (22 if d < 0 else 0), py + 4, mark, "end" if d > 0 else "start",
                           ncol(net), mark_size, "bold")
            ends.append((bx + 14 * d, py))
        return ends

    def barrier(self, x0, x1, y0, y1, text=None):
        self.add(f"<rect x='{x0}' y='{y0}' width='{x1 - x0}' height='{y1 - y0}' fill='#f3e5f5' "
                 f"stroke='{PURPLE}' stroke-width='1.2' stroke-dasharray='6 4'/>")
        if text:
            self.text((x0 + x1) / 2, y0 - 8, text, 12, PURPLE, "middle", "bold")

    def notes(self, x, y, w, title, rows, foot=(), key_w=70):
        h = 44 + 24 * len(rows) + 18 * len(foot) + 8
        self.box(x, y, w, h, fill="#f7f9fb", stroke="#cbd2d9", r=6, width=1.2)
        self.text(x + 14, y + 26, title, 13, INK, weight="bold")
        for i, (net, what) in enumerate(rows):
            yy = y + 52 + i * 24
            self.text(x + 16, yy, net, 12, ncol(net.split()[0]), weight="bold")
            self.text(x + 16 + key_w, yy, what, 12, INK)
        for i, s in enumerate(foot):
            self.text(x + 14, y + 52 + 24 * len(rows) + i * 18, s, 11.5, MUTED)
        return y + h


# ---------------------------------------------------------------- sheet 1: power, Pico, I2C

GPIO_ROLE = [
    (r"CS(\d+)", lambda m: f"thermocouple {m[1]} chip select"),
    (r"SCK", lambda m: "SPI0 clock, thermocouples"),
    (r"MOSI", lambda m: "SPI0 data out, thermocouples"),
    (r"MISO", lambda m: "SPI0 data in, thermocouples"),
    (r"DRV(\d+)", lambda m: f"output {m[1]} on/off"),
    (r"OE_N", lambda m: "outputs enable, low = live"),
    (r"ALERT(\d+)", lambda m: f"ADC U50{m[1]} result ready"),
    (r"SDA", lambda m: "I²C0 data, ADCs + Qwiic"),
    (r"SCL", lambda m: "I²C0 clock, ADCs + Qwiic"),
]


def gpio_role(net):
    for pat, f in GPIO_ROLE:
        m = re.fullmatch(pat, net)
        if m:
            return f(m)
    return ""


def sheet_power_mcu():
    s = Sch(1240, 900, head("power_mcu", "power entry, 5 V regulator, Raspberry Pi Pico and I²C"),
            "Drawn from the design model; every connection checked against the KiCad netlist")
    s.text(40, 98, "24 V power entry and 5 V regulator", 15, INK, weight="bold")
    rail = 150
    p1, p2 = s.terminal(70, rail, "J1", ((1, "+", "VIN_RAW"), (2, "−", "GND")), 60)
    s.small(60, rail + 26, "J1", "end", INK, 12, "bold")
    s.small(60, rail + 40, "24 V IN", "end")
    s.wire([p1, (116, rail)], "VIN_RAW")
    s.fuse(134, rail, "F1", ((1, "VIN_RAW"), (2, "+24V")))
    s.wire([p2, (116, p2[1]), (116, p2[1] + 4)], "GND")
    s.gsym(116, p2[1] + 4)
    s.wire([(152, rail), (520, rail)], "+24V")
    for x in (190, 280, 370):
        s.junc(x, rail, "+24V")
        s.wire([(x, rail), (x, rail + 22)], "+24V")
        s.wire([(x, rail + 52), (x, rail + 60)], "GND")
        s.gsym(x, rail + 60)
    s.diode(190, rail + 37, "up", "D1", (2, "GND"), (1, "+24V"), "tvs")
    s.cap(280, rail + 37, "C1", ((1, "+24V"), (2, "GND")), polar=True)
    s.cap(370, rail + 37, "C2", ((1, "+24V"), (2, "GND")))
    # 24 V indicator
    s.junc(455, rail, "+24V")
    s.wire([(455, rail), (455, rail + 22)], "+24V")
    s.diode(455, rail + 37, "down", "D3", (2, "+24V"), (1, "PWR_LED"), "led", lab="right", text="24 V on")
    s.res(455, rail + 76, True, "R1", ((1, "PWR_LED"), (2, "GND")), half=24)
    s.gsym(455, rail + 100)
    s.flag(505, rail, "+24V")
    s.small(505, rail - 34, f"to sheets {sh('current', 'voltage', 'outputs')}", "middle", RED)
    s.junc(505, rail, "+24V")
    reg = s.ic(540, rail - 24, 130, "PS1", left=[(1, "IN", "+24V")], right=[(3, "OUT", "+5V")],
               bottom=[(65, 2, "GND", "GND")], title=val("PS1"), sub="5 V, 1 A", h=96)
    gx, gy = reg["2"]
    s.gsym(gx, gy)
    s.wire([reg["3"], (880, rail)], "+5V")
    s.junc(730, rail, "+5V")
    s.wire([(730, rail), (730, rail + 22)], "+5V")
    s.cap(730, rail + 37, "C3", ((1, "+5V"), (2, "GND")))
    s.gsym(730, rail + 52)
    s.junc(815, rail, "+5V")
    s.flag(815, rail, "+5V")
    s.small(815, rail - 34, f"to sheets {sh('isolation', 'outputs')}", "middle", PINK)
    s.wire([(880, rail), (880, rail + 22)], "+5V")
    s.diode(880, rail + 37, "down", "D2", (2, "+5V"), (1, "VSYS"), "schottky")

    # ---- Pico
    s.text(40, 318, "Raspberry Pi Pico", 15, INK, weight="bold")
    s.small(40, 336, "USB (micro-B on the module) goes to the PC", "start")
    px, top = 480, 344
    pins = s.ic(px, top, 190, "U1", left=[pinrow("U1", p) for p in range(1, 21)],
                right=[pinrow("U1", p) for p in range(40, 20, -1)],
                title="Raspberry Pi Pico", sub="RP2040", pitch=24)
    for p, (ex, ey) in pins.items():
        net = mnet("U1", p)
        side = -1 if ex < px else 1
        if net == "GND":
            s.wire([(ex, ey), (ex + 16 * side, ey), (ex + 16 * side, ey + 2)], "GND")
            s.gsym(ex + 16 * side, ey + 2)
        elif net in ("NC", "VSYS", "+3V3", "SDA", "SCL"):
            continue
        else:
            s.tag(ex, ey, net, "left" if side < 0 else "right")
    vx, vy = pins["39"]
    s.wire([(880, rail + 52), (880, vy), (vx, vy)], "VSYS")
    s.small(886, (rail + 52 + vy) / 2, "VSYS", "start", PINK, 11, "bold")
    tx, ty = pins["36"]
    s.wire([(tx, ty), (840, ty)], "+3V3")
    s.tag(840, ty, "+3V3", "right")
    s.small(840, ty + 24, "to the ADCs, I²C and CS pull-ups,", "start", PINK)
    s.small(840, ty + 37, "and the isolators' logic side", "start", PINK)

    # ---- I2C: pull-ups and the Qwiic connector
    sda, scl = pins[str(D.PICO_GP_PIN[[g for g, n in M.gpio.items() if n == "SDA"][0]])], \
        pins[str(D.PICO_GP_PIN[[g for g, n in M.gpio.items() if n == "SCL"][0]])]
    upper, lower = sorted((("SDA", sda), ("SCL", scl)), key=lambda t: t[1][1])
    qx = 1000
    s.wire([upper[1], (qx - 14, upper[1][1])], upper[0])
    s.wire([lower[1], (qx - 14, lower[1][1])], lower[0])
    pu = {"SDA": "R511", "SCL": "R512"}
    x_up, x_dn = 780, 830
    s.junc(x_up, upper[1][1], upper[0])
    s.res(x_up, upper[1][1] - 24, True, pu[upper[0]], ((1, upper[0]), (2, "+3V3")), lab="left", half=24)
    s.flag(x_up, upper[1][1] - 48, "+3V3", up=True)
    s.junc(x_dn, lower[1][1], lower[0])
    s.res(x_dn, lower[1][1] + 24, True, pu[lower[0]], ((1, lower[0]), (2, "+3V3")), lab="right", half=24)
    s.flag(x_dn, lower[1][1] + 48, "+3V3", up=False)
    if M.qwiic:
        qy = upper[1][1]
        order = [(4, "", "SCL"), (3, "", "SDA"), (2, "", "+3V3"), (1, "", "GND")]
        if upper[0] == "SDA":
            order[0], order[1] = (3, "", "SDA"), (4, "", "SCL")
        ends = s.terminal(qx, qy, "J501", order, 24, side="left")
        s.small(qx + 30, qy + 4, "J501", "start", INK, 12, "bold")
        s.small(qx + 30, qy + 18, "Qwiic / STEMMA QT", "start", MUTED)
        s.small(qx + 30, qy + 31, "3.3 V I²C expansion", "start", MUTED)
        (e3, e4) = ends[2], ends[3]
        s.tag(e3[0], e3[1], "+3V3", "left")
        s.wire([e4, (e4[0] - 20, e4[1]), (e4[0] - 20, e4[1] + 2)], "GND")
        s.gsym(e4[0] - 20, e4[1] + 2)
    s.small(1085, lower[1][1] + 72, "SDA and SCL also run to the", "middle", GREEN)
    s.small(1085, lower[1][1] + 86, f"ADCs (sheets {sh('current', 'voltage')})", "middle", GREEN)

    # ---- GPIO map
    gx0, gy0 = 30, 372
    s.text(gx0, gy0, f"GPIO map ({len(M.gpio)} of 26 used)", 13, INK, weight="bold")
    for i, (g, net) in enumerate(M.gpio.items()):
        yy = gy0 + 22 + i * 17.5
        s.text(gx0, yy, f"GP{g}", 11.5, INK, weight="bold")
        s.text(gx0 + 40, yy, f"pin {D.PICO_GP_PIN[g]}", 11, MUTED)
        s.text(gx0 + 88, yy, net, 11.5, ncol(net), weight="bold")
        s.text(gx0 + 148, yy, gpio_role(net), 11, INK)

    # ---- connections to other sheets
    adc_sheets = sh("current", "voltage")
    rows = [("+24V", f"loops, supplies, loads ({sh('current', 'voltage', 'outputs')})"),
            ("+5V", f"DC-DC, gate buffer ({sh('isolation', 'outputs')})"),
            ("+3V3", f"ADCs, isolators ({sh('current', 'voltage', 'isolation')})"),
            ("SDA SCL", f"ADCs ({adc_sheets})")]
    if M.alerts and M.adcs:
        rows.append(("ALERT1", f"… ALERT{len(M.adcs)}: ADCs ({adc_sheets})"))
    if M.n_tc:
        rows.append(("SCK MOSI", f"MISO, CS1-{M.n_tc}: isolators ({sh('isolation')})"))
    if M.n_out:
        rows.append(("DRV1", f"… DRV{M.n_out}, OE_N: buffer ({sh('outputs')})"))
    s.notes(960, 84, 270, "Connections to the other sheets", rows,
            foot=("Labels with the same name are connected.", "× = pin not connected."), key_w=78)
    return s


# ---------------------------------------------------------------- sheets 2, 3: analog inputs

def adc_block(s, adc, ytop, h, ain_y):
    """ADS1115 box at x 720-890; AIN pins at the given y's; supply / bus pins on the right."""
    ref, k = adc["ref"], int(adc["ref"][1:]) - 500
    s.ic(720, ytop - 12, 170, ref, h=h, title=val(ref), sub=f"I²C address 0x{adc['addr']:02X}")
    for j, yb in enumerate(ain_y):
        pin = str(4 + j)
        net = mnet(ref, pin)
        s.conn(ref, pin, net)
        s.line([(700, yb), (720, yb)], INK, 1.6)
        s.small(710, yb - 4, pin, "middle", MUTED, 10)
        s.text(725, yb + 4, f"AIN{j}", 11, INK)
        if net == "GND":                      # unused input, tied to ground
            s.wire([(700, yb), (690, yb), (690, yb + 2)], "GND")
            s.gsym(690, yb + 2)
    rows = [("8", "VDD"), ("2", "ALERT/RDY"), ("9", "SDA"), ("10", "SCL"), ("1", "ADDR"), ("3", "GND")]
    py = {}
    for i, (pin, name) in enumerate(rows):
        y = ytop + 14 + i * 34
        py[pin] = y
        net = mnet(ref, pin)
        s.conn(ref, pin, net)
        s.line([(890, y), (910, y)], INK, 1.6)
        s.small(900, y - 4, pin, "middle", MUTED, 10)
        s.text(885, y + 4, name, 11, INK, "end")
        if pin == "8":
            s.wire([(910, y), (1150, y)], net)
            s.junc(1100, y, net)
            s.wire([(1100, y), (1100, y + 8)], net)
            s.cap(1100, y + 23, f"C{500 + k}", ((1, "+3V3"), (2, "GND")), lab="right", value=False)
            s.gsym(1100, y + 38)
            s.tag(1150, y, net, "right")
        elif pin == "2" and net != "NC":
            s.wire([(910, y), (1000, y)], net)
            s.tag(1000, y, net, "right")
        elif net == "GND":
            s.wire([(910, y), (924, y), (924, y + 2)], net)
            s.gsym(924, y + 2)
        elif net != "NC":
            s.tag(910, y, net, "right")
    if adc["alert"]:
        rx = 975
        s.junc(rx, py["8"], "+3V3")
        s.junc(rx, py["2"], adc["alert"])
        s.res(rx, (py["8"] + py["2"]) / 2, True, f"R{500 + k}", ((2, "+3V3"), (1, adc["alert"])),
              lab="right", value=False, half=17)


def sheet_current():
    n = M.n_cur
    pitch, gpitch, y0 = 60, 270, 186
    adcs = [a for a in M.adcs if a["kind"] == "cur"]
    H = y0 + gpitch * len(adcs) + 30
    s = Sch(1240, H, head("current", f"the {n} 4-20 mA inputs and their ADS1115 ADCs"),
            "Each channel: 24 V through a 30 mA limiter to the transmitter, back through a second limiter into a 120 Ω shunt")
    chs = range(1, n + 1)
    hi = [R("D", 100, 0, c) for c in chs]
    lo = [R("D", 100, 1, c) for c in chs]
    sh = [R("R", 100, 0, c) for c in chs]
    ser = [R("R", 100, 1, c) for c in chs]
    cf = [R("C", 100, 0, c) for c in chs]
    cl = [R("D", 100, 2, c) for c in chs]
    pull = [f"R{500 + int(a['ref'][1:]) - 500}" for a in adcs if a["alert"]]
    dec = [f"C{500 + int(a['ref'][1:]) - 500}" for a in adcs]
    s.text(620, 94, f"{span(hi)} and {span(lo)}: {val(hi[0])} 30 mA current regulators   ·   "
           f"{span(sh)}: {val(sh[0])} shunts   ·   {span(ser)}: {val(ser[0])}   ·   {span(cf)}: {val(cf[0])}", 13, INK, "middle")
    s.text(620, 114, f"{span(cl)}: {val(cl[0])} clamps to 0 V / 3.3 V   ·   {', '.join(dec)}: {val(dec[0])}"
           + (f"   ·   {', '.join(pull)}: {val(pull[0])} pull-ups" if pull else "")
           + "   ·   4 mA → 0.48 V, 20 mA → 2.40 V at the ADC", 13, INK, "middle")
    s.text(40, 150, "FIELD", 12, MUTED, weight="bold")
    s.text(805, 150, "ADC", 12, MUTED, "middle", "bold")
    for g, adc in enumerate(adcs):
        ytop = y0 + g * gpitch
        adc_block(s, adc, ytop, 3 * pitch + 26 + 24, [ytop + r * pitch + 26 for r in range(4)])
        for r, inp in enumerate(adc["inputs"]):
            if not inp:
                continue
            ch = inp[1]
            yt = ytop + r * pitch
            yb = yt + 26
            P, N, SH, A = f"I{ch}_P", f"I{ch}_N", f"I{ch}_SH", f"I{ch}_ADC"
            j = R("J", 100, 0, ch)
            pl, pi = s.terminal(68, yt, j, ((2, "+", P), (1, "−", N)), 26)
            s.small(50, yt + 9, f"I{ch}", "end", BLUE, 13, "bold")
            s.small(50, yt + 23, j, "end", MUTED, 11)
            s.wire([pl, (132, yt)], P)
            s.ccr(150, yt, "left", R("D", 100, 0, ch), (1, "+24V"), (2, P))
            s.wire([(168, yt), (190, yt)], "+24V")
            s.tag(190, yt, "+24V", "right")
            s.wire([pi, (242, yb)], N)
            s.ccr(260, yb, "right", R("D", 100, 1, ch), (1, N), (2, SH), lab="below")
            s.wire([(278, yb), (378, yb)], SH)
            s.junc(320, yb, SH)
            s.res(320, yb + 18, True, R("R", 100, 0, ch), ((1, SH), (2, "GND")), value=False)
            s.gsym(320, yb + 36)
            s.res(400, yb, False, R("R", 100, 1, ch), ((2, SH), (1, A)), value=False, half=22)
            s.wire([(422, yb), (700, yb)], A)
            s.junc(460, yb, A)
            s.cap(460, yb + 15, R("C", 100, 0, ch), ((1, A), (2, "GND")), lab="left", value=False)
            s.gsym(460, yb + 30)
            s.junc(560, yb, A)
            s.wire([(560, yb), (560, yb + 18)], A)
            s.clamp(560, yb + 18, R("D", 100, 2, ch), A)
            s.small(650, yb + 22, R("D", 100, 2, ch), "start", INK, 11)
            s.small(640, yb - 5, A, "middle", BLUE, 10)
    s.text(620, H - 12, "Pin 3 of each NSI45030AZ is not connected.  Labels with the same name are connected; "
           "+24V, +3V3, SDA, SCL and the ALERT lines come from sheet 1.", 12, MUTED, "middle")
    return s


def sheet_voltage():
    n = M.n_volt
    pitch, y0 = 72, 186
    gpitch = 4 * pitch + 26
    adcs = [a for a in M.adcs if a["kind"] == "volt"]
    H = y0 + gpitch * len(adcs) + 30
    s = Sch(1240, H, head("voltage", f"the {n} 0-10 V inputs, their sensor supplies and ADS1115 ADCs"),
            "Each channel: +24 V to the sensor through a resettable fuse; its 0-10 V signal divided to 0-2.5 V for the ADC")
    chs = range(1, n + 1)
    ptc = [R("F", 200, 0, c) for c in chs]
    top = [R("R", 200, 0, c) for c in chs]
    bot = [R("R", 200, 1, c) for c in chs]
    ser = [R("R", 200, 2, c) for c in chs]
    cf = [R("C", 200, 0, c) for c in chs]
    cl = [R("D", 200, 0, c) for c in chs]
    pull = [f"R{500 + int(a['ref'][1:]) - 500}" for a in adcs if a["alert"]]
    dec = [f"C{500 + int(a['ref'][1:]) - 500}" for a in adcs]
    s.text(620, 94, f"{span(ptc)}: {val(ptc[0])} resettable fuses   ·   {span(top)}: {val(top[0])} and {span(bot)}: "
           f"{val(bot[0])} dividers   ·   {span(ser)}: {val(ser[0])}   ·   {span(cf)}: {val(cf[0])}", 13, INK, "middle")
    s.text(620, 114, f"{span(cl)}: {val(cl[0])} clamps   ·   {', '.join(dec)}: {val(dec[0])}"
           + (f"   ·   {', '.join(pull)}: {val(pull[0])} pull-ups" if pull else "")
           + "   ·   10 V → 2.496 V at the ADC (±4.096 V range)", 13, INK, "middle")
    s.text(40, 150, "FIELD", 12, MUTED, weight="bold")
    s.text(805, 150, "ADC", 12, MUTED, "middle", "bold")
    for g, adc in enumerate(adcs):
        ytop = y0 + g * gpitch
        adc_block(s, adc, ytop, 3 * pitch + 22 + 24 + 12, [ytop + r * pitch + 22 for r in range(4)])
        for r, inp in enumerate(adc["inputs"]):
            if not inp:
                continue
            ch = inp[1]
            yt = ytop + r * pitch
            ys = yt + 22
            PWR, SIG, DIV, A = f"V{ch}_PWR", f"V{ch}_SIG", f"V{ch}_DIV", f"V{ch}_ADC"
            j = R("J", 200, 0, ch)
            pp, ps, pg = s.terminal(90, yt, j, ((1, "24V", PWR), (2, "SIG", SIG), (3, "0V", "GND")), 22,
                                    mark_size=10)
            s.small(48, yt + 15, f"V{ch}", "end", BLUE, 13, "bold")
            s.small(48, yt + 29, j, "end", MUTED, 11)
            # sensor supply
            s.wire([pp, (150, yt)], PWR)
            s.ptc(172, yt, R("F", 200, 0, ch), ((2, PWR), (1, "+24V")))
            s.wire([(194, yt), (214, yt)], "+24V")
            s.tag(214, yt, "+24V", "right")
            # signal: divider, series resistor, filter, clamp
            s.wire([ps, (256, ys)], SIG)
            s.res(278, ys, False, R("R", 200, 0, ch), ((1, SIG), (2, DIV)), lab="below", value=False, half=22)
            s.wire([(300, ys), (378, ys)], DIV)
            s.junc(336, ys, DIV)
            s.res(336, ys + 18, True, R("R", 200, 1, ch), ((1, DIV), (2, "GND")), value=False)
            s.gsym(336, ys + 36)
            s.res(400, ys, False, R("R", 200, 2, ch), ((2, DIV), (1, A)), value=False, half=22)
            s.wire([(422, ys), (700, ys)], A)
            s.junc(460, ys, A)
            s.cap(460, ys + 15, R("C", 200, 0, ch), ((1, A), (2, "GND")), lab="left", value=False)
            s.gsym(460, ys + 30)
            s.junc(560, ys, A)
            s.wire([(560, ys), (560, ys + 18)], A)
            s.clamp(560, ys + 18, R("D", 200, 0, ch), A)
            s.small(650, ys + 22, R("D", 200, 0, ch), "start", INK, 11)
            s.small(640, ys - 5, A, "middle", BLUE, 10)
            # sensor return
            s.wire([pg, (140, pg[1]), (140, pg[1] + 2)], "GND")
            s.gsym(140, pg[1] + 2)
    s.text(620, H - 12, "Terminal: 24V = sensor supply out, SIG = 0-10 V signal in, 0V = sensor return.  "
           "+24V, +3V3, SDA, SCL and the ALERT lines come from sheet 1.", 12, MUTED, "middle")
    return s


# ---------------------------------------------------------------- sheet 4: isolation

def sheet_isolation():
    isos = sorted({u for u, _, _ in M.iso_cs.values()} - {"U601"})
    H = 470 + 270 * len(isos) + 40
    s = Sch(1240, H, head("isolation", "isolated 3.3 V supply and SPI across the isolation barrier"),
            "ISOW7741: 4 data channels and a 0.55 W DC-DC converter in one package; ISO6740: four more chip selects")
    bx0, bx1 = 600, 640
    s.barrier(bx0, bx1, 130, H - 40, "ISOLATION BARRIER  (5 kVrms parts, 4.5 mm copper-free strip on the board)")
    s.text(300, 150, "Pico side: GND, +3V3, +5V", 13, INK, "middle", "bold")
    s.text(940, 150, "Isolated side: GND_ISO, +3V3_ISO", 13, PURPLE, "middle", "bold")
    # ---- U601 ISOW7741
    top, pitch = 168, 26
    u = "U601"
    left = [pinrow(u, p) for p in range(1, 11)]
    right = [pinrow(u, p) for p in range(20, 10, -1)]
    pins = s.ic(530, top, 180, u, left=left, right=right, pitch=pitch, title=val(u), sub="data + power")
    for p, (ex, ey) in pins.items():
        net = mnet(u, p)
        side = -1 if ex < 600 else 1
        if p in ("6", "10"):
            s.wire([(ex, ey), (ex - 16, ey), (ex - 16, ey + 2)], "GND")
            s.gsym(ex - 16, ey + 2)
        elif p == "15":
            s.wire([(ex, ey), (ex + 16, ey), (ex + 16, ey + 2)], net)
            s.gsym(ex + 16, ey + 2, net)
        elif p in ("8", "9", "11", "12", "1", "20"):
            continue                         # drawn below
        else:
            s.tag(ex, ey, net, "left" if side < 0 else "right")
    # VIO and VDD: flags; EN/FLT pull-up
    x, y = pins["1"]
    s.wire([(x, y), (x - 20, y)], "+3V3")
    s.flag(x - 20, y, "+3V3")
    x, y = pins["9"]
    s.wire([(x, y), (x - 20, y)], "+5V")
    s.tag(x - 20, y, "+5V", "left")
    s.small(x - 66, y + 4, f"from PS1 (sheet {sh('power_mcu')})", "end", PINK)
    x, y = pins["8"]
    s.wire([(x, y), (440, y)], "ISO_EN")
    s.res(418, y, False, "R621", ((1, "ISO_EN"), (2, "+3V3")), half=22, value=False, lab="above")
    s.wire([(396, y), (386, y)], "+3V3")
    s.tag(386, y, "+3V3", "left")
    s.small(332, y + 4, "EN/FLT high = DC-DC on", "end", GREEN)
    # isolated side: VISOIN flag, VISOOUT filter network
    x, y = pins["20"]
    s.wire([(x, y), (x + 20, y)], "+3V3_ISO")
    s.flag(x + 20, y, "+3V3_ISO")
    (x12, y12), (x11, y11) = pins["12"], pins["11"]
    bus = y11 + 40                                    # GND_ISO_RAW bus
    s.wire([(x11, y11), (x11 + 26, y11), (x11 + 26, bus)], "GND_ISO_RAW")
    s.wire([(x12, y12), (1020, y12)], "VISO_RAW")
    s.small(837, y12 - 5, "VISO_RAW", "middle", PURPLE, 10)
    for cx, ref in ((795, "C605"), (880, "C606"), (960, "C607")):
        s.junc(cx, y12, "VISO_RAW")
        s.wire([(cx, y12), (cx, y12 + 8)], "VISO_RAW")
        s.cap(cx, y12 + 23, ref, ((1, "VISO_RAW"), (2, "GND_ISO_RAW")), lab="right")
        s.wire([(cx, y12 + 38), (cx, bus)], "GND_ISO_RAW")
        s.junc(cx, bus, "GND_ISO_RAW")
    s.wire([(x11 + 26, bus), (1020, bus)], "GND_ISO_RAW")
    s.junc(x11 + 26, bus, "GND_ISO_RAW")
    s.small(x11 + 30, bus + 14, "GND_ISO_RAW", "start", PURPLE, 10)
    s.bead(1040, y12, "FB601", ((1, "VISO_RAW"), (2, "+3V3_ISO")))
    s.bead(1040, bus, "FB602", ((1, "GND_ISO_RAW"), (2, "GND_ISO")), lab="below")
    s.wire([(1060, y12), (1210, y12)], "+3V3_ISO")
    s.wire([(1060, bus), (1160, bus)], "GND_ISO")
    for cx, ref, lab in ((1085, "C608", "left"), (1130, "C609", "right")):
        s.junc(cx, y12, "+3V3_ISO")
        s.wire([(cx, y12), (cx, y12 + 8)], "+3V3_ISO")
        s.cap(cx, y12 + 23, ref, ((1, "+3V3_ISO"), (2, "GND_ISO")), lab=lab, value=False)
        s.wire([(cx, y12 + 38), (cx, bus)], "GND_ISO")
        s.junc(cx, bus, "GND_ISO")
    s.wire([(1160, bus), (1160, bus + 2)], "GND_ISO")
    s.gsym(1160, bus + 2, "GND_ISO")
    s.junc(1175, y12, "+3V3_ISO")
    s.flag(1175, y12, "+3V3_ISO", up=True)
    # isolated-side LED
    s.wire([(1210, y12), (1210, y12 + 70)], "+3V3_ISO")
    s.diode(1210, y12 + 85, "down", "D601", (2, "+3V3_ISO"), (1, "LED_ISO"), "led", lab="left", text="ISO on")
    s.res(1210, y12 + 124, True, "R622", ((1, "LED_ISO"), (2, "GND_ISO")), half=24, lab="left")
    s.gsym(1210, y12 + 148, "GND_ISO")
    for i, line in enumerate(("C605-C607 at VISOOUT, the ferrite beads and C608 at",
                              "VISOIN are TI's recommended filter for the integrated",
                              "DC-DC converter.  VSEL tied to GND2 selects 3.3 V.")):
        s.small(900, top + 11 * pitch + 280 + i * 15, line, "start", MUTED)
    # ---- ISO6740s for chip selects 2..n
    y = top + 11 * pitch + 70
    for u in isos:
        lp = [pinrow(u, p) for p in range(1, 9)]
        rp = [pinrow(u, p) for p in range(16, 8, -1)]
        pins = s.ic(530, y, 180, u, left=lp, right=rp, pitch=pitch, title=val(u), sub="4 chip selects")
        for p, (ex, ey) in pins.items():
            net = mnet(u, p)
            side = -1 if ex < 600 else 1
            if net in ("GND", "GND_ISO"):
                s.wire([(ex, ey), (ex + 16 * side, ey), (ex + 16 * side, ey + 2)], net)
                s.gsym(ex + 16 * side, ey + 2, net)
            elif net != "NC":
                s.tag(ex, ey, net, "left" if side < 0 else "right")
        y += 9 * pitch + 36
    # ---- decoupling and pull-ups (Pico side, left of the isolator tags)
    dec_y = top + 11 * pitch + 66
    s.text(40, dec_y, "Decoupling, next to each pin", 13, INK, weight="bold")
    groups = [("+5V", "U601 VDD", ["C601", "C602", "C603"]), ("+3V3", "U601 VIO", ["C604"])]
    groups += [("+3V3", f"{u} VCC1", [f"C{611 + 2 * i}"]) for i, u in enumerate(isos)]
    x, sp = 60, 62
    for net, what, refs in groups:
        x0 = x
        for ref in refs:
            s.flag(x, dec_y + 46, net, up=True)
            s.wire([(x, dec_y + 46), (x, dec_y + 52)], net)
            s.cap(x, dec_y + 67, ref, ((1, net), (2, "GND")), lab="right", value=False)
            s.gsym(x, dec_y + 82)
            x += sp
        s.small(x0 + sp * (len(refs) - 1) / 2 + 12, dec_y + 116, what, "middle", MUTED)
    caps = [r for _, _, refs in groups for r in refs]
    s.small(40, dec_y + 134, "  ·  ".join(f"{r} {val(r)}" for r in caps[:4]) + "  ·  " +
            ", ".join(caps[4:]) + f" {val(caps[-1])}", "start", MUTED)
    pu_y = dec_y + 166
    s.text(40, pu_y, "CS pull-ups (deselected during reset)", 13, INK, weight="bold")
    x = 60
    for n in range(1, M.n_tc + 1):
        ref = f"R{600 + n}"
        s.flag(x, pu_y + 40, "+3V3", up=True)
        s.res(x, pu_y + 64, True, ref, ((2, "+3V3"), (1, f"CS{n}")), lab="none", half=24)
        s.wire([(x, pu_y + 88), (x, pu_y + 96)], f"CS{n}")
        s.text(x, pu_y + 112, f"CS{n}", 11.5, GREEN, "middle", "bold")
        s.small(x, pu_y + 126, ref, "middle", INK, 10)
        x += 46
    s.small(40, pu_y + 148, f"{span([f'R{600 + n}' for n in range(1, M.n_tc + 1)])}: {val('R601')} to +3V3",
            "start", MUTED)
    # isolated-side decoupling for the ISO6740s, right of their tags
    yd = top + 11 * pitch + 120
    s.text(900, yd, "Isolated-side decoupling", 13, PURPLE, weight="bold")
    x = 930
    for i, u in enumerate(isos):
        ref = f"C{612 + 2 * i}"
        s.flag(x, yd + 46, "+3V3_ISO", up=True)
        s.wire([(x, yd + 46), (x, yd + 52)], "+3V3_ISO")
        s.cap(x, yd + 67, ref, ((1, "+3V3_ISO"), (2, "GND_ISO")), lab="right")
        s.gsym(x, yd + 82, "GND_ISO")
        s.small(x + 12, yd + 116, f"{u} VCC2", "middle", MUTED)
        x += 120
    s.text(620, H - 12, "Purple = isolated side (GND_ISO), not connected to GND.  The *_ISO SPI lines and +3V3_ISO "
           f"go to the thermocouple converters on sheet {sh('thermocouples')}.", 12, MUTED, "middle")
    return s


# ---------------------------------------------------------------- sheet 5: thermocouples

def sheet_thermocouples():
    n = M.n_tc
    rows = math.ceil(n / 2)
    bh, bw = 252, 590
    H = 130 + rows * (bh + 14) + 30
    s = Sch(1240, H, head("thermocouples", f"the {n} thermocouple converters (isolated side)"),
            "Two-wire thermocouple into a MAX31856: cold-junction compensated, any type (B, E, J, K, N, R, S, T), read over SPI")
    chs = range(1, n + 1)
    cp = [R("C", 300, 0, c) for c in chs]
    cn = [R("C", 300, 1, c) for c in chs]
    cd = [R("C", 300, 2, c) for c in chs]
    ca = [R("C", 300, 3, c) for c in chs]
    cv = [R("C", 300, 4, c) for c in chs]
    s.text(620, 94, f"{span(cp)} and {span(cn)}: {val(cp[0])} to GND_ISO   ·   {span(cd)}: {val(cd[0])} across the input   ·   "
           f"{span(ca)} (AVDD) and {span(cv)} (DVDD): {val(ca[0])}", 13, INK, "middle")
    s.text(620, 114, "BIAS tied to T− biases the thermocouple inside the common-mode range.  /DRDY and /FAULT are "
           "unused: the firmware polls the fault register.", 13, INK, "middle")
    for i, ch in enumerate(chs):
        cx, cy = 30 + (i % 2) * (bw + 20), 130 + (i // 2) * (bh + 14)
        P, N = f"TC{ch}_P", f"TC{ch}_N"
        u, j = R("U", 300, 0, ch), R("J", 300, 0, ch)
        s.box(cx, cy, bw, bh, fill="none", stroke="#e4e7eb", r=6, width=1)
        s.text(cx + 12, cy + 22, f"TC{ch}", 14, PURPLE, weight="bold")
        # converter
        x0, y0, w = cx + 350, cy + 46, 140
        pins = s.ic(x0, y0, w, u,
                    left=[None, pinrow(u, 4), None, None, pinrow(u, 2), pinrow(u, 3)],
                    right=[pinrow(u, 9), pinrow(u, 10), pinrow(u, 12), pinrow(u, 11), pinrow(u, 7), pinrow(u, 13)],
                    top=[(30, *pinrow(u, 5)), (110, *pinrow(u, 8))],
                    bottom=[(30, *pinrow(u, 1)), (70, *pinrow(u, 6)), (110, *pinrow(u, 14))],
                    pitch=20, title=val(u), h=160)
        for p in ("9", "10", "12", "11"):
            ex, ey = pins[p]
            s.tag(ex, ey, mnet(u, p), "right")
        for p in ("1", "14"):
            ex, ey = pins[p]
            s.gsym(ex, ey, "GND_ISO")
        # supply and its decoupling
        ya = cy + 26
        (ax, _), (dx, _) = pins["5"], pins["8"]
        s.wire([(cx + 250, ya), (dx, ya)], "+3V3_ISO")
        s.junc(ax, ya, "+3V3_ISO")
        s.tag(cx + 250, ya, "+3V3_ISO", "left")
        for xx, ref, lab in ((cx + 262, R("C", 300, 3, ch), "left"), (cx + 302, R("C", 300, 4, ch), "right")):
            s.junc(xx, ya, "+3V3_ISO")
            s.wire([(xx, ya), (xx, ya + 8)], "+3V3_ISO")
            s.cap(xx, ya + 23, ref, ((1, "+3V3_ISO"), (2, "GND_ISO")), lab=lab, value=False)
            s.gsym(xx, ya + 38, "GND_ISO")
        # terminal and input filter
        yp, yn = cy + 86, cy + 166
        tp, tn = s.terminal(cx + 20, yp, j, ((2, "+", P), (1, "−", N)), yn - yp)
        s.small(cx + 12, cy + 38, j, "start", MUTED, 11)
        s.wire([tp, pins["4"]], P)
        s.wire([tn, pins["3"]], N)
        bxp, byp = pins["2"]
        s.wire([(bxp, byp), (bxp - 14, byp), (bxp - 14, yn)], N)
        s.junc(bxp - 14, yn, N)
        s.junc(cx + 110, yp, P)
        s.wire([(cx + 110, yp), (cx + 110, yp + 8)], P)
        s.cap(cx + 110, yp + 23, R("C", 300, 0, ch), ((1, P), (2, "GND_ISO")), lab="left", value=False)
        s.gsym(cx + 110, yp + 38, "GND_ISO")
        s.junc(cx + 110, yn, N)
        s.wire([(cx + 110, yn), (cx + 110, yn + 8)], N)
        s.cap(cx + 110, yn + 23, R("C", 300, 1, ch), ((1, N), (2, "GND_ISO")), lab="left", value=False)
        s.gsym(cx + 110, yn + 38, "GND_ISO")
        s.junc(cx + 200, yp, P)
        s.junc(cx + 200, yn, N)
        s.wire([(cx + 200, yp), (cx + 200, yp + 25)], P)
        s.cap(cx + 200, yp + 40, R("C", 300, 2, ch), ((1, P), (2, N)), lab="right", value=False)
        s.wire([(cx + 200, yp + 55), (cx + 200, yn)], N)
        s.small(cx + 150, yp - 5, P, "middle", PURPLE, 10)
        s.small(cx + 150, yn - 5, N, "middle", PURPLE, 10)
    s.text(620, H - 12, "Purple = isolated side.  SCK_ISO, MOSI_ISO, MISO_ISO, CSn_ISO and +3V3_ISO come from the "
           f"isolators on sheet {sh('isolation')}.  Terminal + = TC+ (ANSI type K: yellow), − = TC− (red).", 12, MUTED, "middle")
    return s


# ---------------------------------------------------------------- sheet 6: outputs

def sheet_outputs():
    n = M.n_out
    rows = math.ceil(n / 2)
    H = max(1010, 96 + rows * 222 + 40)
    s = Sch(1240, H, head("outputs", f"gate buffer and the {n} 24 V low-side outputs"),
            "GPIO high → buffer drives the gate to 5 V → MOSFET pulls SW to 0 V → the load between +24V and SW turns on")
    u7 = "U701"
    left = [pinrow(u7, 9 - i) for i in range(8)] + [None, pinrow(u7, 1), pinrow(u7, 19)]
    right = [pinrow(u7, 11 + i) for i in range(8)]
    ux, uy = 100, 330
    pins = s.ic(ux, uy, 110, u7, left=left, right=right, top=[(55, *pinrow(u7, 20))],
                bottom=[(55, *pinrow(u7, 10))], pitch=26, title=val(u7), sub="3.3 V → 5 V")
    for p, (ex, ey) in pins.items():
        net = mnet(u7, p)
        if net.startswith("DRV"):
            s.tag(ex, ey, net, "left")
        elif net.startswith("GDRV"):
            s.tag(ex, ey, net, "right")
        elif net == "GND" and p not in ("10",):
            s.wire([(ex, ey), (ex - 14, ey), (ex - 14, ey + 2)], "GND")
            s.gsym(ex - 14, ey + 2)
    (a, b), (c, d) = pins["1"], pins["19"]
    jx = a - 14
    s.wire([(a, b), (jx, b), (jx, d + 12)], "OE_N")
    s.wire([(c, d), (jx, d)], "OE_N")
    s.junc(jx, d, "OE_N")
    mid = (b + d) / 2
    s.junc(jx, mid, "OE_N")
    s.wire([(jx, mid), (jx - 10, mid)], "OE_N")
    s.tag(jx - 10, mid, "OE_N", "left")
    s.small(jx - 32, mid - 16, "low = on", "middle", GREEN)
    s.res(jx, d + 36, True, "R701", ((1, "OE_N"), (2, "+3V3")), lab="right", half=24)
    s.flag(jx, d + 60, "+3V3", up=False)
    vx, vy = pins["20"]
    s.wire([(vx, vy), (vx, vy - 20), (vx + 80, vy - 20)], "+5V")
    s.flag(vx, vy - 20, "+5V")
    s.junc(vx, vy - 20, "+5V")
    s.cap(vx + 80, vy + 5, "C701", ((1, "+5V"), (2, "GND")), lab="left")
    s.gsym(vx + 80, vy + 20)
    gx, gy = pins["10"]
    s.gsym(gx, gy)
    s.small(170, 870, "Each output: 2 A max, 10 A fuse for the board.", "middle", MUTED)
    s.small(170, 886, "Outputs stay off while OE_N is high:", "middle", MUTED)
    s.small(170, 902, "at power-up and during a Pico reset.", "middle", MUTED)

    for i in range(n):
        ch = i + 1
        cx, cy = 300 + (i // rows) * 470, 96 + (i % rows) * 222
        O, G, P, LA = f"OUT{ch}", f"GATE{ch}", f"GDRV{ch}", f"LED{ch}"
        q, rg, rpd = R("Q", 400, 0, ch), R("R", 400, 0, ch), R("R", 400, 1, ch)
        fly, led, rled, j = R("D", 400, 0, ch), R("D", 400, 1, ch), R("R", 400, 2, ch), R("J", 400, 0, ch)
        rail, out, gate = cy + 20, cy + 112, cy + 150
        s.box(cx, cy - 6, 462, 210, fill="none", stroke="#e4e7eb", r=6, width=1)
        s.text(cx + 12, cy + 12, f"OUT{ch}", 14, ORANGE, weight="bold")
        s.tag(cx + 70, gate, P, "left")
        s.res(cx + 92, gate, False, rg, ((1, P), (2, G)), half=22)
        s.wire([(cx + 114, gate), (cx + 185, gate)], G)
        s.junc(cx + 140, gate, G)
        s.res(cx + 140, gate + 18, True, rpd, ((1, G), (2, "GND")), lab="left")
        s.gsym(cx + 140, gate + 36)
        g_, d_, so = s.mosfet(cx + 215, gate, q)
        s.conn(q, 1, G)
        s.conn(q, 2, O)
        s.conn(q, 3, "GND")
        s.small(cx + 238, gate + 2, q, "start", INK, 11)
        s.small(cx + 238, gate + 15, val(q), "start", MUTED, 11)
        s.wire([so, (so[0], so[1] + 2)], "GND")
        s.gsym(so[0], so[1] + 2)
        s.wire([d_, (d_[0], out)], O)
        s.tag(cx + 236, rail, "+24V", "left")
        s.wire([(cx + 236, rail), (cx + 381, rail)], "+24V")
        s.junc(cx + 270, rail, "+24V")
        s.junc(cx + 330, rail, "+24V")
        s.res(cx + 270, rail + 24, True, rled, ((1, "+24V"), (2, LA)), lab="left", half=24)
        s.wire([(cx + 270, rail + 48), (cx + 270, rail + 52)], LA)
        s.diode(cx + 270, rail + 67, "down", led, (2, LA), (1, O), "led", lab="left", text="lit = on")
        s.wire([(cx + 270, rail + 82), (cx + 270, out)], O)
        s.wire([(cx + 330, rail), (cx + 330, rail + 31)], "+24V")
        s.diode(cx + 330, rail + 46, "up", fly, (2, O), (1, "+24V"), "schottky", lab="right", text="flyback")
        s.wire([(cx + 330, rail + 61), (cx + 330, out)], O)
        s.wire([(d_[0], out), (cx + 381, out)], O)
        for x in (cx + 270, cx + 330):
            s.junc(x, out, O)
        s.terminal(cx + 395, rail, j, ((1, "", "+24V"), (2, "", O)), out - rail, side="left")
        s.small(cx + 423, rail + 4, "+24V", "start", RED, 11, "bold")
        s.small(cx + 423, out + 4, "SW", "start", ORANGE, 11, "bold")
        s.small(cx + 423, (rail + out) / 2, j, "start", INK, 12, "bold")
        s.small(cx + 423, (rail + out) / 2 + 14, "to load", "start", MUTED, 11)
    return s


# ---------------------------------------------------------------- check and write

def check(sheets):
    drawn = {}
    for s in sheets:
        for k, v in s.conns.items():
            if k in drawn:
                sys.exit(f"{k} drawn on two sheets")
            drawn[k] = v
    missing = sorted(PINS.keys() - drawn.keys())
    extra = sorted(drawn.keys() - PINS.keys())
    wrong = sorted((k, drawn[k], PINS[k]) for k in PINS.keys() & drawn.keys() if drawn[k] != PINS[k])
    if missing or extra or wrong:
        for k in missing[:30]:
            print("not drawn:", k, PINS[k])
        for k in extra[:30]:
            print("not in netlist:", k, drawn[k])
        for k, dn, e in wrong[:30]:
            print(f"wrong net: {k} drawn on {dn}, netlist has {e}")
        sys.exit(f"schematic sheets do not match the netlist ({len(missing)} missing, {len(extra)} extra, "
                 f"{len(wrong)} wrong); nothing written")
    parts = {r for r, _ in drawn}
    print(f"checked {len(drawn)} pins on {len(parts)} parts against the netlist: all match")


def main():
    plan = [(True, "power_mcu", sheet_power_mcu), (M.n_cur, "current", sheet_current),
            (M.n_volt, "voltage", sheet_voltage), (M.n_tc, "isolation", sheet_isolation),
            (M.n_tc, "thermocouples", sheet_thermocouples), (M.n_out, "outputs", sheet_outputs)]
    plan = [(name, f) for cond, name, f in plan if cond]
    SHEETNO.update({name: i for i, (name, _) in enumerate(plan, 1)})
    sheets = {f"schematic_{SHEETNO[name]}_{name}": f() for name, f in plan}
    check(sheets.values())
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("schematic_*.svg"):
        old.unlink()
    for name, s in sheets.items():
        (OUT / f"{name}.svg").write_text(s.render())
        print("wrote", OUT / f"{name}.svg")


if __name__ == "__main__":
    main()
