"""The io-board: inputs in engineering units, outputs, thermocouple settings.

Wiring comes from pinmap.py, which tools/design.py generates from board.toml, so this file
does not change when the channel counts do.
"""
import json

from machine import I2C, SPI, Pin

import pinmap as PM
from drivers import ADS1115, MAX31856

CAL_FILE = "cal.json"


class Board:
    def __init__(self):
        # Outputs first: every drive line low (off), then enable the gate buffer.
        self.drv = [Pin(g, Pin.OUT, value=0) for g in PM.OUT_DRV]
        self.oe = Pin(PM.OUT_OE_N, Pin.OUT, value=1) if PM.OUT_OE_N is not None else None
        self.i2c = I2C(PM.I2C_ID, sda=Pin(PM.I2C_SDA), scl=Pin(PM.I2C_SCL), freq=400000)
        self.adc = {}
        self.adc_errors = []
        for addr, rdy in PM.ADCS:
            try:
                self.adc[addr] = ADS1115(self.i2c, addr, Pin(rdy, Pin.IN) if rdy is not None else None)
            except OSError as e:
                self.adc_errors.append("ADS1115 0x%02x: %s" % (addr, e))
        self.tc = []
        if PM.TC_CS:
            self.spi = SPI(PM.SPI_ID, baudrate=1000000, polarity=0, phase=1, sck=Pin(PM.SPI_SCK),
                           mosi=Pin(PM.SPI_MOSI), miso=Pin(PM.SPI_MISO))
            cs = [Pin(g, Pin.OUT, value=1) for g in PM.TC_CS]
            self.tc = [MAX31856(self.spi, c) for c in cs]
        self.cal = self._load_cal()
        if self.oe is not None:
            self.oe.value(0)

    # ------------------------------------------------------------------ calibration
    def _load_cal(self):
        try:
            with open(CAL_FILE) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def set_cal(self, kind, ch, gain, offset):
        """Per-channel correction: value = gain * reading + offset (kind 'I' or 'V')."""
        self._check(kind, ch)
        self.cal["%s%d" % (kind, ch)] = [gain, offset]
        with open(CAL_FILE, "w") as f:
            json.dump(self.cal, f)

    def _apply_cal(self, kind, ch, value):
        g, o = self.cal.get("%s%d" % (kind, ch), (1.0, 0.0))
        return g * value + o

    def _check(self, kind, ch):
        n = {"I": len(PM.CURRENT), "V": len(PM.VOLTAGE), "TC": len(self.tc), "OUT": len(self.drv)}[kind]
        if not 1 <= ch <= n:
            raise ValueError("%s channel must be 1..%d" % (kind, n))

    # ------------------------------------------------------------------ inputs
    def current_ma(self, ch):
        """4-20 mA input ch (1-based), in mA: shunt voltage / 120 ohm."""
        self._check("I", ch)
        addr, ain = PM.CURRENT[ch - 1]
        v = self.adc[addr].read_volts(ain)
        return self._apply_cal("I", ch, v / PM.SHUNT_OHMS * 1000.0)

    def voltage_v(self, ch):
        """0-10 V input ch (1-based), in volts at the terminal (divider 15k / 4.99k)."""
        self._check("V", ch)
        addr, ain = PM.VOLTAGE[ch - 1]
        v = self.adc[addr].read_volts(ain)
        return self._apply_cal("V", ch, v * (PM.DIV_TOP_OHMS + PM.DIV_BOT_OHMS) / PM.DIV_BOT_OHMS)

    def thermocouple(self, ch):
        """(degC, cold-junction degC, faults) for thermocouple ch (1-based); see MAX31856.read."""
        self._check("TC", ch)
        return self.tc[ch - 1].read()

    def read_all(self):
        out = {"I": [], "V": [], "TC": [], "CJ": [], "TCF": []}
        for ch in range(1, len(PM.CURRENT) + 1):
            out["I"].append(_num(self.current_ma, ch, 4))
        for ch in range(1, len(PM.VOLTAGE) + 1):
            out["V"].append(_num(self.voltage_v, ch, 4))
        for ch in range(1, len(self.tc) + 1):
            try:
                t, cj, faults = self.thermocouple(ch)
                out["TC"].append(None if faults else round(t, 3))
                out["CJ"].append(None if cj is None else round(cj, 3))
                out["TCF"].append(faults)
            except OSError as e:
                out["TC"].append(None)
                out["CJ"].append(None)
                out["TCF"].append([str(e)])
        out["OUT"] = self.outputs()
        out["EN"] = self.enabled()
        return out

    # ------------------------------------------------------------------ outputs
    def set_output(self, ch, on):
        self._check("OUT", ch)
        self.drv[ch - 1].value(1 if on else 0)

    def set_all(self, on):
        for p in self.drv:
            p.value(1 if on else 0)

    def outputs(self):
        return [p.value() for p in self.drv]

    def enable(self, on):
        """Output enable (74AHCT541 OE): off releases every gate to its pull-down."""
        if self.oe is not None:
            self.oe.value(0 if on else 1)

    def enabled(self):
        return 0 if self.oe is None else (1 - self.oe.value())

    # ------------------------------------------------------------------ thermocouple setup
    def tc_config(self, tc_type=None, mains_hz=None, ch=None):
        chans = range(1, len(self.tc) + 1) if ch is None else [ch]
        for c in chans:
            self._check("TC", c)
            self.tc[c - 1].configure(tc_type, mains_hz)

    def info(self):
        return {"rev": PM.REV, "current": len(PM.CURRENT), "voltage": len(PM.VOLTAGE),
                "thermocouple": len(self.tc), "outputs": len(self.drv),
                "tc_types": [t.tc_type for t in self.tc],
                "mains_hz": self.tc[0].mains_hz if self.tc else None,
                "adcs_found": sorted(self.adc), "i2c_scan": self.i2c.scan(),
                "errors": self.adc_errors}


def _num(fn, ch, digits):
    try:
        return round(fn(ch), digits)
    except (OSError, KeyError):
        return None
