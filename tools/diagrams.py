"""Draw the README diagrams as plain SVG (docs/img/*.svg). No dependencies.

Run:  python tools/diagrams.py

  overview.svg        what talks to what
  wiring.svg          where field wires go; terminal positions are the board's, to scale
  input_channel.svg   one 4-20 mA input, simplified schematic
  output_channel.svg  one 24 V output, simplified schematic

Every connection drawn here was checked against the schematic netlist
(J pin 2 = LOOP+ / +24V, pin 1 = SIG- / SW on the outputs is pin 2; see README).
"""
import pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "img"

FONT = "font-family='Helvetica, Arial, sans-serif'"
INK = "#1f2933"
MUTED = "#52606d"
RED = "#c62828"        # +24 V
BLACK = "#263238"      # GND / return
BLUE = "#1565c0"       # inputs / measurement
ORANGE = "#e65100"     # outputs
GREEN = "#2e7d32"      # logic / Pico
BOARD = "#2f5d3a"
TERM = "#3fa66a"


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.items = w, h, []
        self.items.append(f"<rect width='{w}' height='{h}' fill='white'/>")

    def add(self, s):
        self.items.append(s)

    def text(self, x, y, s, size=15, color=INK, anchor="start", weight="normal", italic=False):
        style = " font-style='italic'" if italic else ""
        for i, line in enumerate(s.split("\n")):
            self.add(f"<text x='{x}' y='{y + i * size * 1.25:.1f}' {FONT} font-size='{size}' fill='{color}' "
                     f"text-anchor='{anchor}' font-weight='{weight}'{style}>{esc(line)}</text>")

    def line(self, pts, color=INK, width=2, dash=None, arrow=False):
        d = " ".join(f"{x},{y}" for x, y in pts)
        extra = f" stroke-dasharray='{dash}'" if dash else ""
        if arrow:
            extra += f" marker-end='url(#arrow-{color[1:]})'"
            self.markers.add(color)
        self.add(f"<polyline points='{d}' fill='none' stroke='{color}' stroke-width='{width}' "
                 f"stroke-linejoin='round' stroke-linecap='round'{extra}/>")

    def box(self, x, y, w, h, fill="white", stroke=INK, r=8, width=2):
        self.add(f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='{r}' fill='{fill}' "
                 f"stroke='{stroke}' stroke-width='{width}'/>")

    def block(self, x, y, w, h, title, sub="", color=INK, fill="#f5f7fa"):
        self.box(x, y, w, h, fill=fill, stroke=color)
        n = sub.count("\n") + 1 if sub else 0
        ty = y + h / 2 - (n * 14 * 1.25) / 2 + 5
        self.text(x + w / 2, ty, title, 17, color, "middle", "bold")
        if sub:
            self.text(x + w / 2, ty + 22, sub, 14, MUTED, "middle")

    def dot(self, x, y, color=INK, r=4):
        self.add(f"<circle cx='{x}' cy='{y}' r='{r}' fill='{color}'/>")

    def screw(self, x, y, r=7):
        self.add(f"<circle cx='{x}' cy='{y}' r='{r}' fill='#e8e8e8' stroke='#555' stroke-width='1.5'/>")
        self.add(f"<line x1='{x - r * 0.6}' y1='{y + r * 0.6}' x2='{x + r * 0.6}' y2='{y - r * 0.6}' "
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
        defs = "".join(
            f"<marker id='arrow-{c[1:]}' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' "
            f"markerHeight='7' orient='auto-start-reverse'><path d='M0,0 L10,5 L0,10 z' fill='{c}'/></marker>"
            for c in sorted(self.markers))
        return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{self.w}' height='{self.h}' "
                f"viewBox='0 0 {self.w} {self.h}' xml:space='preserve'><defs>{defs}</defs>" + "".join(self.items) + "</svg>\n")

    markers = set()


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def overview():
    s = Svg(1120, 600)
    s.markers = set()
    s.text(560, 36, "How it fits together", 22, INK, "middle", "bold")
    # row 1: measurement chain (right to left)
    s.block(860, 70, 230, 100, "16 field transmitters", "2-wire 4-20 mA: pressure,\nflow, level, temperature...", BLUE)
    s.block(590, 70, 220, 100, "Loop power", "24 V per loop, current-limited\nto 30 mA, 120 Ω shunt", BLUE)
    s.block(340, 70, 200, 100, "4x ADS1115", "16-bit ADCs, I²C\n0x48 - 0x4B", BLUE)
    s.line([(860, 120), (812, 120)], BLUE, 3, arrow=True)
    s.text(836, 110, "mA", 13, BLUE, "middle")
    s.line([(590, 120), (542, 120)], BLUE, 3, arrow=True)
    s.text(566, 110, "V", 13, BLUE, "middle")
    # row 2: Pico, PC, power
    s.block(340, 255, 200, 100, "Raspberry Pi Pico", "your firmware", GREEN, "#eef7ee")
    s.block(40, 255, 200, 100, "PC / laptop", "logging, control,\nyour software", INK)
    s.line([(338, 305), (242, 305)], INK, 3, arrow=True)
    s.line([(242, 305), (338, 305)], INK, 3, arrow=True)
    s.text(290, 295, "USB", 14, INK, "middle", "bold")
    s.line([(440, 172), (440, 253)], BLUE, 3, arrow=True)
    s.line([(440, 253), (440, 172)], BLUE, 3, arrow=True)
    s.text(450, 218, "I²C", 14, BLUE)
    s.block(860, 255, 230, 100, "24 V DC supply", "up to 10 A", RED, "#fdf0f0")
    s.block(590, 255, 220, 100, "Power entry", "10 A fuse, surge/reverse\nprotection, 5 V regulator", RED, "#fdf0f0")
    s.line([(860, 305), (812, 305)], RED, 3, arrow=True)
    s.line([(590, 305), (542, 305)], RED, 3, arrow=True)
    s.text(566, 295, "5 V", 13, RED, "middle")
    s.line([(700, 255), (700, 172)], RED, 3, arrow=True)
    s.text(708, 222, "+24 V", 13, RED)
    s.line([(700, 357), (700, 438)], RED, 3, arrow=True)
    s.text(708, 402, "+24 V", 13, RED)
    # row 3: output chain (left to right)
    s.block(340, 440, 200, 100, "Gate driver", "74HCT541, 3.3 -> 5 V\nall off until enabled", ORANGE, "#fff4ec")
    s.block(590, 440, 220, 100, "8 MOSFET switches", "AOD4184A, low-side\n2 A each, 8 A total", ORANGE, "#fff4ec")
    s.block(860, 440, 230, 100, "8 loads", "solenoid valves, relays,\npumps, lamps, heaters", ORANGE)
    s.line([(440, 357), (440, 438)], ORANGE, 3, arrow=True)
    s.text(450, 402, "8 GPIO + enable", 14, ORANGE)
    s.line([(542, 490), (588, 490)], ORANGE, 3, arrow=True)
    s.line([(812, 490), (858, 490)], ORANGE, 3, arrow=True)
    s.text(560, 584, "Blue: measurement  ·  Orange: switching  ·  Red: power", 14, MUTED, "middle", italic=True)
    return s


def wiring():
    k, ox, oy = 4.0, 230, 250          # px per mm, board origin
    X = lambda mm: ox + mm * k
    Y = lambda mm: oy + mm * k
    s = Svg(1240, 1060)
    s.markers = set()
    s.text(620, 36, "Wiring it up (top view, terminals to scale)", 22, INK, "middle", "bold")
    s.box(X(0), Y(0), 196 * k, 132 * k, fill=BOARD, stroke="#1b3a24", r=10, width=3)
    for hx, hy in ((4, 4), (192, 4), (4, 128), (192, 128)):
        s.add(f"<circle cx='{X(hx)}' cy='{Y(hy)}' r='{1.6 * k}' fill='white' stroke='#1b3a24'/>")

    def block(cx_mm, top):
        """2-pole terminal block centred at cx_mm; on the top or bottom board edge."""
        w, h = 10.16 * k, 9 * k
        y = Y(0) - h * 0.35 if top else Y(132) - h * 0.65
        s.box(X(cx_mm) - w / 2, y, w, h, fill=TERM, stroke="#1e5631", r=2)
        sy = y + h * 0.42 if top else y + h * 0.58
        s.screw(X(cx_mm - 2.54), sy)
        s.screw(X(cx_mm + 2.54), sy)
        return (X(cx_mm - 2.54), sy), (X(cx_mm + 2.54), sy)

    # inputs: J2..J17, pin 2 (LOOP+) on the left, pin 1 (SIG-) on the right
    ins = []
    for i in range(16):
        cx = 16.0 + 11.0 * i
        ins.append(block(cx, True))
        s.text(X(cx), Y(9.6), f"+ {i + 1} −", 12, "white", "middle", "bold")
    s.text(X(98), Y(16.5), "INPUTS 1-16  ·  (+) LOOP+: loop power out  ·  (−) SIG−: loop current back in", 14, "white", "middle")
    # outputs J18..J25: pin 1 = +24V (left), pin 2 = SW (right); J1: +24V, GND
    outs = []
    for i in range(8):
        cx = 58.0 + 13.0 * i
        outs.append(block(cx, False))
        s.text(X(cx), Y(121.3), f"OUT{i + 1}", 12, "white", "middle", "bold")
    s.text(X(104), Y(115.5), "OUTPUTS 1-8  ·  left: +24V  ·  right: SW, switched to 0 V when on", 14, "white", "middle")
    pwr = block(170.54, False)
    s.text(X(170.54), Y(121.3), "24V IN", 12, "white", "middle", "bold")
    # Pico + USB
    s.box(X(0.5), Y(69), 51 * k, 21 * k, fill="#3a9a4a", stroke="#1b5e20", r=4)
    s.text(X(26), Y(80.8), "Raspberry Pi Pico", 15, "white", "middle", "bold")
    s.box(X(0) - 18, Y(80) - 14, 26, 28, fill="#cfd8dc", stroke="#607d8b", r=3)
    s.text(X(98), Y(62), "16x 4-20 mA / 8x 24 V OUT", 18, "white", "middle", "bold")
    s.text(X(98), Y(70), "196 x 132 mm", 14, "#d0e8d6", "middle")

    # field: transmitter on CH1
    tx = (60, 70, 200, 92)
    s.block(*tx, "2-wire transmitter", "e.g. pressure sensor\n4-20 mA", BLUE)
    (lp, sg) = ins[0]
    s.line([(110, 162), (110, 210), (lp[0], 210), (lp[0], lp[1])], RED, 3)
    s.line([(210, 162), (210, 188), (sg[0], 188), (sg[0], sg[1])], BLACK, 3)
    s.text(96, 200, "+", 18, RED, "end", weight="bold")
    s.text(218, 182, "−", 18, BLACK, weight="bold")
    # second transmitter on CH16
    s.block(980, 70, 200, 92, "2-wire transmitter", "e.g. flow meter\n4-20 mA", BLUE)
    (lp, sg) = ins[15]
    s.line([(1030, 162), (1030, 188), (lp[0], 188), (lp[0], lp[1])], RED, 3)
    s.line([(1130, 162), (1130, 210), (sg[0], 210), (sg[0], sg[1])], BLACK, 3)
    s.text(1022, 182, "+", 18, RED, "end", weight="bold")
    s.text(1138, 204, "−", 18, BLACK, weight="bold")
    s.text(620, 96, "The board powers each loop: no extra supply in the loop.", 15, BLUE, "middle", "bold")
    s.text(620, 118, "Same for channels 2-15. About 20 V reaches the transmitter at 20 mA;", 14, MUTED, "middle")
    s.text(620, 136, "a shorted or miswired loop is held at 30 mA.", 14, MUTED, "middle")

    # loads on OUT1 and OUT8
    def load(term, x, title, sub):
        (p24, sw) = term
        s.block(x, 885, 190, 90, title, sub, ORANGE)
        s.line([(p24[0], p24[1]), (p24[0], 845), (x + 50, 845), (x + 50, 885)], RED, 3)
        s.line([(sw[0], sw[1]), (sw[0], 860), (x + 140, 860), (x + 140, 885)], BLACK, 3)
    load(outs[0], 150, "Solenoid valve", "24 V coil, ≤ 2 A")
    load(outs[7], 600, "Relay / pump / lamp", "24 V, ≤ 2 A")
    s.text(470, 1010, "Flyback diode and status LED on every output: inductive loads are fine. 8 A total.", 14, MUTED, "middle")
    # power supply on J1
    (vin, g) = pwr
    s.block(990, 885, 200, 90, "24 V DC supply", "≥ total load + 1 A", RED, "#fdf0f0")
    s.line([(vin[0], vin[1]), (vin[0], 845), (1040, 845), (1040, 885)], RED, 3)
    s.line([(g[0], g[1]), (g[0], 860), (1140, 860), (1140, 885)], BLACK, 3)
    s.text(1048, 878, "+V", 14, RED, weight="bold")
    s.text(1148, 878, "0V", 14, BLACK, weight="bold")
    # PC
    s.block(20, 480, 150, 90, "PC / laptop", "USB (micro-B\non the Pico)", INK)
    s.line([(170, 525), (X(0) - 18, Y(80))], INK, 4)
    return s


def input_channel():
    s = Svg(1060, 600)
    s.markers = set()
    s.text(530, 34, "One input channel (x16)", 22, INK, "middle", "bold")
    edge = 660
    s.line([(edge, 60), (edge, 510)], MUTED, 2, dash="8 6")
    s.text(edge - 10, 80, "board", 14, MUTED, "end", italic=True)
    s.text(edge + 10, 80, "field", 14, MUTED, italic=True)
    # +24 V rail and high-side limiter
    s.line([(380, 70), (520, 70)], RED, 3)
    s.text(380, 62, "+24 V", 15, RED, weight="bold")
    s.line([(440, 70), (440, 96)], RED, 2)
    s.diode(440, 115, "down", RED, fill="#fdf0f0")
    s.text(462, 112, "current limiter", 14, INK, weight="bold")
    s.text(462, 130, "30 mA max (NSI45030AZ)", 13, MUTED)
    s.line([(440, 134), (440, 190), (620, 190)], RED, 2.5)
    s.screw(628, 190)
    s.text(628, 172, "+", 20, RED, "middle", "bold")
    # transmitter
    s.block(760, 160, 220, 170, "2-wire\ntransmitter", "", BLUE)
    s.line([(636, 190), (760, 190)], RED, 3)
    s.line([(636, 300), (760, 300)], BLACK, 3)
    s.text(700, 182, "LOOP+", 13, RED, "middle")
    s.text(700, 318, "SIG−", 13, BLACK, "middle")
    s.text(870, 290, "sets the current:\n4 mA = 0 %\n20 mA = 100 %", 13, MUTED, "middle")
    # return path: low-side limiter, shunt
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
    # filter, clamp, ADC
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
    s.text(820, 442, "A wire shorted to 0 V or to +24 V,\nor a loop wired backwards, still sees\nat most 30 mA: nothing burns, the\nchannel simply reads out of range.",
           13, MUTED, "middle")
    return s


def output_channel():
    s = Svg(1060, 560)
    s.markers = set()
    s.text(530, 34, "One output channel (x8)", 22, INK, "middle", "bold")
    edge = 800
    s.line([(edge, 50), (edge, 470)], MUTED, 2, dash="8 6")
    s.text(edge - 10, 66, "board", 14, MUTED, "end", italic=True)
    s.text(edge + 10, 66, "field", 14, MUTED, italic=True)
    # +24 V rail to terminal
    s.line([(500, 110), (775, 110)], RED, 3)
    s.text(500, 100, "+24 V", 15, RED, weight="bold")
    s.screw(783, 110)
    s.text(772, 96, "+24V", 13, RED, "end", "bold")
    # LED + 10k, flyback diode, SW node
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
    # load
    s.block(860, 150, 160, 110, "Load", "valve, relay,\nlamp...", ORANGE)
    s.line([(791, 110), (940, 110), (940, 150)], RED, 3)
    s.line([(791, 300), (940, 300), (940, 260)], BLACK, 3)
    # MOSFET
    s.line([(620, 300), (620, 340)], ORANGE, 3)
    s.box(580, 340, 80, 80, fill="#fff4ec", stroke=ORANGE)
    s.text(620, 372, "MOSFET", 14, ORANGE, "middle", "bold")
    s.text(620, 390, "AOD4184A", 12, MUTED, "middle")
    s.line([(620, 420), (620, 455)], BLACK, 3)
    s.gnd(620, 455)
    # gate drive
    s.box(40, 345, 130, 70, fill="#eef7ee", stroke=GREEN)
    s.text(105, 372, "Pico GP6", 15, GREEN, "middle", "bold")
    s.text(105, 392, "(GP6-13 = OUT1-8)", 12, MUTED, "middle")
    s.line([(170, 380), (240, 380)], GREEN, 2)
    s.add(f"<polygon points='240,350 240,410 300,380' fill='#eef7ee' stroke='{GREEN}' stroke-width='2'/>")
    s.text(270, 432, "74HCT541", 13, INK, "middle", "bold")
    s.text(270, 449, "3.3 V → 5 V", 12, MUTED, "middle")
    s.line([(300, 380), (330, 380)], INK, 2)
    s.resistor(365, 380, False, "100 Ω", INK)
    s.line([(400, 380), (580, 380)], INK, 2)
    s.text(540, 372, "gate", 12, MUTED, "middle")
    s.dot(460, 380)
    s.resistor(460, 425, True, "100 kΩ", INK, length=64)
    s.gnd(460, 457)
    s.line([(270, 352), (270, 290)], GREEN, 1.5, dash="5 4")
    s.text(270, 282, "enable: GP14 low", 13, GREEN, "middle", "bold")
    s.text(270, 264, "(pulled high: all outputs off at power-up)", 12, MUTED, "middle")
    s.text(530, 505, "GPIO high → MOSFET on → SW pulled to 0 V → load gets 24 V  ·  2 A per output, 8 A total",
           14, INK, "middle")
    return s


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in (("overview", overview), ("wiring", wiring),
                     ("input_channel", input_channel), ("output_channel", output_channel)):
        (OUT / f"{name}.svg").write_text(fn().render())
        print("wrote", OUT / f"{name}.svg")


if __name__ == "__main__":
    main()
