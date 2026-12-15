"""io-board design model, built from board.toml.

Every part on the board, the net on each of its pins, and the Pico GPIO map come from here.
The schematic (gen_schematic.py), the board (gen_board.py), the BOM, the readable schematic
sheets and the firmware pin map (firmware/pinmap.py) are all generated from this one model,
so changing a channel count in board.toml changes all of them together.

Run with any Python 3.11+:
    python3 tools/design.py            # check board.toml, print the GPIO map and part counts
    python3 tools/design.py --pinmap   # also write firmware/pinmap.py

Reference designators tell you the channel: channel n of each kind uses
    current inputs   J10n  D10n (CCR, loop side)  D12n (CCR, shunt side)  R10n (shunt)  R12n  C10n  D14n
    voltage inputs   J20n  F20n (polyfuse)  R20n / R22n (divider)  R24n  C20n  D20n
    thermocouples    J30n  U30n (MAX31856)  C30n C32n C34n C36n C38n
    outputs          J40n  Q40n  R40n (gate)  R42n (pull-down)  D40n (flyback)  D42n (LED)  R44n
(n runs 1..16; the second digit steps by 2 so channels 10-16 still fit, e.g. D110 / D130.)
"""
import math
import pathlib
import sys
import tomllib
from dataclasses import dataclass, field

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = ROOT / "board.toml"
MAX_PER_KIND = 16

# ----------------------------------------------------------------------------- part catalog
# key: (symbol lib_id, value, footprint, manufacturer, MPN, description)
CAT = {
    # resistors
    "R_100R": ("Device:R", "100R", "Resistor_SMD:R_0603_1608Metric", "Yageo", "RC0603FR-07100RL", "Res 100R 1% 0603"),
    "R_220R": ("Device:R", "220R", "Resistor_SMD:R_0603_1608Metric", "Yageo", "RC0603FR-07220RL", "Res 220R 1% 0603"),
    "R_1k": ("Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "RC0603FR-071KL", "Res 1k 1% 0603"),
    "R_4k7": ("Device:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "RC0603FR-074K7L", "Res 4.7k 1% 0603"),
    "R_10k": ("Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "RC0603FR-0710KL", "Res 10k 1% 0603"),
    "R_100k": ("Device:R", "100k", "Resistor_SMD:R_0603_1608Metric", "Yageo", "RC0603FR-07100KL", "Res 100k 1% 0603"),
    "R_10k_0805": ("Device:R", "10k", "Resistor_SMD:R_0805_2012Metric", "Yageo", "RC0805FR-0710KL", "Res 10k 1% 0805 (LED on 24 V)"),
    "R_shunt": ("Device:R", "120R 0.1%", "Resistor_SMD:R_1206_3216Metric", "Yageo", "RT1206BRD07120RL",
                "Shunt 120R 0.1% 25ppm 1/4W 1206 thin film"),
    "R_div_top": ("Device:R", "15k 0.1%", "Resistor_SMD:R_0603_1608Metric", "Yageo", "RT0603BRD0715KL",
                  "Divider 15k 0.1% 25ppm 0603 thin film"),
    "R_div_bot": ("Device:R", "4.99k 0.1%", "Resistor_SMD:R_0603_1608Metric", "Yageo", "RT0603BRD074K99L",
                  "Divider 4.99k 0.1% 25ppm 0603 thin film"),
    # capacitors
    "C_10n": ("Device:C", "10nF", "Capacitor_SMD:C_0603_1608Metric", "Samsung", "CL10B103KB8NNNC", "Cap 10nF 50V X7R 0603"),
    "C_100n": ("Device:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", "Samsung", "CL10B104KB8NNNC", "Cap 100nF 50V X7R 0603"),
    "C_1u": ("Device:C", "1uF", "Capacitor_SMD:C_0603_1608Metric", "Murata", "GRM188R71E105KA12D", "Cap 1uF 25V X7R 0603"),
    "C_10n_0402": ("Device:C", "10nF", "Capacitor_SMD:C_0402_1005Metric", "Murata", "GRM155R71H103KA88D",
                   "Cap 10nF 50V X7R 0402 (isolated DC-DC HF bypass, <1 mm from pin)"),
    "C_10u_25V": ("Device:C", "10uF 25V", "Capacitor_SMD:C_0805_2012Metric", "Murata", "GRM21BR61E106KA73L", "Cap 10uF 25V X5R 0805"),
    "C_47u": ("Device:C", "47uF 10V", "Capacitor_SMD:C_1206_3216Metric", "Murata", "GRM31CR61A476ME15L",
              "Cap 47uF 10V X5R 1206 (isolated DC-DC bulk)"),
    "C_10u_50V": ("Device:C", "10uF 50V", "Capacitor_SMD:C_1206_3216Metric", "Murata", "GRM31CR61H106KA12L", "Cap 10uF 50V X5R 1206"),
    "C_bulk": ("Device:C_Polarized", "100uF 50V", "Capacitor_SMD:CP_Elec_8x10", "Panasonic", "EEE-FK1H101P",
               "Alu elec 100uF 50V 8x10.2 SMD"),
    # diodes, LEDs
    "TVS": ("Device:D_Zener", "SMCJ28A", "Diode_SMD:D_SMC", "Littelfuse", "SMCJ28A", "TVS 28V standoff unidirectional SMC"),
    "B340A": ("Device:D_Schottky", "B340A", "Diode_SMD:D_SMA", "Diodes Inc", "B340A-13-F", "Schottky 40V 3A SMA"),
    "BAT54S": ("Diode:BAT54S", "BAT54S", "Package_TO_SOT_SMD:SOT-23", "Nexperia", "BAT54S,215", "Dual Schottky series, ADC input clamp"),
    "CCR": ("IOB:CCR", "NSI45030AZ", "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "onsemi", "NSI45030AZT1G",
            "Constant current regulator 30mA 45V SOT-223 (loop current limit)"),
    "LED": ("Device:LED", "Green", "LED_SMD:LED_0603_1608Metric", "Wurth Elektronik", "150060GS75000", "LED green 0603"),
    # protection, magnetics
    "FUSE": ("Device:Fuse", "10A", "Fuse:Fuseholder_Littelfuse_Nano2_154x", "Littelfuse", "0154010.DR",
             "Fuse 10A fast + holder, OMNI-BLOK"),
    "PTC": ("Device:Polyfuse", "100mA PTC", "Fuse:Fuse_1812_4532Metric", "Bourns", "MF-MSMF010-2",
            "PTC resettable fuse 0.1A hold 0.3A trip 60V 1812 (sensor supply)"),
    "FB": ("Device:FerriteBead_Small", "330R@100MHz", "Inductor_SMD:L_0402_1005Metric", "Murata", "BLM15EX331SN1D",
           "Ferrite bead 330R@100MHz 0402 (isolated DC-DC output filter)"),
    # semiconductors, modules
    "PICO": ("IOB:Pico", "Raspberry Pi Pico", "IOB:RPi_Pico_THT", "Raspberry Pi", "SC0915",
             "RP2040 module; solder castellations to pads (or use 2x 1x20 sockets)"),
    "REG": ("Converter_DCDC:R-78C5.0-1.0", "R-78C5.0-1.0", "Converter_DCDC:Converter_DCDC_RECOM_R-78E-0.5_THT", "RECOM",
            "R-78C5.0-1.0", "5V 1A switching regulator SIP3, 8-42V in"),
    "ADS1115": ("Analog_ADC:ADS1115IDGS", "ADS1115IDGS", "Package_SO:MSOP-10_3x3mm_P0.5mm", "Texas Instruments",
                "ADS1115IDGSR", "16-bit 4-ch I2C ADC"),
    "AHCT541": ("74xx:74AHCT541", "74AHCT541", "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm", "Texas Instruments",
                "SN74AHCT541DWR", "Octal buffer, 3.3V->5V gate drive, Ioff"),
    "MOSFET": ("IOB:Q_NMOS_GDS", "AOD4184A", "Package_TO_SOT_SMD:TO-252-2", "Alpha & Omega", "AOD4184A",
               "N-MOSFET 40V 50A logic level DPAK"),
    "MAX31856": ("IOB:MAX31856", "MAX31856", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm", "Analog Devices",
                 "MAX31856MUD+T", "Thermocouple-to-digital converter, all types, cold-junction comp., SPI"),
    "ISOW7741": ("Isolator:ISOW7741", "ISOW7741", "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm", "Texas Instruments",
                 "ISOW7741DFMR", "Quad isolator 3/1 with integrated 0.55 W DC-DC, 5 kVrms"),
    "ISO6740": ("Isolator:ISO6740", "ISO6740", "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm", "Texas Instruments",
                "ISO6740DWR", "Quad digital isolator 4/0, 5 kVrms"),
    # connectors
    "TB2": ("Connector:Screw_Terminal_01x02", "TB 2P", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
            "Phoenix Contact", "1729128", "Terminal block 2-pos 5.08mm (MKDSN 1,5/2-5,08)"),
    "TB3": ("Connector:Screw_Terminal_01x03", "TB 3P", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal",
            "Phoenix Contact", "1729131", "Terminal block 3-pos 5.08mm (MKDSN 1,5/3-5,08)"),
    "TB_PWR": ("Connector:Screw_Terminal_01x02", "24V IN", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
               "Phoenix Contact", "1715721", "Terminal block 2-pos 5.08mm 17.5A (MKDS 1,5/2-5,08)"),
    "QWIIC": ("Connector_Generic:Conn_01x04", "Qwiic", "Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal", "JST",
              "SM04B-SRSS-TB(LF)(SN)", "JST-SH 4-pin right angle (Qwiic / STEMMA QT I2C)"),
}

# Pico pad number of each GPIO (RP2040 GPn on the 40-pin module)
PICO_GP_PIN = {0: 1, 1: 2, 2: 4, 3: 5, 4: 6, 5: 7, 6: 9, 7: 10, 8: 11, 9: 12, 10: 14, 11: 15, 12: 16, 13: 17,
               14: 19, 15: 20, 16: 21, 17: 22, 18: 24, 19: 25, 20: 26, 21: 27, 22: 29, 26: 31, 27: 32, 28: 34}
PICO_GND_PINS = (3, 8, 13, 18, 23, 28, 33, 38)   # 33 is AGND

# Fixed peripheral pins, chosen for the layout: the Pico lies with USB at the left board edge, so
# GP16-GP28 face the ADCs above it and GP0-GP15 face the isolators and outputs below it.
#   I2C0 on GP20 (SDA) / GP21 (SCL); SPI0 on GP2 (SCK) / GP3 (TX = MOSI) / GP4 (RX = MISO).
I2C_ID, I2C_PINS = 0, {20: "SDA", 21: "SCL"}
SPI_ID, SPI_PINS = 0, {2: "SCK", 3: "MOSI", 4: "MISO"}
# Preferred pins for the rest, in order of use; overflow takes any free pin.
PREFER = {
    "DRV": [6, 7, 8, 9, 10, 11, 12, 13],
    "OE_N": [14],
    "ALERT": [22, 26, 27, 28],
    "CS": [5, 0, 1, 15, 16, 17, 18, 19],
}

# ADS1115 ADDR pin -> address
ADC_ADDR = [("GND", 0x48), ("+3V3", 0x49), ("SDA", 0x4A), ("SCL", 0x4B)]

# Shunt and divider values the firmware needs (must match the catalog above)
SHUNT_OHMS = 120.0
DIV_TOP_OHMS = 15000.0
DIV_BOT_OHMS = 4990.0

# Nets on the isolated (thermocouple) side of the barrier, besides the per-channel ones
ISO_NETS = {"+3V3_ISO", "GND_ISO", "VISO_RAW", "GND_ISO_RAW", "SCK_ISO", "MOSI_ISO", "MISO_ISO", "LED_ISO"}


@dataclass
class Part:
    ref: str
    kind: str                       # key into CAT
    pins: dict                      # pin number (str) -> net name, or None for a no-connect pin
    block: str                      # power, mcu, cur, volt, tc, out, adc, iso, buf
    ch: int = 0                     # channel number within its block (1-based), 0 = shared
    role: str = ""                  # what the part does within its block (placement, docs)

    @property
    def lib(self):
        return CAT[self.kind][0]

    @property
    def value(self):
        return CAT[self.kind][1]

    @property
    def footprint(self):
        return CAT[self.kind][2]

    @property
    def mfr(self):
        return CAT[self.kind][3]

    @property
    def mpn(self):
        return CAT[self.kind][4]

    @property
    def desc(self):
        return CAT[self.kind][5]


class DesignError(Exception):
    pass


@dataclass
class Design:
    n_cur: int
    n_volt: int
    n_tc: int
    n_out: int
    alerts: bool = True
    qwiic: bool = True
    rev: str = "B"
    parts: list = field(default_factory=list)
    gpio: dict = field(default_factory=dict)        # GP number -> net name
    adcs: list = field(default_factory=list)        # dicts: ref, addr, kind, inputs [(kind, ch)]
    iso_cs: dict = field(default_factory=dict)      # TC channel -> (isolator ref, side-1 pin, side-2 pin)

    # ------------------------------------------------------------------ helpers
    def add(self, ref, kind, pins, block, ch=0, role=""):
        if any(p.ref == ref for p in self.parts):
            raise DesignError(f"duplicate reference {ref}")
        self.parts.append(Part(ref, kind, {str(k): v for k, v in pins.items()}, block, ch, role))

    def part(self, ref):
        for p in self.parts:
            if p.ref == ref:
                return p
        raise KeyError(ref)

    def nets(self):
        out = {}
        for p in self.parts:
            for pin, n in p.pins.items():
                if n is not None:
                    out.setdefault(n, []).append((p.ref, pin))
        return out

    def is_iso_net(self, net):
        return net in ISO_NETS or net.startswith("TC") or (net.startswith("CS") and net.endswith("_ISO"))

    @property
    def title(self):
        bits = []
        if self.n_cur:
            bits.append(f"{self.n_cur}x 4-20 mA")
        if self.n_volt:
            bits.append(f"{self.n_volt}x 0-10 V")
        if self.n_tc:
            bits.append(f"{self.n_tc}x isolated TC")
        s = " / ".join(bits) + " In" if bits else ""
        if self.n_out:
            s += f", {self.n_out}x 24 V Out"
        return f"{s} I/O Board (Pico USB)".strip(", ")

    @property
    def n_adc(self):
        return math.ceil(self.n_cur / 4) + math.ceil(self.n_volt / 4)


def ref(prefix, block_base, role_index, ch):
    """Channel reference: e.g. ref('D', 100, 1, 3) -> 'D123' (role 1 of the current block, ch 3)."""
    return f"{prefix}{block_base + 20 * role_index + ch}"


# ----------------------------------------------------------------------------- build
def load_config(path=CONFIG):
    cfg = tomllib.loads(pathlib.Path(path).read_text())
    ch = cfg.get("channels", {})
    opt = cfg.get("options", {})
    return dict(n_cur=int(ch.get("current", 0)), n_volt=int(ch.get("voltage", 0)),
                n_tc=int(ch.get("thermocouple", 0)), n_out=int(ch.get("outputs", 0)),
                alerts=bool(opt.get("adc_alert_pins", True)), qwiic=bool(opt.get("qwiic", True)),
                rev=str(cfg.get("board", {}).get("rev", "B")))


def check_counts(d):
    problems = []
    for name, n in (("current", d.n_cur), ("voltage", d.n_volt), ("thermocouple", d.n_tc), ("outputs", d.n_out)):
        if not 0 <= n <= MAX_PER_KIND:
            problems.append(f"{name} = {n}: each count must be 0..{MAX_PER_KIND}")
    if d.n_adc > 4:
        problems.append(f"current {d.n_cur} + voltage {d.n_volt} need {d.n_adc} ADS1115 (ceil(n/4) each), "
                        f"but only 4 I2C addresses exist (0x48-0x4B)")
    need = {"I2C": 2, "SPI": 3 if d.n_tc else 0, "thermocouple chip selects": d.n_tc,
            "output drives": d.n_out, "output enable": 1 if d.n_out else 0,
            "ADC ALERT/RDY": d.n_adc if d.alerts else 0}
    total = sum(need.values())
    if total > len(PICO_GP_PIN):
        detail = ", ".join(f"{k} {v}" for k, v in need.items() if v)
        hint = " (set adc_alert_pins = false to free one GPIO per ADC)" if d.alerts and d.n_adc else ""
        problems.append(f"needs {total} GPIO ({detail}) but the Pico has {len(PICO_GP_PIN)}{hint}")
    if problems:
        raise DesignError("board.toml does not fit:\n  - " + "\n  - ".join(problems))


def allocate_gpio(d):
    gp = {}
    gp.update(I2C_PINS)
    if d.n_tc:
        gp.update(SPI_PINS)
    free = [g for g in PICO_GP_PIN if g not in gp]

    def take(func, names):
        for name in names:
            pick = next((g for g in PREFER[func] if g in free), None)
            if pick is None:
                pick = free[0]
            free.remove(pick)
            gp[pick] = name

    take("DRV", [f"DRV{i}" for i in range(1, d.n_out + 1)])
    if d.n_out:
        take("OE_N", ["OE_N"])
    if d.alerts:
        take("ALERT", [f"ALERT{k}" for k in range(1, d.n_adc + 1)])
    take("CS", [f"CS{i}" for i in range(1, d.n_tc + 1)])
    d.gpio = dict(sorted(gp.items()))


def build_power(d):
    d.add("J1", "TB_PWR", {1: "VIN_RAW", 2: "GND"}, "power", role="terminal")
    d.add("F1", "FUSE", {1: "VIN_RAW", 2: "+24V"}, "power", role="fuse")
    d.add("D1", "TVS", {1: "+24V", 2: "GND"}, "power", role="tvs")              # K, A
    d.add("C1", "C_bulk", {1: "+24V", 2: "GND"}, "power", role="bulk")
    d.add("C2", "C_10u_50V", {1: "+24V", 2: "GND"}, "power", role="reg_in")
    d.add("PS1", "REG", {1: "+24V", 2: "GND", 3: "+5V"}, "power", role="reg")
    d.add("C3", "C_10u_25V", {1: "+5V", 2: "GND"}, "power", role="reg_out")
    d.add("D2", "B340A", {1: "VSYS", 2: "+5V"}, "power", role="vsys_diode")    # K, A
    d.add("D3", "LED", {1: "PWR_LED", 2: "+24V"}, "power", role="pwr_led")     # K, A
    d.add("R1", "R_10k_0805", {1: "PWR_LED", 2: "GND"}, "power", role="pwr_led_r")


def build_mcu(d):
    pins = {n: None for n in range(1, 41)}
    for n in PICO_GND_PINS:
        pins[n] = "GND"
    pins[36] = "+3V3"
    pins[39] = "VSYS"
    for g, name in d.gpio.items():
        pins[PICO_GP_PIN[g]] = name
    d.add("U1", "PICO", pins, "mcu", role="pico")


def build_current(d):
    for n in range(1, d.n_cur + 1):
        P, N, SH, A = f"I{n}_P", f"I{n}_N", f"I{n}_SH", f"I{n}_ADC"
        d.add(ref("J", 100, 0, n), "TB2", {1: N, 2: P}, "cur", n, "terminal")
        d.add(ref("D", 100, 0, n), "CCR", {1: "+24V", 2: P, 3: None}, "cur", n, "ccr_hi")
        d.add(ref("D", 100, 1, n), "CCR", {1: N, 2: SH, 3: None}, "cur", n, "ccr_lo")
        d.add(ref("R", 100, 0, n), "R_shunt", {1: SH, 2: "GND"}, "cur", n, "shunt")
        d.add(ref("R", 100, 1, n), "R_1k", {1: A, 2: SH}, "cur", n, "series")
        d.add(ref("C", 100, 0, n), "C_10n", {1: A, 2: "GND"}, "cur", n, "filter")
        d.add(ref("D", 100, 2, n), "BAT54S", {1: "GND", 2: "+3V3", 3: A}, "cur", n, "clamp")


def build_voltage(d):
    for n in range(1, d.n_volt + 1):
        PWR, SIG, DIV, A = f"V{n}_PWR", f"V{n}_SIG", f"V{n}_DIV", f"V{n}_ADC"
        d.add(ref("J", 200, 0, n), "TB3", {1: PWR, 2: SIG, 3: "GND"}, "volt", n, "terminal")
        d.add(ref("F", 200, 0, n), "PTC", {1: "+24V", 2: PWR}, "volt", n, "ptc")
        d.add(ref("R", 200, 0, n), "R_div_top", {1: SIG, 2: DIV}, "volt", n, "div_top")
        d.add(ref("R", 200, 1, n), "R_div_bot", {1: DIV, 2: "GND"}, "volt", n, "div_bot")
        d.add(ref("R", 200, 2, n), "R_1k", {1: A, 2: DIV}, "volt", n, "series")
        d.add(ref("C", 200, 0, n), "C_10n", {1: A, 2: "GND"}, "volt", n, "filter")
        d.add(ref("D", 200, 0, n), "BAT54S", {1: "GND", 2: "+3V3", 3: A}, "volt", n, "clamp")


def build_adc(d):
    groups = [("cur", "I", d.n_cur), ("volt", "V", d.n_volt)]
    k = 0
    for kind, letter, count in groups:
        for first in range(1, count + 1, 4):
            k += 1
            addr_net, addr = ADC_ADDR[k - 1]
            alert = f"ALERT{k}" if d.alerts else None
            inputs = []
            pins = {1: addr_net, 2: alert, 3: "GND", 8: "+3V3", 9: "SDA", 10: "SCL"}
            for j in range(4):
                ch = first + j
                if ch <= count:
                    pins[4 + j] = f"{letter}{ch}_ADC"
                    inputs.append((letter, ch))
                else:
                    pins[4 + j] = "GND"       # unused input tied to ground
                    inputs.append(None)
            u = f"U{500 + k}"
            d.add(u, "ADS1115", pins, "adc", k, kind)
            d.add(f"C{500 + k}", "C_100n", {1: "+3V3", 2: "GND"}, "adc", k, "bypass")
            if alert:
                d.add(f"R{500 + k}", "R_10k", {1: alert, 2: "+3V3"}, "adc", k, "alert_pullup")
            d.adcs.append(dict(ref=u, addr=addr, kind=kind, alert=alert, inputs=inputs))
    d.add("R511", "R_4k7", {1: "SDA", 2: "+3V3"}, "adc", 0, "i2c_pullup")
    d.add("R512", "R_4k7", {1: "SCL", 2: "+3V3"}, "adc", 0, "i2c_pullup")
    if d.qwiic:
        d.add("J501", "QWIIC", {1: "GND", 2: "+3V3", 3: "SDA", 4: "SCL"}, "adc", 0, "qwiic")


def build_tc(d):
    if not d.n_tc:
        return
    # --- isolated supply and SPI: ISOW7741 carries SCK, MOSI, CS1 across and MISO back
    d.add("U601", "ISOW7741", {
        1: "+3V3", 2: "SCK", 3: "MOSI", 4: "CS1", 5: "MISO", 6: "GND", 7: "+3V3", 8: "ISO_EN", 9: "+5V", 10: "GND",
        11: "GND_ISO_RAW", 12: "VISO_RAW", 13: "GND_ISO_RAW", 14: "+3V3_ISO", 15: "GND_ISO", 16: "MISO_ISO",
        17: "CS1_ISO", 18: "MOSI_ISO", 19: "SCK_ISO", 20: "+3V3_ISO"}, "iso", 0, "isow")
    d.iso_cs[1] = ("U601", "4", "17")
    d.add("R621", "R_10k", {1: "ISO_EN", 2: "+3V3"}, "iso", 0, "en_pullup")
    # VDD (+5V): 47u + 1u + 10n; VIO (+3V3): 100n
    d.add("C601", "C_47u", {1: "+5V", 2: "GND"}, "iso", 0, "vdd_bulk")
    d.add("C602", "C_1u", {1: "+5V", 2: "GND"}, "iso", 0, "vdd_1u")
    d.add("C603", "C_10n_0402", {1: "+5V", 2: "GND"}, "iso", 0, "vdd_hf")
    d.add("C604", "C_100n", {1: "+3V3", 2: "GND"}, "iso", 0, "vio")
    # VISOOUT: 47u + 1u + 10n to GND2, then ferrite beads to the logic supply / ground
    d.add("C605", "C_47u", {1: "VISO_RAW", 2: "GND_ISO_RAW"}, "iso", 0, "viso_bulk")
    d.add("C606", "C_1u", {1: "VISO_RAW", 2: "GND_ISO_RAW"}, "iso", 0, "viso_1u")
    d.add("C607", "C_10n_0402", {1: "VISO_RAW", 2: "GND_ISO_RAW"}, "iso", 0, "viso_hf")
    d.add("FB601", "FB", {1: "VISO_RAW", 2: "+3V3_ISO"}, "iso", 0, "fb_v")
    d.add("FB602", "FB", {1: "GND_ISO_RAW", 2: "GND_ISO"}, "iso", 0, "fb_g")
    d.add("C608", "C_100n", {1: "+3V3_ISO", 2: "GND_ISO"}, "iso", 0, "visoin")
    d.add("C609", "C_10u_25V", {1: "+3V3_ISO", 2: "GND_ISO"}, "iso", 0, "iso_bulk")
    d.add("D601", "LED", {1: "LED_ISO", 2: "+3V3_ISO"}, "iso", 0, "iso_led")
    d.add("R622", "R_220R", {1: "LED_ISO", 2: "GND_ISO"}, "iso", 0, "iso_led_r")
    # --- chip selects 2..n through ISO6740s (4 channels each), spare inputs tied low
    rest = list(range(2, d.n_tc + 1))
    for k, first in enumerate(range(0, len(rest), 4)):
        u = f"U{602 + k}"
        pins = {1: "+3V3", 2: "GND", 8: "GND", 7: None, 9: "GND_ISO", 15: "GND_ISO", 10: "+3V3_ISO", 16: "+3V3_ISO"}
        for j in range(4):
            idx = first + j
            pin_in, pin_out = 3 + j, 14 - j       # INA..IND, OUTA..OUTD
            if idx < len(rest):
                c = rest[idx]
                pins[pin_in], pins[pin_out] = f"CS{c}", f"CS{c}_ISO"
                d.iso_cs[c] = (u, str(pin_in), str(pin_out))
            else:
                pins[pin_in], pins[pin_out] = "GND", None
        d.add(u, "ISO6740", pins, "iso", k + 1, "iso6740")
        d.add(f"C{611 + 2 * k}", "C_100n", {1: "+3V3", 2: "GND"}, "iso", k + 1, "vcc1")
        d.add(f"C{612 + 2 * k}", "C_100n", {1: "+3V3_ISO", 2: "GND_ISO"}, "iso", k + 1, "vcc2")
    # chip-select pull-ups (Pico side): CS stays high while the RP2040 is in reset
    for n in range(1, d.n_tc + 1):
        d.add(f"R{600 + n}", "R_10k", {1: f"CS{n}", 2: "+3V3"}, "iso", n, "cs_pullup")
    # --- converters
    for n in range(1, d.n_tc + 1):
        P, N = f"TC{n}_P", f"TC{n}_N"
        d.add(ref("J", 300, 0, n), "TB2", {1: N, 2: P}, "tc", n, "terminal")   # pin 1 = TC-
        d.add(ref("U", 300, 0, n), "MAX31856", {
            1: "GND_ISO", 2: N, 3: N, 4: P, 5: "+3V3_ISO", 7: None, 8: "+3V3_ISO", 9: f"CS{n}_ISO",
            10: "SCK_ISO", 11: "MISO_ISO", 12: "MOSI_ISO", 13: None, 14: "GND_ISO"}, "tc", n, "max31856")
        d.add(ref("C", 300, 0, n), "C_10n", {1: P, 2: "GND_ISO"}, "tc", n, "cp")
        d.add(ref("C", 300, 1, n), "C_10n", {1: N, 2: "GND_ISO"}, "tc", n, "cn")
        d.add(ref("C", 300, 2, n), "C_100n", {1: P, 2: N}, "tc", n, "cdiff")
        d.add(ref("C", 300, 3, n), "C_100n", {1: "+3V3_ISO", 2: "GND_ISO"}, "tc", n, "avdd")
        d.add(ref("C", 300, 4, n), "C_100n", {1: "+3V3_ISO", 2: "GND_ISO"}, "tc", n, "dvdd")


def build_outputs(d):
    if not d.n_out:
        return
    nbuf = math.ceil(d.n_out / 8)
    for k in range(nbuf):
        u = f"U{701 + k}"
        pins = {1: "OE_N", 19: "OE_N", 10: "GND", 20: "+5V"}
        # The buffer sits rotated above the outputs; channel j uses A(7-j) / Y(7-j) so that OUT1
        # is driven from the pin nearest to it and the eight gate traces fan out without crossing.
        for j in range(8):
            ch = 8 * k + j + 1
            a_pin, y_pin = 9 - j, 11 + j          # A7..A0 = pins 9..2, Y7..Y0 = pins 11..18
            if ch <= d.n_out:
                pins[a_pin], pins[y_pin] = f"DRV{ch}", f"GDRV{ch}"
            else:
                pins[a_pin], pins[y_pin] = "GND", None
        d.add(u, "AHCT541", pins, "buf", k + 1, "ahct541")
        d.add(f"C{701 + k}", "C_100n", {1: "+5V", 2: "GND"}, "buf", k + 1, "bypass")
    d.add("R701", "R_10k", {1: "OE_N", 2: "+3V3"}, "buf", 0, "oe_pullup")
    for n in range(1, d.n_out + 1):
        OUT, G, GD, L = f"OUT{n}", f"GATE{n}", f"GDRV{n}", f"LED{n}"
        d.add(ref("J", 400, 0, n), "TB2", {1: "+24V", 2: OUT}, "out", n, "terminal")
        d.add(ref("Q", 400, 0, n), "MOSFET", {1: G, 2: OUT, 3: "GND"}, "out", n, "fet")
        d.add(ref("R", 400, 0, n), "R_100R", {1: GD, 2: G}, "out", n, "gate")
        d.add(ref("R", 400, 1, n), "R_100k", {1: G, 2: "GND"}, "out", n, "pulldown")
        d.add(ref("D", 400, 0, n), "B340A", {1: "+24V", 2: OUT}, "out", n, "flyback")   # K, A
        d.add(ref("D", 400, 1, n), "LED", {1: OUT, 2: L}, "out", n, "led")              # K, A
        d.add(ref("R", 400, 2, n), "R_10k_0805", {1: "+24V", 2: L}, "out", n, "led_r")


def build(path=CONFIG, **override):
    cfg = load_config(path)
    cfg.update(override)
    d = Design(**cfg)
    check_counts(d)
    allocate_gpio(d)
    build_power(d)
    build_mcu(d)
    build_current(d)
    build_voltage(d)
    build_adc(d)
    build_tc(d)
    build_outputs(d)
    verify(d)
    return d


def verify(d):
    """Every net must join at least two pins, and every GPIO net must reach the Pico."""
    nets = d.nets()
    lonely = {n: v for n, v in nets.items() if len(v) < 2}
    if lonely:
        raise DesignError(f"nets with a single pin: {lonely}")
    pico = set(d.part("U1").pins.values())
    for name in d.gpio.values():
        if name not in pico:
            raise DesignError(f"{name} not on the Pico")


# ----------------------------------------------------------------------------- outputs
def gp_of(pins, name):
    return next(g for g, n in pins.items() if n == name)


def pinmap_source(d):
    """firmware/pinmap.py: the board's wiring as the firmware needs it."""
    cs = [g for n in range(1, d.n_tc + 1) for g, name in d.gpio.items() if name == f"CS{n}"]
    drv = [g for n in range(1, d.n_out + 1) for g, name in d.gpio.items() if name == f"DRV{n}"]
    oe = next((g for g, name in d.gpio.items() if name == "OE_N"), None)
    adcs, cur, volt = [], [], []
    for a in d.adcs:
        alert = next((g for g, name in d.gpio.items() if name == a["alert"]), None) if a["alert"] else None
        adcs.append((a["addr"], alert))
        for ain, inp in enumerate(a["inputs"]):
            if inp is None:
                continue
            (cur if inp[0] == "I" else volt).append((inp[1], a["addr"], ain))
    cur.sort()
    volt.sort()
    lines = [
        '"""Board wiring for the firmware. Generated by tools/design.py from board.toml; do not edit."""',
        f'REV = "{d.rev}"',
        "",
        f"# I2C{I2C_ID}: ADS1115 ADCs (and the Qwiic connector)",
        f"I2C_ID, I2C_SDA, I2C_SCL = {I2C_ID}, {gp_of(I2C_PINS, 'SDA')}, {gp_of(I2C_PINS, 'SCL')}",
        f"# SPI{SPI_ID} to the isolated MAX31856 thermocouple converters (through ISOW7741 / ISO6740)",
        f"SPI_ID, SPI_SCK, SPI_MOSI, SPI_MISO = {SPI_ID}, {gp_of(SPI_PINS, 'SCK')}, "
        f"{gp_of(SPI_PINS, 'MOSI')}, {gp_of(SPI_PINS, 'MISO')}",
        "",
        "# ADS1115s: (I2C address, ALERT/RDY GPIO or None)",
        f"ADCS = {[(hex(a), g) for a, g in adcs]}".replace("'", ""),
        "# 4-20 mA inputs I1..In: (I2C address, ADC input 0-3)",
        f"CURRENT = {[(hex(a), ain) for _, a, ain in cur]}".replace("'", ""),
        "# 0-10 V inputs V1..Vn: (I2C address, ADC input 0-3)",
        f"VOLTAGE = {[(hex(a), ain) for _, a, ain in volt]}".replace("'", ""),
        "# Thermocouples TC1..TCn: chip-select GPIO",
        f"TC_CS = {cs}",
        "# Outputs OUT1..OUTn: drive GPIO (high = on) and the shared active-low output enable",
        f"OUT_DRV = {drv}",
        f"OUT_OE_N = {oe}",
        "",
        f"SHUNT_OHMS = {SHUNT_OHMS}          # 4-20 mA shunt",
        f"DIV_TOP_OHMS = {DIV_TOP_OHMS}     # 0-10 V divider, signal side",
        f"DIV_BOT_OHMS = {DIV_BOT_OHMS}      # 0-10 V divider, ground side",
        "",
    ]
    return "\n".join(lines)


def bom_rows(d):
    """BOM lines grouped by part: (refs, value, manufacturer, MPN, footprint name, description)."""
    groups = {}
    for p in d.parts:
        groups.setdefault(p.kind, []).append(p.ref)

    def refkey(r):
        head = r.rstrip("0123456789")
        return head, int(r[len(head):])
    order = sorted(groups, key=lambda k: min(refkey(r) for r in groups[k]))
    rows = []
    for k in order:
        lib, val, fp, mfr, mpn, desc = CAT[k]
        rows.append((sorted(groups[k], key=refkey), val, mfr, mpn, fp.split(":")[1], desc))
    return rows


def summary(d):
    print(d.title)
    print(f"  parts {len(d.parts)}, nets {len(d.nets())}, ADS1115 {d.n_adc}, GPIO used {len(d.gpio)}/26")
    for g, name in d.gpio.items():
        print(f"    GP{g:<2} (pin {PICO_GP_PIN[g]:2}) {name}")
    free = [g for g in PICO_GP_PIN if g not in d.gpio]
    print(f"  free GPIO: {free or 'none'}")


if __name__ == "__main__":
    try:
        design = build()
    except DesignError as e:
        sys.exit(str(e))
    summary(design)
    if "--pinmap" in sys.argv:
        out = ROOT / "firmware" / "pinmap.py"
        out.parent.mkdir(exist_ok=True)
        out.write_text(pinmap_source(design))
        print("wrote", out)
