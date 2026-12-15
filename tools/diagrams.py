"""Draw the README diagrams as plain SVG (docs/img/*.svg). Python 3.11+, no other dependencies.

Run:  python3 tools/diagrams.py

  overview.svg          what talks to what
  wiring.svg            where field wires go; board outline and terminal positions are the
                        board's own (tools/layout.py), drawn to scale
  current_channel.svg   one 4-20 mA input, simplified
  voltage_channel.svg   one 0-10 V input with its sensor supply, simplified
  tc_channel.svg        one thermocouple input on the isolated side, simplified
  output_channel.svg    one 24 V output, simplified

Terminal pin-outs (checked against the netlist by tools/schematic.py):
  4-20 mA  J10n  pin 2 = + (LOOP+, loop power out), pin 1 = − (SIG−, loop current back in)
  0-10 V   J20n  pin 1 = +24V (sensor supply), pin 2 = SIG, pin 3 = 0V (sensor return)
  TC       J30n  pin 2 = TC+, pin 1 = TC−
  outputs  J40n  pin 1 = +24V, pin 2 = SW (switched to 0 V when on)
  power    J1    pin 1 = +24 V in, pin 2 = 0 V
"""
import pathlib

import design as D
import layout as LY

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "img"

FONT = "font-family='Helvetica, Arial, sans-serif'"
INK = "#1f2933"
MUTED = "#52606d"
RED = "#c62828"        # +24 V
BLACK = "#263238"      # GND / return
BLUE = "#1565c0"       # inputs / measurement
ORANGE = "#e65100"     # outputs
GREEN = "#2e7d32"      # logic / Pico
PURPLE = "#6a1b9a"     # isolated thermocouple side
BOARD = "#2f5d3a"
TERM = "#3fa66a"


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.items = w, h, []
        self.items.append(f"<rect width='{w}' height='{h}' fill='white'/>")

    def add(self, s):
        self.items.append(s)

    def text(self, x, y, s, size=15, color=INK, anchor="start", weight="normal", italic=False, angle=0):
        style = " font-style='italic'" if italic else ""
        rot = f" transform='rotate({angle} {x} {y})'" if angle else ""
        for i, line in enumerate(s.split("\n")):
            self.add(f"<text x='{x}' y='{y + i * size * 1.25:.1f}' {FONT} font-size='{size}' fill='{color}' "
                     f"text-anchor='{anchor}' font-weight='{weight}'{style}{rot}>{esc(line)}</text>")

    def line(self, pts, color=INK, width=2, dash=None, arrow=False):
        pts = list(pts)
        head = None
        if arrow:
            (x0, y0), (x1, y1) = pts[-2], pts[-1]
            n = max(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5, 1e-9)
            ux, uy = (x1 - x0) / n, (y1 - y0) / n
            size = 4 + 2.2 * width
            bx, by = x1 - ux * size, y1 - uy * size
            head = [(x1, y1), (bx - uy * size * 0.55, by + ux * size * 0.55), (bx + uy * size * 0.55, by - ux * size * 0.55)]
            pts[-1] = (bx + ux * 1.0, by + uy * 1.0)
        d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        extra = f" stroke-dasharray='{dash}'" if dash else ""
        self.add(f"<polyline points='{d}' fill='none' stroke='{color}' stroke-width='{width}' "
                 f"stroke-linejoin='round' stroke-linecap='round'{extra}/>")
        if head:
            self.add(f"<polygon points='{' '.join(f'{x:.1f},{y:.1f}' for x, y in head)}' fill='{color}'/>")

    def box(self, x, y, w, h, fill="white", stroke=INK, r=8, width=2, dash=None):
        extra = f" stroke-dasharray='{dash}'" if dash else ""
        self.add(f"<rect x='{x:.1f}' y='{y:.1f}' width='{w:.1f}' height='{h:.1f}' rx='{r}' fill='{fill}' "
                 f"stroke='{stroke}' stroke-width='{width}'{extra}/>")

    def block(self, x, y, w, h, title, sub="", color=INK, fill="#f5f7fa"):
        self.box(x, y, w, h, fill=fill, stroke=color)
        n = sub.count("\n") + 1 if sub else 0
        ty = y + h / 2 - (n * 14 * 1.25) / 2 + 5 - (title.count("\n") * 17 * 1.25) / 2
        self.text(x + w / 2, ty, title, 17, color, "middle", "bold")
        if sub:
            self.text(x + w / 2, ty + 22 + title.count("\n") * 17 * 1.25, sub, 14, MUTED, "middle")

    def dot(self, x, y, color=INK, r=4):
        self.add(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{r}' fill='{color}'/>")

    def screw(self, x, y, r=7):
        self.add(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{r}' fill='#e8e8e8' stroke='#555' stroke-width='1.5'/>")
        self.add(f"<line x1='{x - r * 0.6:.1f}' y1='{y + r * 0.6:.1f}' x2='{x + r * 0.6:.1f}' y2='{y - r * 0.6:.1f}' "
                 f"stroke='#555' stroke-width='1.5'/>")

    def resistor(self, x, y, vertical, label, color=INK, length=70, thick=22):
        """IEC resistor centred on (x, y) with leads; returns the two lead ends."""
        if vertical:
            self.box(x - thick / 2, y - length / 2 + 12, thick, length - 24, r=2, stroke=color)
            self.line([(x, y - length / 2), (x, y - length / 2 + 12)], color)
            self.line([(x, y + length / 2 - 12), (x, y + length / 2)], color)
            self.text(x + thick / 2 + 8, y + 5, label, 14, color)
            return (x, y - length / 2), (x, y + length / 2)
        self.box(x - length / 2 + 12, y - thick / 2, length - 24, thick, r=2, stroke=color)
        self.line([(x - length / 2, y), (x - length / 2 + 12, y)], color)
        self.line([(x + length / 2 - 12, y), (x + length / 2, y)], color)
        self.text(x, y - thick / 2 - 7, label, 14, color, "middle")
        return (x - length / 2, y), (x + length / 2, y)

    def diode(self, x, y, direction, color=INK, size=14, fill="white"):
        """Diode centred on (x, y) pointing 'up', 'down', 'left' or 'right' (anode -> cathode)."""
        s = size
        pts = {"down": [(x - s, y - s * 0.8), (x + s, y - s * 0.8), (x, y + s * 0.8)],
               "up": [(x - s, y + s * 0.8), (x + s, y + s * 0.8), (x, y - s * 0.8)],
               "right": [(x - s * 0.8, y - s), (x - s * 0.8, y + s), (x + s * 0.8, y)],
               "left": [(x + s * 0.8, y - s), (x + s * 0.8, y + s), (x - s * 0.8, y)]}[direction]
        self.add(f"<polygon points='{' '.join(f'{a},{b}' for a, b in pts)}' fill='{fill}' "
                 f"stroke='{color}' stroke-width='2' stroke-linejoin='round'/>")
        bar = {"down": [(x - s, y + s * 0.8), (x + s, y + s * 0.8)],
               "up": [(x - s, y - s * 0.8), (x + s, y - s * 0.8)],
               "right": [(x + s * 0.8, y - s), (x + s * 0.8, y + s)],
               "left": [(x - s * 0.8, y - s), (x - s * 0.8, y + s)]}[direction]
        self.line(bar, color, 2.5)

    def cap(self, x, y, label, color=INK):
        """Vertical capacitor centred on (x, y)."""
        self.line([(x, y - 30), (x, y - 5)], color)
        self.line([(x - 14, y - 5), (x + 14, y - 5)], color, 3)
        self.line([(x - 14, y + 5), (x + 14, y + 5)], color, 3)
        self.line([(x, y + 5), (x, y + 30)], color)
        self.text(x + 20, y + 5, label, 14, color)
        return (x, y - 30), (x, y + 30)

    def gnd(self, x, y, color=BLACK):
        self.line([(x - 14, y), (x + 14, y)], color, 2.5)
        self.line([(x - 9, y + 6), (x + 9, y + 6)], color, 2.5)
        self.line([(x - 4, y + 12), (x + 4, y + 12)], color, 2.5)

    def render(self):
        return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{self.w}' height='{self.h}' "
                f"viewBox='0 0 {self.w} {self.h}' xml:space='preserve'>" + "".join(self.items) + "</svg>\n")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def arrow2(s, a, b, color, width=3):
    s.line([a, b], color, width, arrow=True)
    s.line([b, a], color, width, arrow=True)


# ---------------------------------------------------------------- overview

def overview(d):
    s = Svg(1220, 720)
    s.text(610, 36, "How it fits together", 22, INK, "middle", "bold")
    fx, ex, cx, px, pcx = 30, 290, 560, 890, 1080
    W1, W2, W3 = 220, 230, 220                     # column widths
    rows = (80, 200, 330, 460)
    h = 90
    # measurement rows
    s.block(fx, rows[0], W1, h, f"{d.n_cur} transmitters", "2-wire 4-20 mA: pressure,\nflow, level...", BLUE)
    s.block(ex, rows[0], W2, h, "Loop power + shunts", "24 V, limited to 30 mA,\n120 Ω 0.1 % shunt", BLUE)
    s.block(fx, rows[1], W1, h, f"{d.n_volt} voltage sensors", "0-10 V output, powered\nfrom the board (+24 V)", BLUE)
    s.block(ex, rows[1], W2, h, "Sensor supply + divider", "+24 V via 100 mA PTC,\n10 V → 2.5 V divider", BLUE)
    s.block(cx, rows[0], W3, rows[1] + h - rows[0], f"{d.n_adc}x ADS1115",
            "16-bit ADCs on I²C\n0x48-0x4B\none per 4 channels", BLUE, "#eef4fc")
    for r, unit in ((rows[0], "mA"), (rows[1], "V")):
        s.line([(fx + W1 + 2, r + h / 2), (ex - 2, r + h / 2)], BLUE, 3, arrow=True)
        s.line([(ex + W2 + 2, r + h / 2), (cx - 2, r + h / 2)], BLUE, 3, arrow=True)
        s.text((fx + W1 + ex) / 2, r + h / 2 - 8, unit, 13, BLUE, "middle")
    ym = (rows[0] + rows[1] + h) / 2
    arrow2(s, (cx + W3 + 2, ym), (px - 2, ym), BLUE)
    s.text((cx + W3 + px) / 2, ym - 10, "I²C", 14, BLUE, "middle", "bold")
    # thermocouple row: isolated island
    s.box(fx - 12, rows[2] - 34, ex + W2 - fx + 24, h + 46, fill="#faf5fc", stroke=PURPLE, r=10, width=1.6, dash="7 5")
    s.text(fx, rows[2] - 14, "isolated island: its own 3.3 V and ground", 13, PURPLE, weight="bold")
    s.block(fx, rows[2], W1, h, f"{d.n_tc} thermocouples", "2-wire, any type:\nK, J, T, E, N, R, S, B", PURPLE, "#faf5fc")
    s.block(ex, rows[2], W2, h, f"{d.n_tc}x MAX31856", "cold-junction compensated\nthermocouple converters", PURPLE, "#f3e5f5")
    n6740 = (d.n_tc - 1 + 3) // 4                 # chip selects 2..n, four per ISO6740
    extra = f"\n+ {n6740}x ISO6740" if n6740 else ""
    s.block(cx, rows[2], W3, h, "Digital isolators", "ISOW7741 (with DC-DC)" + extra, PURPLE)
    s.line([(fx + W1 + 2, rows[2] + h / 2), (ex - 2, rows[2] + h / 2)], PURPLE, 3, arrow=True)
    s.text((fx + W1 + ex) / 2, rows[2] + h / 2 - 8, "µV", 13, PURPLE, "middle")
    arrow2(s, (ex + W2 + 2, rows[2] + h / 2), (cx - 2, rows[2] + h / 2), PURPLE)
    s.text((ex + W2 + cx) / 2, rows[2] + h / 2 - 8, "SPI", 13, PURPLE, "middle")
    arrow2(s, (cx + W3 + 2, rows[2] + h / 2), (px - 2, rows[2] + h / 2), GREEN)
    s.text((cx + W3 + px) / 2, rows[2] + h / 2 - 10, "SPI + CS", 14, GREEN, "middle", "bold")
    # outputs
    s.block(fx, rows[3], W1, h, f"{d.n_out} loads", "valves, relays, pumps,\nlamps (24 V, ≤ 2 A)", ORANGE)
    s.block(ex, rows[3], W2, h, f"{d.n_out} MOSFET switches", "AOD4184A low-side,\nflyback diode + LED", ORANGE, "#fff4ec")
    s.block(cx, rows[3], W3, h, "Gate buffer", "74AHCT541, 3.3 → 5 V\nall off until enabled", ORANGE, "#fff4ec")
    s.line([(px - 2, rows[3] + h / 2), (cx + W3 + 2, rows[3] + h / 2)], ORANGE, 3, arrow=True)
    s.text((cx + W3 + px) / 2, rows[3] + h / 2 - 10, f"{d.n_out} GPIO + OE", 14, ORANGE, "middle", "bold")
    s.line([(cx - 2, rows[3] + h / 2), (ex + W2 + 2, rows[3] + h / 2)], ORANGE, 3, arrow=True)
    s.line([(ex - 2, rows[3] + h / 2), (fx + W1 + 2, rows[3] + h / 2)], ORANGE, 3, arrow=True)
    s.text((fx + W1 + ex) / 2, rows[3] + h / 2 - 8, "24 V", 13, ORANGE, "middle")
    # Pico and PC
    s.block(px, rows[0], 140, rows[3] + h - rows[0], "Raspberry Pi\nPico", "MicroPython firmware\n\nall 26 GPIO in use",
            GREEN, "#eef7ee")
    s.block(pcx, 260, 120, 110, "PC", "iob.py: read,\nlog, switch", INK)
    arrow2(s, (px + 142, 315), (pcx - 2, 315), INK)
    s.text((px + 140 + pcx) / 2, 305, "USB", 14, INK, "middle", "bold")
    # power
    py = 610
    s.block(fx, py, W1, 76, "24 V DC supply", "up to 10 A", RED, "#fdf0f0")
    s.block(ex, py, W2, 76, "Power entry", "10 A fuse, TVS,\n5 V regulator", RED, "#fdf0f0")
    s.line([(fx + W1 + 2, py + 38), (ex - 2, py + 38)], RED, 3, arrow=True)
    s.line([(ex + W2 + 2, py + 38), (px + 70, py + 38), (px + 70, rows[3] + h + 2)], RED, 3, arrow=True)
    s.text(ex + W2 + 16, py + 28, "5 V: Pico, isolator DC-DC, gate buffer", 13, RED)
    s.line([(ex + W2 / 2, py - 2), (ex + W2 / 2, rows[3] + h + 2)], RED, 3, arrow=True)
    s.text(ex + W2 / 2 + 10, py - 12, "+24 V: loops, sensor supplies, loads", 13, RED)
    s.text(610, 708, "Blue: measurement  ·  Purple: isolated thermocouples  ·  Orange: switching  ·  Red: power",
           14, MUTED, "middle", italic=True)
    return s


# ---------------------------------------------------------------- wiring, to scale

def wiring(d):
    L = LY.Layout(d)
    k = 4.0                                       # px per mm
    ox, oy = 190, 300                             # board origin
    X = lambda mm: ox + mm * k
    Y = lambda mm: oy + mm * k
    s = Svg(1340, 1260)
    s.text(670, 36, "Wiring it up (top view, board and terminals to scale)", 22, INK, "middle", "bold")
    s.box(X(0), Y(0), L.W * k, L.H * k, fill=BOARD, stroke="#1b3a24", r=12, width=3)
    for hx, hy in L.holes():
        s.add(f"<circle cx='{X(hx)}' cy='{Y(hy)}' r='{1.6 * k}' fill='white' stroke='#1b3a24'/>")
    # isolated island
    bx, by, hw = L.barrier_x, L.barrier_y, LY.BARRIER_W / 2
    s.box(X(1.2), Y(by + hw), (bx - hw - 1.2) * k, (L.H - by - hw - 1.2) * k, fill="#3c4f6e", stroke="#d1b3e0",
          r=8, width=2, dash="8 5")
    island = "ISOLATED THERMOCOUPLE ISLAND" if bx >= 70 else "ISOLATED\nTHERMOCOUPLE\nISLAND"
    s.text(X(bx / 2), Y(by + 8), island, 13, "#ead7f5", "middle", "bold")

    def tb(xs, y, top):
        """Terminal block with screws at the given x positions (mm), pad row y (mm)."""
        w = (max(xs) - min(xs) + 5.08) * k
        h = 8.5 * k
        x0 = X(min(xs) - 2.54)
        y0 = Y(y) - h * 0.62 if top else Y(y) - h * 0.38
        s.box(x0, y0, w, h, fill=TERM, stroke="#1e5631", r=2)
        out = []
        for x in xs:
            sy = Y(y) - 1.4 * k if top else Y(y) + 1.4 * k
            s.screw(X(x), sy)
            out.append((X(x), sy))
        return out

    cur = [tb([cx - 2.54, cx + 2.54], LY.TERM_Y_TOP, True) for cx in L.cur_x]           # +, −
    volt = [tb([cx - 5.08, cx, cx + 5.08], LY.TERM_Y_TOP, True) for cx in L.volt_x]    # GND, SIG, +24V
    tcs = [tb([cx - 2.54, cx + 2.54], L.term_y_bot, False) for cx in L.tc_x]           # −, +
    outs = [tb([cx - 2.54, cx + 2.54], L.term_y_bot, False) for cx in L.out_x]         # +24V, SW
    j1 = tb([L.j1_cx - 2.54, L.j1_cx + 2.54], L.term_y_bot, False)                     # +, 0V
    for i, cx in enumerate(L.cur_x):
        s.text(X(cx), Y(11.8), f"+ I{i + 1} −", 11, "white", "middle", "bold")
    for i, cx in enumerate(L.volt_x):
        s.text(X(cx), Y(11.8), "GND SIG 24V", 9, "white", "middle", "bold")   # as on the board
        s.text(X(cx), Y(15.6), f"V{i + 1}", 11, "white", "middle", "bold")
    for i, cx in enumerate(L.tc_x):
        s.text(X(cx), Y(L.term_y_bot - 6.4), f"− TC{i + 1} +", 11, "white", "middle", "bold")
    for i, cx in enumerate(L.out_x):
        s.text(X(cx), Y(L.term_y_bot - 6.4), f"OUT{i + 1}", 11, "white", "middle", "bold")
    s.text(X(L.j1_cx), Y(L.term_y_bot - 6.4), "+ 24V IN −", 11, "white", "middle", "bold")
    cur_t, volt_t = ("4-20 mA INPUTS:  + loop power out,  − loop current in",
                     "0-10 V INPUTS:  GND,  SIG,  +24V sensor supply")
    if len(L.cur_x) >= 4 and len(L.volt_x) >= 4:       # each caption centred over its own channels
        s.text(X((L.cur_x[0] + L.cur_x[-1]) / 2), Y(22.5), cur_t, 13, "white", "middle")
        s.text(X((L.volt_x[0] + L.volt_x[-1]) / 2), Y(22.5), volt_t, 13, "white", "middle")
    else:                                               # few channels: both captions, left-aligned
        if L.cur_x:
            s.text(X(3), Y(22.5), cur_t, 13, "white")
        if L.volt_x:
            s.text(X(3), Y(27.0), volt_t, 13, "white")
    s.text(X((L.out_x[0] + L.out_x[-1]) / 2), Y(L.term_y_bot - 13),
           "OUTPUTS:  left +24V,  right SW (switched to 0 V when on)", 13, "white", "middle")
    # Pico, Qwiic
    px, py, _ = L.pos["U1"]
    s.box(X(px - 25.5), Y(py - 10.5), 51 * k, 21 * k, fill="#3a9a4a", stroke="#1b5e20", r=4)
    s.text(X(px), Y(py + 1.5), "Raspberry Pi Pico", 15, "white", "middle", "bold")
    usb_x = X(L.W) + 20 if L.compact else X(0) - 20          # USB end of the Pico, past the edge
    s.box(usb_x - 28 if L.compact else usb_x, Y(py) - 14, 28, 28, fill="#cfd8dc", stroke="#607d8b", r=3)
    if d.qwiic:
        qx, qy, _ = L.pos["J501"]
        s.box(X(qx) - 12, Y(qy) - 22, 24, 44, fill="#eceff1", stroke="#607d8b", r=2)
        s.text(X(qx) - 20, Y(qy) + 4, "Qwiic", 12, "white", "end", "bold")
    tx, ty = (L.W - 34.0, 52.0) if L.compact else (L.W / 2 + 40, 66.0)
    s.text(X(tx), Y(ty), f"IO-BOARD REV {d.rev}", 20, "white", "middle", "bold")
    s.text(X(tx), Y(ty + 7), f"{L.W:.0f} x {L.H:.0f} mm", 14, "#d0e8d6", "middle")

    # ---- field devices, top: transmitter on I1, 0-10 V sensor on V1
    (p_plus, p_minus) = cur[0]
    s.block(30, 80, 220, 96, "2-wire transmitter", "4-20 mA, e.g. pressure", BLUE)
    s.line([(80, 176), (80, 236), (p_plus[0], 236), (p_plus[0], p_plus[1])], RED, 3)
    s.line([(200, 176), (200, 216), (p_minus[0], 216), (p_minus[0], p_minus[1])], BLACK, 3)
    s.text(72, 212, "+", 18, RED, "end", weight="bold")
    s.text(208, 204, "−", 18, BLACK, weight="bold")
    (v0, vs, v24) = volt[0]
    vb = min(520, vs[0] - 102)                    # the sensor box sits above V1 (x = 520 on rev B)
    s.block(vb, 70, 250, 106, "3-wire 0-10 V sensor", "powered by the board\ne.g. humidity, position", BLUE)
    s.line([(vb + 40, 176), (vb + 40, 244), (v0[0], 244), (v0[0], v0[1])], BLACK, 3)
    s.line([(vs[0], 176), (vs[0], vs[1])], BLUE, 3)
    s.line([(vb + 210, 176), (vb + 210, 210), (v24[0], 210), (v24[0], v24[1])], RED, 3)
    s.text(vb + 34, 200, "0V", 13, BLACK, "end", "bold")
    s.text(vs[0] + 6, 200, "SIG", 13, BLUE, weight="bold")
    s.text(vb + 216, 200, "+24V", 13, RED, weight="bold")
    s.text(1090, 96, "Loops and sensors are powered", 15, BLUE, "middle", "bold")
    s.text(1090, 116, "by the board: no extra supply.", 15, BLUE, "middle", "bold")
    s.text(1090, 140, "4-20 mA: limited to 30 mA per loop.\n0-10 V: 100 mA resettable fuse\non each sensor supply.",
           13, MUTED, "middle")

    # ---- field devices, bottom: thermocouple on TC1, valve on OUT1, supply on J1
    bot = Y(L.H) + 130
    (t_minus, t_plus) = tcs[0]
    s.block(40, bot, 220, 90, "Thermocouple", "2 wires, any type;\nset the type in software", PURPLE, "#faf5fc")
    s.line([(t_plus[0], t_plus[1]), (t_plus[0], bot - 34), (200, bot - 34), (200, bot)], "#f9a825", 4)
    s.line([(t_minus[0], t_minus[1]), (t_minus[0], bot - 60), (100, bot - 60), (100, bot)], RED, 4)
    s.text(208, bot - 10, "+ (type K: yellow)", 12, "#8d6e00", weight="bold")
    s.text(92, bot - 10, "− (red)", 12, RED, "end", "bold")
    (o24, osw) = outs[0]
    s.block(390, bot, 220, 90, "Solenoid valve", "24 V coil, ≤ 2 A", ORANGE)
    s.line([(o24[0], o24[1]), (o24[0], bot - 60), (440, bot - 60), (440, bot)], RED, 3)
    s.line([(osw[0], osw[1]), (osw[0], bot - 34), (560, bot - 34), (560, bot)], BLACK, 3)
    s.text(446, bot - 66, "+24V", 13, RED, weight="bold")
    s.text(566, bot - 40, "SW", 13, BLACK, weight="bold")
    (jp, jm) = j1
    sb = min(1000, jp[0] - 40)                    # the supply box sits under J1 (x = 1000 on rev B)
    s.block(sb, bot, 230, 90, "24 V DC supply", "≥ total load + 1.5 A", RED, "#fdf0f0")
    s.line([(jp[0], jp[1]), (jp[0], bot)], RED, 3)
    s.line([(jm[0], jm[1]), (jm[0], bot - 34), (sb + 180, bot - 34), (sb + 180, bot)], BLACK, 3)
    s.text(jp[0] - 8, bot - 14, "+V", 14, RED, "end", "bold")
    s.text(sb + 186, bot - 40, "0V", 14, BLACK, weight="bold")
    s.text(670, bot + 134, "Every output has a flyback diode and a status LED: inductive loads are fine.  "
           "2 A per output, about 8 A for all of them together (10 A fuse).", 13, MUTED, "middle")
    s.text(670, bot + 154, "Thermocouples sit on the isolated island: a probe touching grounded metal "
           "does not disturb the other channels.", 13, MUTED, "middle")
    # PC
    pc_x = usb_x + 60 if L.compact else 20
    s.block(pc_x, Y(py) + 90, 150, 90, "PC / laptop", "USB to the\nPico's micro-B", INK)
    s.line([(pc_x + 75, Y(py) + 90), (pc_x + 75, Y(py)), (usb_x, Y(py))], INK, 4)
    return s


# ---------------------------------------------------------------- channel diagrams

def current_channel(d):
    s = Svg(1060, 600)
    s.text(530, 34, f"One 4-20 mA input (x{d.n_cur})", 22, INK, "middle", "bold")
    edge = 660
    s.line([(edge, 60), (edge, 510)], MUTED, 2, dash="8 6")
    s.text(edge - 10, 80, "board", 14, MUTED, "end", italic=True)
    s.text(edge + 10, 80, "field", 14, MUTED, italic=True)
    s.line([(380, 70), (520, 70)], RED, 3)
    s.text(380, 62, "+24 V", 15, RED, weight="bold")
    s.line([(440, 70), (440, 96)], RED, 2)
    s.diode(440, 115, "down", RED, fill="#fdf0f0")
    s.text(462, 112, "current limiter", 14, INK, weight="bold")
    s.text(462, 130, "30 mA max (NSI45030AZ)", 13, MUTED)
    s.line([(440, 134), (440, 190), (620, 190)], RED, 2.5)
    s.screw(628, 190)
    s.text(628, 172, "+", 20, RED, "middle", "bold")
    s.block(760, 160, 220, 170, "2-wire\ntransmitter", "", BLUE)
    s.line([(636, 190), (760, 190)], RED, 3)
    s.line([(636, 300), (760, 300)], BLACK, 3)
    s.text(700, 182, "LOOP+", 13, RED, "middle")
    s.text(700, 318, "SIG−", 13, BLACK, "middle")
    s.text(870, 290, "sets the current:\n4 mA = 0 %\n20 mA = 100 %", 13, MUTED, "middle")
    s.screw(628, 300)
    s.text(628, 330, "−", 22, BLACK, "middle", "bold")
    s.line([(620, 300), (440, 300), (440, 326)], BLUE, 2.5)
    s.diode(440, 345, "down", BLUE, fill="#eef4fc")
    s.text(462, 342, "current limiter", 14, INK, weight="bold")
    s.text(462, 360, "30 mA max", 13, MUTED)
    s.line([(440, 364), (440, 400)], BLUE, 2.5)
    s.dot(440, 400, BLUE)
    s.resistor(440, 455, True, "120 Ω 0.1 %\nshunt", BLUE)
    s.gnd(440, 492)
    s.text(462, 548, "4 mA → 0.48 V  ·  20 mA → 2.40 V", 14, BLUE, weight="bold")
    s.line([(440, 400), (382, 400)], BLUE, 2)
    s.resistor(347, 400, False, "1 kΩ", BLUE)
    s.line([(312, 400), (250, 400)], BLUE, 2)
    s.dot(272, 400, BLUE)
    s.cap(272, 455, "10 nF", BLUE)
    s.gnd(272, 487)
    s.box(190, 300, 130, 56, fill="#f5f7fa", stroke=MUTED, r=6)
    s.text(255, 324, "clamp 0-3.3 V", 13, INK, "middle")
    s.text(255, 342, "(BAT54S)", 13, MUTED, "middle")
    s.line([(255, 356), (255, 400)], MUTED, 1.5)
    s.box(50, 365, 150, 70, fill="#eef4fc", stroke=BLUE)
    s.text(125, 395, "ADS1115", 16, BLUE, "middle", "bold")
    s.text(125, 415, "16-bit ADC", 13, MUTED, "middle")
    s.line([(250, 400), (202, 400)], BLUE, 2, arrow=True)
    s.text(125, 470, "≈ 1 µA per count", 14, BLUE, "middle", "bold")
    s.text(125, 490, "to the Pico over I²C", 13, MUTED, "middle")
    s.text(820, 420, "Why two limiters?", 15, INK, "middle", "bold")
    s.text(820, 442, "A wire shorted to 0 V or to +24 V,\nor a loop wired backwards, still sees\nat most 30 mA: nothing burns, the\n"
           "channel simply reads out of range.", 13, MUTED, "middle")
    return s


def voltage_channel(d):
    s = Svg(1060, 540)
    s.text(530, 34, f"One 0-10 V input with its sensor supply (x{d.n_volt})", 22, INK, "middle", "bold")
    edge = 690
    s.line([(edge, 60), (edge, 450)], MUTED, 2, dash="8 6")
    s.text(edge - 10, 80, "board", 14, MUTED, "end", italic=True)
    s.text(edge + 10, 80, "field", 14, MUTED, italic=True)
    # supply
    s.line([(420, 120), (500, 120)], RED, 3)
    s.text(420, 108, "+24 V", 15, RED, weight="bold")
    s.box(500, 108, 70, 24, fill="#fdf0f0", stroke=RED, r=3)
    s.line([(496, 140), (574, 100)], RED, 1.5)
    s.text(535, 160, "100 mA PTC", 13, INK, "middle", "bold")
    s.text(535, 176, "resets itself", 13, MUTED, "middle")
    s.line([(570, 120), (720, 120)], RED, 3)
    s.screw(728, 120)
    s.text(712, 106, "+24V", 13, RED, "end", "bold")
    # sensor
    s.block(800, 100, 200, 260, "0-10 V\nsensor", "", BLUE)
    s.line([(736, 120), (800, 120)], RED, 3)
    s.line([(736, 240), (800, 240)], BLUE, 3)
    s.line([(736, 340), (800, 340)], BLACK, 3)
    s.text(900, 290, "3-wire: supply,\nsignal, return", 13, MUTED, "middle")
    s.screw(728, 240)
    s.text(712, 226, "SIG", 13, BLUE, "end", "bold")
    s.screw(728, 340)
    s.text(712, 326, "GND", 13, BLACK, "end", "bold")
    s.line([(720, 340), (676, 340), (676, 376)], BLACK, 2.5)
    s.gnd(676, 376)
    # divider
    s.line([(720, 240), (560, 240), (560, 262)], BLUE, 2.5)
    s.resistor(560, 290, True, "15 kΩ 0.1 %", BLUE, length=60)
    s.line([(560, 320), (560, 340)], BLUE, 2)
    s.dot(560, 340, BLUE)
    s.resistor(560, 380, True, "4.99 kΩ 0.1 %", BLUE, length=60)
    s.line([(560, 410), (560, 424)], BLACK, 2)
    s.gnd(560, 424)
    s.line([(560, 340), (482, 340)], BLUE, 2)
    s.resistor(447, 340, False, "1 kΩ", BLUE)
    s.line([(412, 340), (300, 340)], BLUE, 2)
    s.dot(372, 340, BLUE)
    s.cap(372, 395, "10 nF", BLUE)
    s.gnd(372, 427)
    s.box(250, 245, 120, 50, fill="#f5f7fa", stroke=MUTED, r=6)
    s.text(310, 266, "clamp 0-3.3 V", 13, INK, "middle")
    s.text(310, 283, "(BAT54S)", 13, MUTED, "middle")
    s.line([(310, 295), (310, 340)], MUTED, 1.5)
    s.box(50, 305, 150, 70, fill="#eef4fc", stroke=BLUE)
    s.text(125, 335, "ADS1115", 16, BLUE, "middle", "bold")
    s.text(125, 355, "16-bit ADC", 13, MUTED, "middle")
    s.line([(300, 340), (202, 340)], BLUE, 2, arrow=True)
    s.text(125, 410, "≈ 0.5 mV per count", 14, BLUE, "middle", "bold")
    s.text(125, 430, "at the terminal", 13, MUTED, "middle")
    s.text(530, 484, "10 V at SIG → 2.496 V at the ADC.  The divider loads the sensor with about 20 kΩ.",
           14, INK, "middle")
    s.text(530, 506, "Readings are valid up to about 13 V (3.3 V at the ADC); the clamp protects it from up to +24 V.",
           13, MUTED, "middle")
    return s


def tc_channel(d):
    s = Svg(1060, 560)
    s.text(530, 34, f"One thermocouple input on the isolated island (x{d.n_tc})", 22, INK, "middle", "bold")
    s.box(180, 60, 860, 400, fill="#faf5fc", stroke=PURPLE, r=10, width=1.6, dash="7 5")
    s.text(196, 84, "isolated island: +3V3_ISO and GND_ISO from the ISOW7741's built-in DC-DC converter",
           13, PURPLE, weight="bold")
    edge = 860
    s.line([(edge, 100), (edge, 440)], MUTED, 2, dash="8 6")
    s.text(edge - 10, 118, "board", 14, MUTED, "end", italic=True)
    s.text(edge + 10, 118, "field", 14, MUTED, italic=True)
    # probe
    s.box(950, 380, 70, 34, fill="#eceff1", stroke=INK, r=4)
    s.text(985, 402, "hot end", 13, INK, "middle")
    s.line([(896, 200), (960, 200), (975, 380)], "#f9a825", 4)
    s.line([(896, 300), (950, 300), (995, 380)], RED, 4)
    s.text(950, 190, "TC+", 13, "#8d6e00", "middle", "bold")
    s.text(940, 290, "TC−", 13, RED, "middle", "bold")
    s.screw(888, 200)
    s.screw(888, 300)
    # input filter
    s.line([(880, 200), (562, 200)], PURPLE, 2.5)
    s.line([(880, 300), (562, 300)], PURPLE, 2.5)
    s.dot(780, 200, PURPLE)
    s.dot(780, 300, PURPLE)
    s.line([(780, 200), (780, 244)], PURPLE, 2)
    s.line([(766, 244), (794, 244)], PURPLE, 3)
    s.line([(766, 254), (794, 254)], PURPLE, 3)
    s.line([(780, 254), (780, 300)], PURPLE, 2)
    s.text(800, 254, "100 nF", 13, PURPLE)
    for x, y0 in ((680, 200), (680, 300)):
        s.dot(x, y0, PURPLE)
        s.line([(x, y0), (x, y0 + 22)], PURPLE, 2)
        s.line([(x - 12, y0 + 22), (x + 12, y0 + 22)], PURPLE, 3)
        s.line([(x - 12, y0 + 30), (x + 12, y0 + 30)], PURPLE, 3)
        s.line([(x, y0 + 30), (x, y0 + 44)], PURPLE, 2)
        s.gnd(x, y0 + 44, PURPLE)
        s.text(x - 18, y0 + 32, "10 nF", 13, PURPLE, "end")
    s.text(720, 410, "RF filter: keeps radio noise\nout of the microvolt signal", 13, MUTED, "middle")
    # converter
    s.box(400, 170, 160, 160, fill="#f3e5f5", stroke=PURPLE)
    s.text(480, 226, "MAX31856", 17, PURPLE, "middle", "bold")
    s.text(480, 250, "cold-junction\ncompensated,\n19-bit", 13, MUTED, "middle")
    s.text(566, 192, "T+", 12, PURPLE)
    s.text(566, 292, "T−", 12, PURPLE)
    # isolator and Pico
    s.box(220, 200, 110, 100, fill="white", stroke=PURPLE, r=6)
    s.text(275, 238, "digital", 13, INK, "middle", "bold")
    s.text(275, 256, "isolators", 13, INK, "middle", "bold")
    s.text(275, 276, "4 mm barrier", 12, MUTED, "middle")
    arrow2(s, (332, 250), (398, 250), PURPLE)
    s.text(365, 240, "SPI", 13, PURPLE, "middle")
    s.box(30, 200, 110, 100, fill="#eef7ee", stroke=GREEN, r=6)
    s.text(85, 245, "Pico", 16, GREEN, "middle", "bold")
    s.text(85, 265, "SPI0", 13, MUTED, "middle")
    arrow2(s, (142, 250), (218, 250), GREEN)
    s.text(530, 494, "Converter error: cold junction ±0.7 °C max (−20 to +85 °C), thermocouple voltage ±0.15 %.  "
           "Standard type K wire adds ±2.2 °C.", 13, INK, "middle")
    s.text(530, 514, "The firmware sets the type per channel and the 50 / 60 Hz filter, and reports open-circuit "
           "and range faults instead of a temperature.", 13, INK, "middle")
    return s


def output_channel(d):
    s = Svg(1060, 560)
    s.text(530, 34, f"One output channel (x{d.n_out})", 22, INK, "middle", "bold")
    edge = 800
    s.line([(edge, 50), (edge, 470)], MUTED, 2, dash="8 6")
    s.text(edge - 10, 66, "board", 14, MUTED, "end", italic=True)
    s.text(edge + 10, 66, "field", 14, MUTED, italic=True)
    s.line([(500, 110), (775, 110)], RED, 3)
    s.text(500, 100, "+24 V", 15, RED, weight="bold")
    s.screw(783, 110)
    s.text(772, 96, "+24V", 13, RED, "end", "bold")
    s.line([(540, 110), (540, 140)], RED, 2)
    s.resistor(540, 172, True, "10 kΩ", INK, length=64)
    s.line([(540, 204), (540, 226)], INK, 2)
    s.diode(540, 240, "down", GREEN, fill="#c8f0c8")
    s.text(562, 246, "LED: on = output on", 13, GREEN)
    s.line([(540, 254), (540, 300)], INK, 2)
    s.diode(700, 205, "up", INK)
    s.line([(700, 110), (700, 191)], INK, 2)
    s.line([(700, 219), (700, 300)], INK, 2)
    s.text(718, 196, "flyback", 13, INK)
    s.text(718, 213, "diode", 13, INK)
    s.dot(540, 110, RED)
    s.dot(700, 110, RED)
    s.line([(540, 300), (775, 300)], ORANGE, 3)
    s.dot(620, 300, ORANGE)
    s.dot(700, 300, ORANGE)
    s.screw(783, 300)
    s.text(772, 326, "SW", 13, ORANGE, "end", "bold")
    s.block(860, 150, 160, 110, "Load", "valve, relay,\nlamp...", ORANGE)
    s.line([(791, 110), (940, 110), (940, 150)], RED, 3)
    s.line([(791, 300), (940, 300), (940, 260)], BLACK, 3)
    s.line([(620, 300), (620, 340)], ORANGE, 3)
    s.box(580, 340, 80, 80, fill="#fff4ec", stroke=ORANGE)
    s.text(620, 372, "MOSFET", 14, ORANGE, "middle", "bold")
    s.text(620, 390, "AOD4184A", 12, MUTED, "middle")
    s.line([(620, 420), (620, 455)], BLACK, 3)
    s.gnd(620, 455)
    gp = sorted(g for g, n in d.gpio.items() if n.startswith("DRV"))
    oe = [g for g, n in d.gpio.items() if n == "OE_N"]
    s.box(40, 345, 130, 70, fill="#eef7ee", stroke=GREEN)
    s.text(105, 372, f"Pico GP{gp[0]}", 15, GREEN, "middle", "bold")
    s.text(105, 392, f"(GP{gp[0]}-{gp[-1]} = OUT1-{len(gp)})", 12, MUTED, "middle")
    s.line([(170, 380), (240, 380)], GREEN, 2)
    s.add(f"<polygon points='240,350 240,410 300,380' fill='#eef7ee' stroke='{GREEN}' stroke-width='2'/>")
    s.text(270, 432, "74AHCT541", 13, INK, "middle", "bold")
    s.text(270, 449, "3.3 V → 5 V", 12, MUTED, "middle")
    s.line([(300, 380), (330, 380)], INK, 2)
    s.resistor(365, 380, False, "100 Ω", INK)
    s.line([(400, 380), (580, 380)], INK, 2)
    s.text(540, 372, "gate", 12, MUTED, "middle")
    s.dot(460, 380)
    s.resistor(460, 425, True, "100 kΩ", INK, length=64)
    s.gnd(460, 457)
    s.line([(270, 352), (270, 290)], GREEN, 1.5, dash="5 4")
    s.text(270, 282, f"enable: GP{oe[0]} low" if oe else "enable", 13, GREEN, "middle", "bold")
    s.text(270, 264, "(pulled high: all outputs off at power-up)", 12, MUTED, "middle")
    s.text(530, 505, "GPIO high → MOSFET on → SW pulled to 0 V → load gets 24 V  ·  2 A per output, "
           "about 8 A for all outputs together", 14, INK, "middle")
    return s


def main():
    d = D.build()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "input_channel.svg").unlink(missing_ok=True)        # rev A name
    jobs = [("overview", overview), ("wiring", wiring)]
    for n, name, fn in ((d.n_cur, "current_channel", current_channel), (d.n_volt, "voltage_channel", voltage_channel),
                        (d.n_tc, "tc_channel", tc_channel), (d.n_out, "output_channel", output_channel)):
        if n:
            jobs.append((name, fn))
    for name, fn in jobs:
        (OUT / f"{name}.svg").write_text(fn(d).render())
        print("wrote", OUT / f"{name}.svg")


if __name__ == "__main__":
    main()
