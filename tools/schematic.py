"""Draw the whole circuit as three readable, fully wired schematic sheets (docs/img/schematic_*.svg).

Run:  python tools/schematic.py          (needs kicad-cli on PATH)

The KiCad schematic (io_board.kicad_sch) is correct but joins every part with net labels and no
wires, so it is hard to follow. These sheets draw the same circuit with wires, in signal order:

  schematic_1_power_mcu.svg   24 V entry, 5 V regulator, Raspberry Pi Pico, pull-ups, LEDs
  schematic_2_inputs.svg      all 16 loop inputs, wired into the four ADS1115 ADCs
  schematic_3_outputs.svg     the 74HCT541 gate buffer and all 8 output switches

Part references and values are read from the schematic's netlist. Every pin the drawing
connects is checked against that netlist: the script stops without writing anything if a
pin is drawn on the wrong net, or a part or pin is missing.
"""
import pathlib
import re
import subprocess
import sys
import tempfile

from diagrams import BLACK, BLUE, GREEN, INK, MUTED, ORANGE, RED, Svg, esc

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCH = ROOT / "io_board.kicad_sch"
OUT = ROOT / "docs" / "img"
PINK = "#ad1457"   # 5 V / 3.3 V rails
WIRE = 1.8


# ---------------------------------------------------------------- netlist

def sexpr(text):
    stack = [[]]
    for t in re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+', text):
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def kids(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def load_netlist():
    """{(ref, pin): net}, {ref: value}. Net names lose KiCad's leading '/'; unconnected pins -> 'NC'."""
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "sch.net"
        r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                            "-o", str(out), str(SCH)], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"netlist export failed:\n{r.stdout}\n{r.stderr}")
        root = sexpr(out.read_text())
    pins = {}
    for n in kids(kids(root, "nets")[0], "net"):
        name = kids(n, "name")[0][1]
        name = "NC" if name.startswith("unconnected-") else name.lstrip("/")
        for nd in kids(n, "node"):
            pins[(kids(nd, "ref")[0][1], kids(nd, "pin")[0][1])] = name
    values = {kids(c, "ref")[0][1]: kids(c, "value")[0][1] for c in kids(kids(root, "components")[0], "comp")}
    return pins, values


PINS, VALUES = load_netlist()


def find(prefix, *nets):
    """The one part (ref starting with prefix) that has a pin on every net given."""
    hits = [r for r in VALUES if re.fullmatch(prefix + r"\d+", r)
            and all(any(PINS.get((r, p)) == n for (rr, p) in PINS if rr == r) for n in nets)]
    if len(hits) != 1:
        sys.exit(f"expected one {prefix} on {nets}, found {hits}")
    return hits[0]


def fmt(v):
    """Netlist value -> readable value: 120R 0.1% -> 120 Ω 0.1 %, 4.7k -> 4.7 kΩ, 10uF 25V -> 10 µF 25 V."""
    v = re.sub(r"^(\d+(?:\.\d+)?)R\b", r"\1 Ω", v)
    v = re.sub(r"^(\d+(?:\.\d+)?)([kM])$", r"\1 \2Ω", v)
    v = re.sub(r"(\d)([unp])F", lambda m: f"{m.group(1)} {'µ' if m.group(2) == 'u' else m.group(2)}F", v)
    v = re.sub(r"(\d)V\b", r"\1 V", v)
    return re.sub(r"(\d)%", r"\1 %", v)


def val(ref):
    return fmt(VALUES[ref])


def ncol(net):
    if net in ("+24V", "VIN_RAW"):
        return RED
    if net in ("+5V", "+3V3", "VSYS"):
        return PINK
    if net == "GND":
        return BLACK
    if re.match(r"(LOOP|IN|SH|CH)\d+", net):
        return BLUE
    if re.match(r"(OUT|GATE|GPRE|LEDA)\d+", net):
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

    def gsym(self, x, y):
        """Ground symbol hanging from (x, y)."""
        self.line([(x, y), (x, y + 5)], BLACK, WIRE)
        for i, hw in enumerate((10, 6, 2)):
            self.line([(x - hw, y + 5 + i * 4), (x + hw, y + 5 + i * 4)], BLACK, 1.8)

    def flag(self, x, y, net, up=True, text=None, anchor="middle"):
        """Power flag: a short stub and a bar with the rail name."""
        d = -1 if up else 1
        c = ncol(net)
        self.line([(x, y), (x, y + 8 * d)], c, WIRE)
        self.line([(x - 8, y + 8 * d), (x + 8, y + 8 * d)], c, 2.2)
        tx = x if anchor == "middle" else x + (12 if anchor == "start" else -12)
        ty = y + 20 * d + (4 if not up else 0) if anchor == "middle" else y + 8 * d + 4
        self.text(tx, ty, text or net, 12, c, anchor, "bold")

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

    # two-terminal parts: ends = ((pin, net) at left/top, (pin, net) at right/bottom)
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

    def res(self, x, y, vert, ref, ends, lab=None, value=True, half=18):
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
        self._lab(x, y, lab or ("right" if vert else "above"), ref, val(ref) if value else "", 7 if vert else 6)

    def fuse(self, x, y, ref, ends, lab="above"):
        self._ends(ref, ends)
        self.add(f"<rect x='{x - 12}' y='{y - 5}' width='24' height='10' fill='white' stroke='{INK}' stroke-width='1.6'/>")
        self.line([(x - 18, y), (x + 18, y)], INK, 1.4)
        self._lab(x, y, lab, ref, val(ref) + " fuse", 6)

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
        """Box with pins; each side lists (pin, name, net) or None for a gap. Returns {pin: (x, y)}
        for the outer end of each pin's stub; 'NC' pins are drawn with a cross."""
        rows = max(len(left), len(right))
        h = h or (rows + 1) * pitch
        self.add(f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='3' fill='#fbfbf4' stroke='{INK}' stroke-width='1.8'/>")
        ends = {}

        def pin(px, py, ox, oy, num, name, net, anchor):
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
                pin(x, y + pitch * (i + 1), -1, 0, *p, "end")
        for i, p in enumerate(right):
            if p:
                pin(x + w, y + pitch * (i + 1), 1, 0, *p, "start")
        for px, *p in top:
            pin(x + px, y, 0, -1, *p, "middle")
        for px, *p in bottom:
            pin(x + px, y + h, 0, 1, *p, "middle")
        cx = x + w / 2
        self.text(cx, y + h / 2 - 8, ref, 14, INK, "middle", "bold")
        if title:
            self.text(cx, y + h / 2 + 9, title, 12, INK, "middle")
        if sub:
            self.text(cx, y + h / 2 + 25, sub, 11, MUTED, "middle")
        return ends

    def terminal(self, x, y, ref, pins, gap, label, side="right"):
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
                self.small(x - 5 * d + (22 if d < 0 else 0), py + 4, mark, "end" if d > 0 else "start", ncol(net), 12, "bold")
            ends.append((bx + 14 * d, py))
        return ends


# ---------------------------------------------------------------- sheet 1: power and Pico

def sheet_power_mcu():
    s = Sch(1240, 890, "Schematic 1 of 3: power entry, 5 V regulator and Raspberry Pi Pico",
            "Drawn from io_board.kicad_sch; every connection checked against its netlist")
    s.text(40, 98, "24 V power entry", 15, INK, weight="bold")
    rail = 150
    # J1: pin 1 VIN_RAW, pin 2 GND
    (p1, p2) = s.terminal(70, rail, "J1", ((1, "+", "VIN_RAW"), (2, "−", "GND")), 60, "24V IN")
    s.small(60, rail + 26, "J1", "end", INK, 12, "bold")
    s.small(60, rail + 40, "24 V IN", "end")
    s.wire([p1, (116, rail)], "VIN_RAW")
    s.fuse(134, rail, "F1", ((1, "VIN_RAW"), (2, "+24V")))
    s.wire([p2, (116, p2[1]), (116, p2[1] + 4)], "GND")
    s.gsym(116, p2[1] + 4)
    s.wire([(152, rail), (452, rail)], "+24V")
    # TVS, bulk caps
    for x in (190, 280, 370):
        s.junc(x, rail, "+24V")
        s.wire([(x, rail), (x, rail + 22)], "+24V")
        s.wire([(x, rail + 52), (x, rail + 60)], "GND")
        s.gsym(x, rail + 60)
    s.diode(190, rail + 37, "up", "D1", (2, "GND"), (1, "+24V"), "tvs")
    s.cap(280, rail + 37, "C1", ((1, "+24V"), (2, "GND")), polar=True)
    s.cap(370, rail + 37, "C2", ((1, "+24V"), (2, "GND")))
    s.junc(440, rail, "+24V")
    s.flag(440, rail, "+24V")
    s.small(440, rail - 36, "to every loop and output", "middle", RED)
    # U1 R-78C5.0
    u1 = s.ic(480, rail - 24, 130, "U1", left=[(1, "IN", "+24V")], right=[(3, "OUT", "+5V")],
              bottom=[(65, 2, "GND", "GND")], title=val("U1"), sub="5 V regulator", h=96, pitch=24)
    s.wire([(452, rail), u1["1"]], "+24V")
    gx, gy = u1["2"]
    s.gsym(gx, gy)
    s.wire([u1["3"], (860, rail)], "+5V")
    # +5V: C3, power LED, U7 supply, D2 to VSYS
    s.junc(660, rail, "+5V")
    s.wire([(660, rail), (660, rail + 22)], "+5V")
    s.cap(660, rail + 37, "C3", ((1, "+5V"), (2, "GND")))
    s.gsym(660, rail + 52)
    s.junc(740, rail, "+5V")
    s.res(740, rail + 24, True, "R1", ((1, "+5V"), (2, "PWR_LED")), half=24)
    s.diode(740, rail + 63, "down", "D3", (2, "PWR_LED"), (1, "GND"), "led", lab="left", text="power LED")
    s.gsym(740, rail + 78)
    s.junc(800, rail, "+5V")
    s.flag(800, rail, "+5V")
    s.small(800, rail - 36, "to U7 (sheet 3)", "middle", PINK)
    s.wire([(860, rail), (860, rail + 22)], "+5V")
    s.diode(860, rail + 37, "down", "D2", (2, "+5V"), (1, "VSYS"), "schottky")

    # Pico
    s.text(40, 318, "Raspberry Pi Pico", 15, INK, weight="bold")
    s.small(40, 336, "USB (micro-B on the module) goes to the PC", "start")
    nets_l = {1: "NC", 2: "NC", 3: "GND", 4: "NC", 5: "NC", 6: "SDA", 7: "SCL", 8: "GND",
              9: "DRV1", 10: "DRV2", 11: "DRV3", 12: "DRV4", 13: "GND", 14: "DRV5", 15: "DRV6",
              16: "DRV7", 17: "DRV8", 18: "GND", 19: "OE_N", 20: "STAT_LED"}
    names_l = ["GP0", "GP1", "GND", "GP2", "GP3", "GP4", "GP5", "GND", "GP6", "GP7", "GP8", "GP9", "GND",
               "GP10", "GP11", "GP12", "GP13", "GND", "GP14", "GP15"]
    names_r = {40: "VBUS", 39: "VSYS", 38: "GND", 37: "3V3_EN", 36: "3V3(OUT)", 35: "ADC_VREF", 34: "GP28",
               33: "AGND", 32: "GP27", 31: "GP26", 30: "RUN", 29: "GP22", 28: "GND", 27: "GP21", 26: "GP20",
               25: "GP19", 24: "GP18", 23: "GND", 22: "GP17", 21: "GP16"}
    nets_r = {39: "VSYS", 38: "GND", 36: "+3V3", 33: "GND", 28: "GND", 25: "ALRT4", 24: "ALRT3", 23: "GND",
              22: "ALRT2", 21: "ALRT1"}
    top = 340
    px, pw = 480, 190
    pins = s.ic(px, top, pw, "U2", left=[(i + 1, names_l[i], nets_l[i + 1]) for i in range(20)],
                right=[(p, names_r[p], nets_r.get(p, "NC")) for p in range(40, 20, -1)],
                title="Raspberry Pi Pico", sub="RP2040", pitch=24)
    for p, (ex, ey) in pins.items():
        net = PINS_U2[int(p)]
        if net == "GND":
            d = -1 if ex < px else 1
            s.wire([(ex, ey), (ex + 18 * d, ey), (ex + 18 * d, ey + 2)], "GND")
            s.gsym(ex + 18 * d, ey + 2)
        elif re.match(r"DRV\d|ALRT\d", net):
            s.tag(ex, ey, net, "left" if ex < px else "right")
    # VSYS from D2
    vx, vy = pins["39"]
    s.wire([(860, rail + 52), (860, vy), (vx, vy)], "VSYS")
    s.small(866, (rail + 52 + vy) / 2, "VSYS", "start", PINK, 11, "bold")
    # 3V3 out: C4, rail
    tx, ty = pins["36"]
    s.wire([(tx, ty), (830, ty)], "+3V3")
    s.junc(760, ty, "+3V3")
    s.wire([(760, ty), (760, ty + 12)], "+3V3")
    s.cap(760, ty + 27, "C4", ((1, "+3V3"), (2, "GND")))
    s.gsym(760, ty + 42)
    s.tag(830, ty, "+3V3", "right")
    s.small(830, ty + 24, "to the ADCs (sheet 2)", "start", PINK)
    s.small(830, ty + 37, "and the pull-ups below", "start", PINK)
    # I2C pull-ups
    for pin, ref, up in ((6, "R2", True), (7, "R3", False)):
        ex, ey = pins[str(pin)]
        net = nets_l[pin]
        s.wire([(ex, ey), (300, ey)], net)
        s.tag(300, ey, net, "left")
        s.junc(380, ey, net)
        if up:
            s.res(380, ey - 24, True, ref, ((1, "+3V3"), (2, net)), lab="left", half=24)
            s.flag(380, ey - 48, "+3V3", up=True)
        else:
            s.res(380, ey + 24, True, ref, ((2, net), (1, "+3V3")), lab="left", half=24)
            s.flag(380, ey + 48, "+3V3", up=False)
    s.small(220, pins["6"][1] + 16, "I²C to the ADCs", "middle", GREEN)
    # OE_N pull-up: outputs off until the firmware drives GP14 low
    ex, ey = pins["19"]
    s.wire([(ex, ey), (300, ey)], "OE_N")
    s.tag(300, ey, "OE_N", "left")
    s.junc(380, ey, "OE_N")
    s.res(380, ey - 24, True, "R4", ((1, "+3V3"), (2, "OE_N")), lab="left", half=24)
    s.flag(380, ey - 48, "+3V3", up=True)
    s.small(220, ey + 16, "high = outputs off", "middle", GREEN)
    # status LED
    ex, ey = pins["20"]
    s.wire([(ex, ey), (436, ey)], "STAT_LED")
    s.res(412, ey, False, "R5", ((2, "STAT_LED_K"), (1, "STAT_LED")), lab="below", half=24)
    s.wire([(388, ey), (370, ey)], "STAT_LED_K")
    s.diode(355, ey, "left", "D4", (1, "GND"), (2, "STAT_LED_K"), "led", lab="above", value=False)
    s.small(355, ey + 34, "status LED")
    s.wire([(340, ey), (320, ey), (320, ey + 2)], "GND")
    s.gsym(320, ey + 2)

    # sheet notes
    nx, ny = 920, 84
    s.box(nx, ny, 310, 300, fill="#f7f9fb", stroke="#cbd2d9", r=6, width=1.2)
    s.text(nx + 16, ny + 28, "Connections to the other sheets", 13, INK, weight="bold")
    notes = [("+24V", "loop power (2) and loads (3)"), ("+3V3", "ADC supply (2)"), ("+5V", "74HCT541 supply (3)"),
             ("SDA", "I²C data to U3-U6 (2)"), ("SCL", "I²C clock to U3-U6 (2)"), ("ALRT1", "… ALRT4: ADC ready (2)"),
             ("DRV1", "… DRV8: output commands (3)"), ("OE_N", "output enable, low = on (3)")]
    for i, (net, what) in enumerate(notes):
        y = ny + 56 + i * 26
        s.text(nx + 18, y, net, 12, ncol(net), weight="bold")
        s.text(nx + 78, y, what, 12, INK)
    s.text(nx + 16, ny + 270, "Labels with the same name are connected.", 12, MUTED)
    s.text(nx + 16, ny + 286, "× = pin not connected.", 12, MUTED)
    return s


# ---------------------------------------------------------------- sheet 2: inputs and ADCs

def sheet_inputs():
    pitch, gpitch, y0 = 60, 270, 186
    s = Sch(1240, 1290, "Schematic 2 of 3: the sixteen 4-20 mA inputs and four ADS1115 ADCs",
            "Each channel: 24 V through a 30 mA limiter to the transmitter, back through a second limiter into a 120 Ω shunt")
    c1 = dict(j=find("J", "LOOP1"), hi=find("D", "LOOP1"), lo=find("D", "IN1"), sh=find("R", "SH1", "GND"),
              ser=find("R", "SH1", "CH1_ADC"), c=find("C", "CH1_ADC"), cl=find("D", "CH1_ADC"))
    c16 = dict(hi=find("D", "LOOP16"), lo=find("D", "IN16"), sh=find("R", "SH16", "GND"),
               ser=find("R", "SH16", "CH16_ADC"), c=find("C", "CH16_ADC"), cl=find("D", "CH16_ADC"))
    rng = {k: f"{c1[k]}-{c16[k]}" for k in c16}
    for ch in range(2, 17):   # every channel uses the same values
        for k, ref in (("hi", find("D", f"LOOP{ch}")), ("lo", find("D", f"IN{ch}")), ("sh", find("R", f"SH{ch}", "GND")),
                       ("ser", find("R", f"SH{ch}", f"CH{ch}_ADC")), ("c", find("C", f"CH{ch}_ADC")), ("cl", find("D", f"CH{ch}_ADC"))):
            assert VALUES[ref] == VALUES[c1[k]], (ref, c1[k])
    legend = (f"{rng['hi']} and {rng['lo']}: {val(c1['hi'])} 30 mA current regulators   ·   "
              f"{rng['sh']}: {val(c1['sh'])} shunts   ·   {rng['ser']}: {val(c1['ser'])}")
    legend2 = (f"{rng['c']}: {val(c1['c'])}   ·   {rng['cl']}: {val(c1['cl'])} clamps to 0 V / 3.3 V   ·   "
               "terminal + = LOOP+, − = SIG−   ·   4 mA → 0.48 V and 20 mA → 2.40 V at the ADC")
    s.text(620, 94, legend, 13, INK, "middle")
    s.text(620, 114, legend2, 13, INK, "middle")
    s.text(40, 150, "FIELD", 12, MUTED, weight="bold")
    s.text(620, 150, "ADC", 12, MUTED, "middle", "bold")
    for g in range(4):
        ytop = y0 + g * gpitch
        adc = find("U", f"CH{4 * g + 1}_ADC")
        cdec = {0: "C5", 1: "C6", 2: "C7", 3: "C8"}[g]
        addr_net = PINS[(adc, "1")]
        alrt = f"ALRT{g + 1}"
        # ADC
        u = s.ic(720, ytop - 12, 170, adc,
                 left=[None] * 0, right=[], pitch=pitch, h=3 * pitch + 26 + 24,
                 title=val(adc), sub=f"I²C address 0x{0x48 + g:02X}")
        # AIN pins aligned with the channel rows; drawn by hand
        for r in range(4):
            ch = 4 * g + r + 1
            yb = ytop + r * pitch + 26
            pin = str(4 + r)
            s.conn(adc, pin, f"CH{ch}_ADC")
            s.line([(700, yb), (720, yb)], INK, 1.6)
            s.small(710, yb - 4, pin, "middle", MUTED, 10)
            s.text(725, yb + 4, f"AIN{r}", 11, INK)
        rp = [("8", "VDD", "+3V3"), ("9", "SDA", "SDA"), ("10", "SCL", "SCL"), ("2", "ALERT", alrt),
              ("1", "ADDR", addr_net), ("3", "GND", "GND")]
        for i, (pin, name, net) in enumerate(rp):
            py = ytop + 14 + i * 34
            s.conn(adc, pin, net)
            s.line([(890, py), (910, py)], INK, 1.6)
            s.small(900, py - 4, pin, "middle", MUTED, 10)
            s.text(885, py + 4, name, 11, INK, "end")
            if name == "VDD":
                s.wire([(910, py), (1090, py)], net)
                s.junc(1040, py, net)
                s.wire([(1040, py), (1040, py + 8)], net)
                s.cap(1040, py + 23, cdec, ((1, "+3V3"), (2, "GND")), lab="right")
                s.gsym(1040, py + 38)
                s.tag(1090, py, net, "right")
            elif net == "GND":
                s.wire([(910, py), (924, py), (924, py + 2)], net)
                s.gsym(924, py + 2)
            else:
                s.tag(910, py, net, "right")

        for r in range(4):
            ch = 4 * g + r + 1
            yt = ytop + r * pitch
            yb = yt + 26
            L, I, SH, A = f"LOOP{ch}", f"IN{ch}", f"SH{ch}", f"CH{ch}_ADC"
            j, hi, lo = find("J", L), find("D", L), find("D", I)
            sh, ser, cc, cl = find("R", SH, "GND"), find("R", SH, A), find("C", A), find("D", A)
            # terminal: pin 2 LOOP+ on top, pin 1 SIG- below
            (pl, pi) = s.terminal(68, yt, j, ((2, "+", L), (1, "−", I)), 26, "")
            s.small(50, yt + 9, f"CH{ch}", "end", BLUE, 13, "bold")
            s.small(50, yt + 23, j, "end", MUTED, 11)
            # loop supply: +24V -> limiter -> LOOP+
            s.wire([pl, (132, yt)], L)
            s.ccr(150, yt, "left", hi, (2, L), (1, "+24V"))
            s.wire([(168, yt), (190, yt)], "+24V")
            s.tag(190, yt, "+24V", "right")
            # return: SIG- -> limiter -> shunt node
            s.wire([pi, (242, yb)], I)
            s.ccr(260, yb, "right", lo, (1, I), (2, SH), lab="below")
            s.wire([(278, yb), (378, yb)], SH)
            s.junc(320, yb, SH)
            s.res(320, yb + 18, True, sh, ((2, SH), (1, "GND")), value=False)
            s.gsym(320, yb + 36)
            s.res(400, yb, False, ser, ((2, SH), (1, A)), value=False, half=22)
            s.wire([(422, yb), (700, yb)], A)
            s.junc(460, yb, A)
            s.cap(460, yb + 15, cc, ((2, A), (1, "GND")), lab="left", value=False)
            s.gsym(460, yb + 30)
            # BAT54S clamp: GND -|>|- node -|>|- +3V3
            s.junc(560, yb, A)
            s.wire([(560, yb), (560, yb + 18), (550, yb + 18)], A)
            s.wire([(570, yb + 18), (560, yb + 18)], A)
            s.diode(535, yb + 18, "right", cl, (1, "GND"), (3, A), lab="none", value=False)
            s.conn(cl, 2, "+3V3")
            _clamp_upper(s, 585, yb + 18)
            s.wire([(520, yb + 18), (510, yb + 18), (510, yb + 20)], "GND")
            s.gsym(510, yb + 20)
            s.wire([(600, yb + 18), (608, yb + 18)], "+3V3")
            s.small(611, yb + 22, "+3V3", "start", PINK, 11, "bold")
            s.small(642, yb + 22, cl, "start", INK, 11)
            s.small(640, yb - 5, f"CH{ch}_ADC", "middle", BLUE, 10)
    s.text(620, 1268, "Pin 3 of each NSI45030AZ is not connected.  Labels with the same name are connected; "
           "+24V, +3V3, SDA, SCL and ALRT1-4 come from sheet 1.", 12, MUTED, "middle")
    return s


def _clamp_upper(s, x, y):
    """Second (upper) diode of the BAT54S pair, drawn without a separate reference."""
    s.add(f"<polygon points='{x - 6},{y - 7} {x - 6},{y + 7} {x + 6},{y}' fill='white' stroke='{INK}' "
          f"stroke-width='1.6' stroke-linejoin='round'/>")
    s.line([(x + 6, y - 7), (x + 6, y + 7)], INK, 2)
    s.line([(x - 15, y), (x - 6, y)], INK, 1.6)
    s.line([(x + 6, y), (x + 15, y)], INK, 1.6)


# ---------------------------------------------------------------- sheet 3: outputs

def sheet_outputs():
    s = Sch(1240, 1010, "Schematic 3 of 3: gate buffer and the eight 24 V low-side outputs",
            "GPIO high → buffer drives the gate to 5 V → MOSFET pulls SW to 0 V → the load between +24V and SW turns on")
    # U7 74HCT541: A7..A0 = DRV1..DRV8, Y7..Y0 = GPRE1..GPRE8, both enables on OE_N
    u7 = find("U", "GPRE1")
    left = [(9 - i, f"A{7 - i}", f"DRV{i + 1}") for i in range(8)] + [None, (1, "/OE1", "OE_N"), (19, "/OE2", "OE_N")]
    right = [(11 + i, f"Y{7 - i}", f"GPRE{i + 1}") for i in range(8)]
    ux, uy = 100, 330
    pins = s.ic(ux, uy, 110, u7, left=left, right=right, top=[(55, 20, "VCC", "+5V")],
                bottom=[(55, 10, "GND", "GND")], pitch=26, title=val(u7), sub="3.3 V → 5 V")
    for p, (ex, ey) in pins.items():
        net = PINS[(u7, p)]
        if net.startswith("DRV"):
            s.tag(ex, ey, net, "left")
        elif net.startswith("GPRE"):
            s.tag(ex, ey, net, "right")
    (a, b), (c, d) = pins["1"], pins["19"]
    s.wire([(a, b), (a - 14, b), (c - 14, d), (c, d)], "OE_N")
    s.junc(a - 14, (b + d) / 2, "OE_N")
    s.wire([(a - 14, (b + d) / 2), (a - 24, (b + d) / 2)], "OE_N")
    s.tag(a - 24, (b + d) / 2, "OE_N", "left")
    s.small(a - 34, (b + d) / 2 + 26, "low = outputs on", "middle", GREEN)
    vx, vy = pins["20"]
    s.wire([(vx, vy), (vx, vy - 20), (vx + 80, vy - 20)], "+5V")
    s.flag(vx, vy - 20, "+5V")
    s.junc(vx, vy - 20, "+5V")
    s.cap(vx + 80, vy + 5, "C9", ((1, "+5V"), (2, "GND")), lab="right")
    s.gsym(vx + 80, vy + 20)
    gx, gy = pins["10"]
    s.gsym(gx, gy)
    s.small(155, 860, "Each output: 2 A max, 8 A for all eight.", "middle", MUTED)
    s.small(155, 876, "Outputs stay off while OE_N is high:", "middle", MUTED)
    s.small(155, 892, "at power-up and during a Pico reset.", "middle", MUTED)

    for i in range(8):
        n = i + 1
        cx, cy = 300 + (i // 4) * 470, 96 + (i % 4) * 222
        O, G, P, LA = f"OUT{n}", f"GATE{n}", f"GPRE{n}", f"LEDA{n}"
        q = find("Q", G)
        rg, rpd = find("R", P, G), find("R", G, "GND")
        rled, led, fly, j = find("R", "+24V", LA), find("D", LA), find("D", O, "+24V"), find("J", O)
        rail, out, gate = cy + 20, cy + 112, cy + 150
        s.box(cx, cy - 6, 462, 210, fill="none", stroke="#e4e7eb", r=6, width=1)
        s.text(cx + 12, cy + 12, f"OUT{n}", 14, ORANGE, weight="bold")
        # gate drive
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
        # +24V rail, LED, flyback, terminal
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
        (t1, t2) = s.terminal(cx + 395, rail, j, ((1, "", "+24V"), (2, "", O)), out - rail, "", side="left")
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
        for k in missing:
            print("not drawn:", k, PINS[k])
        for k in extra:
            print("not in netlist:", k, drawn[k])
        for k, d, e in wrong:
            print(f"wrong net: {k} drawn on {d}, netlist has {e}")
        sys.exit("schematic sheets do not match the netlist; nothing written")
    parts = {r for r, _ in drawn}
    print(f"checked {len(drawn)} pins on {len(parts)} parts against the netlist: all match")


PINS_U2 = {int(p): n for (r, p), n in PINS.items() if r == "U2"}


def main():
    sheets = {"schematic_1_power_mcu": sheet_power_mcu(), "schematic_2_inputs": sheet_inputs(),
              "schematic_3_outputs": sheet_outputs()}
    check(sheets.values())
    OUT.mkdir(parents=True, exist_ok=True)
    for name, s in sheets.items():
        (OUT / f"{name}.svg").write_text(s.render())
        print("wrote", OUT / f"{name}.svg")


if __name__ == "__main__":
    main()
