"""ADS1115 and MAX31856 drivers (MicroPython; also runs under CPython with the simulator)."""
try:
    from time import sleep_ms, ticks_diff, ticks_ms
except ImportError:                       # CPython (host/sim.py)
    import time as _t

    def ticks_ms():
        return int(_t.monotonic() * 1000)

    def ticks_diff(a, b):
        return a - b

    def sleep_ms(ms):
        _t.sleep(ms / 1000)


# ----------------------------------------------------------------------------- ADS1115
class ADS1115:
    """16-bit I2C ADC, single-ended single-shot reads at +/-4.096 V full scale (125 uV / count).

    If the ALERT/RDY pin is wired (it is on this board), it is set up as a conversion-ready
    signal and the driver waits on it; otherwise it polls the config register's OS bit.
    """
    REG_CONV, REG_CONFIG, REG_LO, REG_HI = 0, 1, 2, 3
    FSR = 4.096
    RATES = {8: 0, 16: 1, 32: 2, 64: 3, 128: 4, 250: 5, 475: 6, 860: 7}

    def __init__(self, i2c, addr, rdy_pin=None, rate=128):
        self.i2c = i2c
        self.addr = addr
        self.rdy = rdy_pin
        self.dr = self.RATES[rate]
        self.min_ms = 900 // rate                  # conversion time minus the 10 % rate tolerance
        self.timeout_ms = 5 + 2000 // rate
        if self.rdy is not None:
            # Hi_thresh MSB = 1, Lo_thresh MSB = 0 turns ALERT/RDY into a conversion-ready pin
            self._write(self.REG_LO, 0x0000)
            self._write(self.REG_HI, 0x8000)
        else:
            self._read(self.REG_CONFIG)

    def _write(self, reg, value):
        self.i2c.writeto_mem(self.addr, reg, bytes([(value >> 8) & 0xFF, value & 0xFF]))

    def _read(self, reg):
        b = self.i2c.readfrom_mem(self.addr, reg, 2)
        return (b[0] << 8) | b[1]

    def read_volts(self, ain):
        """Single-shot conversion of AINx against GND, in volts."""
        cfg = (0x8000 | ((4 + ain) << 12) | (0b001 << 9) | (1 << 8) | (self.dr << 5) | 0b00)
        self._write(self.REG_CONFIG, cfg)
        t0 = ticks_ms()
        sleep_ms(self.min_ms)                      # no point polling before the earliest finish
        while True:
            if self.rdy is not None:
                if self.rdy.value() == 0:          # active low: conversion complete
                    break
            elif self._read(self.REG_CONFIG) & 0x8000:
                break
            if ticks_diff(ticks_ms(), t0) > self.timeout_ms:
                raise OSError("ADS1115 0x%02x: conversion timeout" % self.addr)
            sleep_ms(1)
        raw = self._read(self.REG_CONV)
        if raw & 0x8000:
            raw -= 0x10000
        return raw * self.FSR / 32768


# ----------------------------------------------------------------------------- MAX31856
class MAX31856:
    """Thermocouple-to-digital converter on SPI (mode 1), automatic conversion mode.

    Every converter runs continuously (one conversion per ~100 ms at 60 Hz rejection, about
    185 ms with open-circuit checks), so a read just fetches the latest result.

    The converters run from the isolated supply, which comes from the board's 24 V. If the 24 V
    goes off and on while USB keeps the Pico running, each converter restarts with its power-on
    settings, which stop conversions. Every read checks the settings and restores them.
    """
    TYPES = {"B": 0, "E": 1, "J": 2, "K": 3, "N": 4, "R": 5, "S": 6, "T": 7}
    FAULTS = ((0x80, "CJ_RANGE"), (0x40, "TC_RANGE"), (0x20, "CJ_HIGH"), (0x10, "CJ_LOW"),
              (0x08, "TC_HIGH"), (0x04, "TC_LOW"), (0x02, "OVER_UNDER_VOLTAGE"), (0x01, "OPEN"))
    CR0, CR1, MASK, CJTH, LTCBH, SR = 0x00, 0x01, 0x02, 0x0A, 0x0C, 0x0F
    # First result after a (re)start: conversion 155 ms (60 Hz) or 185 ms (50 Hz) at most, plus
    # up to 15 ms for the open-circuit check. Until then the result registers hold old data.
    FIRST_MS = 250

    def __init__(self, spi, cs, tc_type="K", mains_hz=60):
        self.spi = spi
        self.cs = cs
        self.cs.value(1)
        self.tc_type = tc_type
        self.mains_hz = mains_hz
        self.configure()

    def _write(self, reg, data):
        self.cs.value(0)
        try:
            self.spi.write(bytes([0x80 | reg]) + bytes(data))
        finally:
            self.cs.value(1)

    def _read(self, reg, n):
        self.cs.value(0)
        try:
            self.spi.write(bytes([reg & 0x7F]))
            return self.spi.read(n)
        finally:
            self.cs.value(1)

    def configure(self, tc_type=None, mains_hz=None):
        if tc_type is not None:
            if tc_type not in self.TYPES:
                raise ValueError("thermocouple type must be one of " + "".join(sorted(self.TYPES)))
            self.tc_type = tc_type
        if mains_hz is not None:
            if mains_hz not in (50, 60):
                raise ValueError("mains frequency must be 50 or 60")
            self.mains_hz = mains_hz
        notch = 1 if self.mains_hz == 50 else 0
        # The filter must not change while converting: stop, configure, then restart.
        self._write(self.CR0, [notch])
        self._write(self.CR1, [0x00 | self.TYPES[self.tc_type]])    # 1 sample, TC type
        self._write(self.MASK, [0x00])                               # FAULT pin unused; keep all bits
        # CMODE = 1 (auto), OCFAULT = 01 (open-circuit check, source < 5 kOhm), FAULTCLR
        self._write(self.CR0, [0x80 | 0x10 | 0x02 | notch])
        self.started = ticks_ms()
        self.starting = True

    def present(self):
        """True if the chip answers (CR1 reads back what was written)."""
        return self._read(self.CR1, 1)[0] & 0x0F == self.TYPES[self.tc_type]

    def read(self):
        """(thermocouple degC, cold-junction degC, list of fault names). With no result it gives
        (None, None, [reason]): NO_RESPONSE if the chip doesn't answer, STARTING for FIRST_MS
        after a (re)start."""
        b = self._read(self.CR0, 16)            # every register, CR0 .. SR, in one transfer
        if b in (b"\xff" * 16, b"\x00" * 16):
            # MISO stuck high or low: the chip isn't answering. On this board that usually means
            # the isolated side is unpowered (no 24 V supply), since the isolator runs from it.
            return None, None, ["NO_RESPONSE"]
        if not b[self.CR0] & 0x80 or b[self.CR1] & 0x0F != self.TYPES[self.tc_type]:
            self.configure()                    # restarted with its power-on settings: set it up again
        if self.starting:
            # ticks_diff is only valid within about 6 days (the tick counter wraps), so the flag,
            # not the clock, remembers that the start is over; a negative difference is long ago.
            if 0 <= ticks_diff(ticks_ms(), self.started) < self.FIRST_MS:
                return None, None, ["STARTING"]
            self.starting = False
        cj = ((b[self.CJTH] << 8) | b[self.CJTH + 1]) >> 2
        if cj & 0x2000:
            cj -= 0x4000
        tc = ((b[self.LTCBH] << 16) | (b[self.LTCBH + 1] << 8) | b[self.LTCBH + 2]) >> 5
        if tc & 0x40000:
            tc -= 0x80000
        sr = b[self.SR]
        faults = [name for bit, name in self.FAULTS if sr & bit]
        return tc * 0.0078125, cj * 0.015625, faults
