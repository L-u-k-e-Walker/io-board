"""Board geometry: outline, isolation barrier, channel columns, and every part's position.

Units are mm, origin at the board's top-left corner, y pointing down (KiCad's convention).
Rotations are KiCad's: degrees, counter-clockwise as seen from the top.

Floor plan (8 of each channel type):

    +------------------------------------------------------------------------------+
    | I1 ... I8  4-20 mA terminals      | V1 ........ V8  0-10 V terminals        |  top edge
    | CCR / shunt / filter columns      | polyfuse / divider / filter columns     |
    |   ADC U501      ADC U502          |      ADC U503          ADC U504         |
    | [Pico, USB out the left edge] PS1 |                                Qwiic -> |
    |  isolators U601-U603 on the       |   74AHCT541                    24V LED  |
    |~~barrier~~~~~~~~~~~~~~~~~~~~~~~~~ |                                         |
    | isolated: MAX31856 x8         ;   |   AOD4184A outputs        fuse, TVS     |
    | TC1 ... TC8 terminals         ;   | OUT1 ............ OUT8      24V IN      |  bottom edge
    +------------------------------------------------------------------------------+

Compact floor plan (used automatically when the top edge leaves room, e.g. rev C, 2/2/2/8):

    +------------------------------------------------------------------+
    | I1 I2  V1 V2  inputs        |  PS1  [Pico, USB out the right edge] |
    | ADCs                        |                                    |
    |~~barrier~~~~~~~~~~~ 74AHCT541                                    |
    | TC1 TC2 (isolated) ; OUT1 ............ OUT8      fuse, TVS, 24V IN |
    +------------------------------------------------------------------+

The Pico and the 5 V regulator move into the empty top right, and everything below them moves
up by COMPACT_SHIFT, so the board is 26 mm shorter.

The thermocouple section sits in the bottom-left corner, separated from everything else by a
4.5 mm copper-free strip on every layer (the barrier). Only the isolators cross it.
"""
import math

H = 150.0                     # board height
TERM_Y_TOP = 5.6              # terminal pad row, top edge (keeps the pin-1 silk mark on the board)
TERM_INSET_BOTTOM = 6.5       # terminal pad row distance from the bottom edge (as rev A)
CUR_PITCH, VOLT_PITCH, TC_PITCH, OUT_PITCH = 11.0, 16.0, 11.0, 13.0
FIRST_CX = 14.0               # first column centre at the left edge (clear of the corner hole)
BARRIER_Y = 108.0             # centre line of the horizontal barrier strip
BARRIER_W = 4.5               # copper-free strip width
CORNER_R = 3.0                # outline corner radius
HOLE_INSET = 4.0              # mounting hole centres from the edges
PICO = (26.0, 77.0, 90)       # Pico centre and rotation: USB end over the left edge
PS1_POS = (58.0, 63.0)        # 5 V regulator
PS1_COURT_X = (-3.62, 8.58)   # its courtyard's x extent around that point (R-78 SIP3 footprint)
ADC_HALF_W = 5.3 + 0.5        # an ADC with its pull-up and bypass cap either side, plus clearance
ISO6740_X0, ISO6740_PITCH = 40.0, 18.0   # chip-select isolators along the barrier, after U601 at x = 20
ISOW_RIGHT = 26.5             # right edge of U601 and its capacitors
ISO6740_HALF_W = 5.5          # an ISO6740 with its capacitors
PICO_GROUP_W = 66.0           # compact plan: room the Pico (USB over the right edge) and PS1 need
COMPACT_SHIFT = 26.0          # compact plan: how far the lower half moves up


class Layout:
    def __init__(self, d):
        self.d = d
        n_cur, n_volt, n_tc, n_out = d.n_cur, d.n_volt, d.n_tc, d.n_out
        self.cur_x = [FIRST_CX + CUR_PITCH * i for i in range(n_cur)]
        v0 = (self.cur_x[-1] + 17.0) if n_cur else FIRST_CX + 3.0
        self.volt_x = [v0 + VOLT_PITCH * i for i in range(n_volt)]
        self.tc_x = [FIRST_CX + TC_PITCH * i for i in range(n_tc)]
        self.has_iso = n_tc > 0
        if n_tc:
            # wide enough for the thermocouple columns and for every isolator straddling the barrier
            n6740 = math.ceil((n_tc - 1) / 4)
            iso_right = ISO6740_X0 + ISO6740_PITCH * (n6740 - 1) + ISO6740_HALF_W if n6740 else ISOW_RIGHT
            self.barrier_x = max(self.tc_x[-1] + 9.5, iso_right + BARRIER_W / 2 + 0.5)
        else:
            self.barrier_x = None
        o0 = (self.barrier_x + 9.5) if n_tc else FIRST_CX + 50.0
        self.out_x = [o0 + OUT_PITCH * i for i in range(n_out)]
        self.j1_cx = (self.out_x[-1] + 14.0) if n_out else o0 + 14.0
        top_right = (self.volt_x[-1] + 8.16) if n_volt else ((self.cur_x[-1] + 5.62) if n_cur else 100.0)
        bottom_right = self.j1_cx - 2.54 + 17.0 + 3.4        # TVS D1 courtyard
        self.W = float(math.ceil(max(top_right + 7.84, bottom_right + 3.14, 150.0)))
        # compact plan when the Pico and regulator fit to the right of the top-edge inputs
        self.compact = self.W - (top_right + 7.84) >= PICO_GROUP_W
        self.dy = COMPACT_SHIFT if self.compact else 0.0
        self.H = H - self.dy
        self.barrier_y = BARRIER_Y - self.dy
        self.term_y_bot = self.H - TERM_INSET_BOTTOM
        self.pos = {}
        self._place()

    # ------------------------------------------------------------------ regions
    def outline(self):
        return [(0.0, 0.0), (self.W, 0.0), (self.W, self.H), (0.0, self.H)]

    def iso_rect(self):
        """The isolated island (inside the barrier strip)."""
        h = BARRIER_W / 2
        return [(0.0, self.barrier_y + h), (self.barrier_x - h, self.barrier_y + h),
                (self.barrier_x - h, self.H), (0.0, self.H)]

    def main_poly(self):
        """Everything outside the island and the barrier strip (an L shape)."""
        if not self.has_iso:
            return self.outline()
        h = BARRIER_W / 2
        return [(0.0, 0.0), (self.W, 0.0), (self.W, self.H), (self.barrier_x + h, self.H),
                (self.barrier_x + h, self.barrier_y - h), (0.0, self.barrier_y - h)]

    def barrier_poly(self):
        h = BARRIER_W / 2
        bx = self.barrier_x
        return [(0.0, self.barrier_y - h), (bx + h, self.barrier_y - h), (bx + h, self.H), (bx - h, self.H),
                (bx - h, self.barrier_y + h), (0.0, self.barrier_y + h)]

    def in_iso(self, x, y):
        return self.has_iso and x < self.barrier_x and y > self.barrier_y

    def holes(self):
        i = HOLE_INSET
        return [(i, i), (self.W - i, i), (i, self.H - i), (self.W - i, self.H - i)]

    def fiducials(self):
        return [(4.0, 50.0), (self.W - 4.0, 50.0), (round(self.W * 0.63, 1), 90.0 - self.dy)]

    # ------------------------------------------------------------------ placement
    def put(self, ref, x, y, rot=0):
        self.pos[ref] = (round(x, 3), round(y, 3), rot)

    def _place(self):
        d = self.d
        by = {}
        for p in d.parts:
            by.setdefault((p.block, p.ch, p.role), []).append(p.ref)

        def r(block, ch, role):
            return by[(block, ch, role)][0]

        # ---- current inputs (rev A channel layout)
        for i, cx in enumerate(self.cur_x, 1):
            self.put(r("cur", i, "terminal"), cx + 2.54, TERM_Y_TOP, 180)
            self.put(r("cur", i, "ccr_hi"), cx, 17.0, 90)
            self.put(r("cur", i, "ccr_lo"), cx, 28.5, -90)
            self.put(r("cur", i, "shunt"), cx, 37.5, 90)
            self.put(r("cur", i, "series"), cx + 3.4, 36.5, 90)
            self.put(r("cur", i, "filter"), cx + 3.4, 40.5, 90)
            self.put(r("cur", i, "clamp"), cx - 1.0, 44.5, 0)
        # ---- voltage inputs
        for i, cx in enumerate(self.volt_x, 1):
            self.put(r("volt", i, "terminal"), cx + 5.08, TERM_Y_TOP, 180)
            self.put(r("volt", i, "ptc"), cx + 5.08, 16.5, 90)       # bottom pad +24V, top pad -> pin 1
            self.put(r("volt", i, "div_top"), cx, 15.0, -90)          # pin 1 (SIG) on top
            self.put(r("volt", i, "div_bot"), cx, 19.0, -90)          # pin 1 (DIV) on top
            self.put(r("volt", i, "series"), cx - 3.0, 19.0, 90)
            self.put(r("volt", i, "filter"), cx - 3.0, 23.0, 90)
            self.put(r("volt", i, "clamp"), cx - 2.0, 27.0, 0)
        # ---- ADCs: under the middle of the four channels each one reads
        for a in d.adcs:
            k = int(a["ref"][1:]) - 500
            xs = self.cur_x if a["kind"] == "cur" else self.volt_x
            used = [xs[ch - 1] for kind_ch in a["inputs"] if kind_ch for ch in [kind_ch[1]]]
            x = sum(used) / len(used)
            y = 56.0 if a["kind"] == "cur" else 40.0
            if a["kind"] == "cur" and not self.compact:
                # The current ADCs' row runs just above the regulator: step one aside if it would
                # land on it (e.g. ADC 2 reading only channels 5-6).
                lo = PS1_POS[0] + PS1_COURT_X[0] - ADC_HALF_W
                hi = PS1_POS[0] + PS1_COURT_X[1] + ADC_HALF_W
                if lo < x < hi:
                    x = hi
            self.put(a["ref"], x, y, 0)
            self.put(f"C{500 + k}", x + 4.5, y + 0.5, 90)
            if a["alert"]:
                self.put(f"R{500 + k}", x - 4.5, y + 0.5, 90)
        if d.qwiic:
            self.put("J501", self.W - 4.4, 75.0, 90)
        # ---- power and Pico
        px, py, prot = PICO
        if self.compact:
            # The rev B group turned 180 degrees (USB out the right edge) into the top-right corner.
            # Each part keeps its offset from the Pico, rotated; PS1 sits 4 mm lower than that,
            # clear of the Pico's pin row.
            px, py, prot = self.W - 26.0, 20.0, -90
            def grp(x, y):
                return px - (x - PICO[0]), py - (y - PICO[1])
            self.put("R511", *grp(45.0, 62.5), 180)
            self.put("R512", *grp(45.0, 64.5), 180)
            self.put("D2", *grp(8.0, 62.5), 180)
            ps_x, ps_y = px - (PS1_POS[0] - PICO[0]), py - (PS1_POS[1] - PICO[1]) + 4.0
        else:
            self.put("R511", 45.0, 62.5, 0)
            self.put("R512", 45.0, 64.5, 0)
            self.put("D2", 8.0, 62.5, 0)
            ps_x, ps_y = PS1_POS
        self.put("U1", px, py, prot)
        self.put("PS1", ps_x, ps_y, 0)
        self.put("C2", ps_x - 1.0, ps_y + 5.5, 0)
        self.put("C3", ps_x + 5.5, ps_y + 5.5, 0)
        j1x = self.j1_cx - 2.54
        yb = self.term_y_bot
        self.put("J1", j1x, yb, 0)
        self.put("F1", j1x + 2.5, yb - 12.0, 0)
        self.put("C1", j1x + 8.0, yb - 24.5, 0)
        self.put("D1", j1x + 17.0, yb - 12.5, 90)
        self.put("D3", j1x + 11.5, 106.0 - self.dy, 0)
        self.put("R1", j1x + 11.5, 109.0 - self.dy, 0)
        # ---- outputs (rev A channel layout) and their buffer(s)
        for i, cx in enumerate(self.out_x, 1):
            self.put(r("out", i, "terminal"), cx - 2.54, yb, 0)
            self.put(r("out", i, "fet"), cx, self.H - 22.0, -90)
            self.put(r("out", i, "flyback"), cx + 5.3, self.H - 21.0, 90)
            self.put(r("out", i, "led"), cx - 5.0, self.H - 25.5, -90)
            self.put(r("out", i, "gate"), cx + 2.3, self.H - 31.5, 90)
            self.put(r("out", i, "pulldown"), cx - 1.0, self.H - 31.0, 90)
            self.put(r("out", i, "led_r"), cx - 5.0, self.H - 29.5, 90)
        for k in range(math.ceil(d.n_out / 8)):
            xs = self.out_x[8 * k: 8 * k + 8]
            bx = sum(xs) / len(xs) - 27.5 if len(xs) == 8 else xs[0] + 18.0
            # with very few outputs, stay left of the power LED (D3, R1) and keep room for C701/R701
            bx = min(bx, self.j1_cx - 2.54 - 1.0)
            self.put(f"U{701 + k}", bx, 103.0 - self.dy, -90)
            self.put(f"C{701 + k}", bx + 8.5, 106.5 - self.dy, 90)
        if d.n_out:
            self.put("R701", self.pos["U701"][0] + 8.5, 101.0 - self.dy, 90)
        # ---- isolation: isolators straddle the barrier, side 1 up, side 2 down
        if self.has_iso:
            yb_ = self.barrier_y
            self.put("U601", 20.0, yb_, -90)
            self.put("C603", 14.92, yb_ - 6.7, 180)      # 10 nF right at VDD / GND1
            self.put("C602", 14.92, yb_ - 8.3, 180)
            self.put("C601", 14.92, yb_ - 10.4, 180)
            self.put("C604", 25.7, yb_ - 7.7, 90)        # VIO
            self.put("R621", 18.5, yb_ - 8.0, 90)        # EN/FLT pull-up
            self.put("C607", 14.92, yb_ + 6.7, 180)      # 10 nF right at VISOOUT / GND2
            self.put("C606", 14.92, yb_ + 8.3, 180)
            self.put("C605", 14.92, yb_ + 10.4, 180)
            self.put("FB601", 19.0, yb_ + 9.5, 0)
            self.put("FB602", 11.0, yb_ + 9.5, 180)
            self.put("C608", 25.7, yb_ + 7.6, -90)       # VISOIN
            self.put("C609", 22.0, yb_ + 11.0, 0)
            self.put("D601", 8.0, yb_ + 5.0, 0)
            self.put("R622", 8.0, yb_ + 7.5, 0)
            n6740 = math.ceil((d.n_tc - 1) / 4)
            for k in range(n6740):
                x = ISO6740_X0 + ISO6740_PITCH * k
                self.put(f"U{602 + k}", x, yb_, -90)
                self.put(f"C{611 + 2 * k}", x + 4.4, yb_ - 7.7, 90)
                self.put(f"C{612 + 2 * k}", x + 4.4, yb_ + 7.6, -90)
            # chip-select pull-ups in a row above their isolator inputs
            for n in range(1, d.n_tc + 1):
                u, pin_in, _ = d.iso_cs[n]
                ux = self.pos[u][0]
                if u == "U601":
                    x = ux + 2.0
                else:
                    j = int(pin_in) - 3          # INA..IND
                    x = ux + 3.0 - 2.0 * j
                self.put(f"R{600 + n}", x, yb_ - 11.0 if u != "U601" else yb_ - 11.0, 90)
            # thermocouple channels
            for i, cx in enumerate(self.tc_x, 1):
                self.put(r("tc", i, "terminal"), cx - 2.54, yb, 0)
                self.put(r("tc", i, "max31856"), cx, self.H - 24.0, 90)
                self.put(r("tc", i, "cn"), cx - 3.2, self.H - 17.0, 90)
                self.put(r("tc", i, "cdiff"), cx, self.H - 17.0, 180)
                self.put(r("tc", i, "cp"), cx + 3.2, self.H - 17.0, 90)
                self.put(r("tc", i, "avdd"), cx + 4.2, self.H - 21.5, 90)
                self.put(r("tc", i, "dvdd"), cx + 4.2, self.H - 26.0, 90)
        missing = [p.ref for p in d.parts if p.ref not in self.pos]
        if missing:
            raise ValueError(f"no position for {missing}")
