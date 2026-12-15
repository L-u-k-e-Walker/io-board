#!/usr/bin/env python3
"""A simulated io-board: the real firmware, run by CPython, against simulated chips.

    python host/sim.py              prints a serial port name, e.g. /dev/pts/7, and runs until Ctrl-C
    python host/iob.py -p /dev/pts/7 watch      (in another terminal)

What is simulated (register level, from the datasheets):
  * ADS1115 at each address in firmware/pinmap.py: single-shot conversions, +/-4.096 V range,
    ALERT/RDY as conversion-ready; inputs come from the sensor values below through the board's
    own shunts / dividers and the 3.3 V input clamp
  * MAX31856 on each chip select: CR0/CR1/MASK, cold-junction and linearised thermocouple
    registers (updated only in automatic conversion mode), open-circuit fault bit, and a
    power-on reset (the 24 V going off and on while USB keeps the Pico running)
  * the Pico pins the firmware drives: outputs, output enable, chip selects
The firmware files are imported unchanged; only `machine` is replaced. Linux/macOS only (pty).
"""
import atexit
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import tty
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
FW = ROOT / "firmware"
VDD = 3.3
CLAMP_V = VDD + 0.3                   # BAT54S to +3V3


class World:
    """Sensor values and pin levels; the simulated chips read from here."""

    def __init__(self, pm):
        self.pm = pm
        self.current_ma = [4.0 + 2.0 * i for i in range(len(pm.CURRENT))]
        self.voltage_v = [0.5 + 1.25 * i for i in range(len(pm.VOLTAGE))]
        self.tc_c = [20.0 + 50.0 * i for i in range(len(pm.TC_CS))]
        self.cj_c = 24.75
        self.tc_open = set()                      # channel numbers with a broken thermocouple
        self.tc_dead = set()                      # channel numbers whose MAX31856 doesn't answer
        self.missing_adc = set()                  # I2C addresses that don't answer
        self.pins = {}
        self.adcs = {}
        self.tcs = {}
        self.lock = threading.RLock()
        rdy = {addr: g for addr, g in pm.ADCS}
        for addr, _ in pm.ADCS:
            self.adcs[addr] = SimADS1115(self, addr, rdy.get(addr))
        for n, g in enumerate(pm.TC_CS, 1):
            self.tcs[g] = SimMAX31856(self, n)
        self.active_tc = None

    # pins -------------------------------------------------------------------
    def set_pin(self, gp, level):
        with self.lock:
            old = self.pins.get(gp, 1)
            self.pins[gp] = level
            if gp in self.tcs:
                if old == 1 and level == 0:
                    self.active_tc = self.tcs[gp]
                    self.active_tc.begin()
                elif old == 0 and level == 1 and self.active_tc is self.tcs[gp]:
                    self.active_tc = None

    def pin(self, gp):
        with self.lock:
            return self.pins.get(gp, 0)

    def outputs(self):
        """Effective output states: drive high and buffer enabled (OE_N low)."""
        en = self.pin(self.pm.OUT_OE_N) == 0 if self.pm.OUT_OE_N is not None else True
        return [1 if (en and self.pin(g)) else 0 for g in self.pm.OUT_DRV]

    # analog front ends ---------------------------------------------------------
    def ain_volts(self, addr, ain):
        for ch, (a, i) in enumerate(self.pm.CURRENT, 1):
            if (a, i) == (addr, ain):
                return min(self.current_ma[ch - 1] / 1000.0 * self.pm.SHUNT_OHMS, CLAMP_V)
        for ch, (a, i) in enumerate(self.pm.VOLTAGE, 1):
            if (a, i) == (addr, ain):
                ratio = self.pm.DIV_BOT_OHMS / (self.pm.DIV_TOP_OHMS + self.pm.DIV_BOT_OHMS)
                return min(self.voltage_v[ch - 1] * ratio, CLAMP_V)
        return 0.0                                # unused inputs are tied to GND


class SimADS1115:
    def __init__(self, world, addr, rdy_gpio):
        self.w, self.addr, self.rdy = world, addr, rdy_gpio
        self.regs = {0: 0, 1: 0x8583, 2: 0x8000, 3: 0x7FFF}
        if rdy_gpio is not None:
            world.pins[rdy_gpio] = 1

    def write(self, reg, buf):
        v = (buf[0] << 8) | buf[1]
        self.regs[reg] = v & (0x7FFF if reg == 1 else 0xFFFF)
        if reg == 1 and v & 0x8000:              # OS: start a single conversion (done at once here)
            mux = (v >> 12) & 0x7
            if mux < 4:
                raise OSError("simulator handles single-ended inputs only")
            fsr = {0: 6.144, 1: 4.096, 2: 2.048, 3: 1.024, 4: 0.512, 5: 0.256}[(v >> 9) & 0x7]
            volts = self.w.ain_volts(self.addr, mux - 4)
            code = max(-32768, min(32767, round(volts / fsr * 32768)))
            self.regs[0] = code & 0xFFFF
            self.regs[1] |= 0x8000                   # OS reads 1: idle again
            rdy_mode = (self.regs[3] & 0x8000) and not (self.regs[2] & 0x8000)
            if self.rdy is not None and rdy_mode:
                self.w.pins[self.rdy] = 0            # conversion ready (active low)

    def read(self, reg, n):
        v = self.regs[reg]
        return bytes([(v >> 8) & 0xFF, v & 0xFF])[:n]


class SimMAX31856:
    # Power-on register values (datasheet Table 6): conversions off, type K, every fault masked
    POR = bytes([0x00, 0x03, 0xFF, 0x7F, 0xC0, 0x7F, 0xFF, 0x80, 0x00, 0x00, 0, 0, 0, 0, 0, 0])

    def __init__(self, world, ch):
        self.w, self.ch = world, ch
        self.power_on_reset()
        self.addr = None
        self.writing = False

    def power_on_reset(self):
        self.regs = bytearray(self.POR)

    def begin(self):
        self.addr = None

    def _refresh(self):
        if not self.regs[0x00] & 0x80:               # normally-off mode: no conversions
            return
        tc = round(self.w.tc_c[self.ch - 1] / 0.0078125) & 0x7FFFF
        cj = round(self.w.cj_c / 0.015625) & 0x3FFF
        if self.ch in self.w.tc_open:
            self.regs[0x0F] = 0x01
        else:
            self.regs[0x0F] = 0x00
            v = tc << 5
            self.regs[0x0C:0x0F] = bytes([(v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF])
        c = cj << 2
        self.regs[0x0A:0x0C] = bytes([(c >> 8) & 0xFF, c & 0xFF])

    def write(self, data):
        for byte in data:
            if self.addr is None:
                self.addr, self.writing = byte & 0x7F, bool(byte & 0x80)
                continue
            if self.writing and self.addr <= 0x0B:
                self.regs[self.addr] = byte
                if self.addr == 0x00:
                    self.regs[0x00] &= ~0x02 & 0xFF  # FAULTCLR self-clears
            self.addr = (self.addr + 1) & 0x0F

    def read(self, n):
        self._refresh()
        out = bytearray()
        for _ in range(n):
            out.append(self.regs[self.addr])
            self.addr = (self.addr + 1) & 0x0F
        return bytes(out)


def machine_module(world):
    m = types.ModuleType("machine")

    class Pin:
        OUT, IN, PULL_UP, PULL_DOWN = 1, 0, 1, 2

        def __init__(self, gp, mode=-1, pull=None, value=None):
            self.gp = gp
            if value is not None:
                self.value(value)

        def value(self, v=None):
            if v is None:
                return world.pin(self.gp)
            world.set_pin(self.gp, 1 if v else 0)

        def on(self):
            self.value(1)

        def off(self):
            self.value(0)

    class I2C:
        def __init__(self, bus, sda=None, scl=None, freq=400000):
            self.bus = bus

        def scan(self):
            return sorted(a for a in world.adcs if a not in world.missing_adc)

        def _dev(self, addr):
            if addr not in world.adcs or addr in world.missing_adc:
                raise OSError(19, "ENODEV")
            return world.adcs[addr]

        def writeto_mem(self, addr, reg, buf):
            with world.lock:
                self._dev(addr).write(reg, buf)

        def readfrom_mem(self, addr, reg, n):
            with world.lock:
                return self._dev(addr).read(reg, n)

    class SPI:
        def __init__(self, bus, baudrate=1000000, polarity=0, phase=0, sck=None, mosi=None, miso=None):
            if phase != 1:
                raise ValueError("MAX31856 needs SPI phase 1 (CPHA = 1)")

        def write(self, buf):
            with world.lock:
                if world.active_tc is not None:
                    world.active_tc.write(buf)

        def read(self, n, write=0):
            with world.lock:
                if world.active_tc is None or world.active_tc.ch in world.tc_dead:
                    return bytes([0xFF] * n)         # nobody answering: MISO idles high
                return world.active_tc.read(n)

    m.Pin, m.I2C, m.SPI = Pin, I2C, SPI
    return m


class FdReader:
    """readline() one byte at a time, so select/poll never misses a buffered line."""

    def __init__(self, fd):
        self.fd = fd

    def fileno(self):
        return self.fd

    def readline(self):
        buf = bytearray()
        while True:
            try:
                c = os.read(self.fd, 1)
            except OSError:
                c = b""
            if not c:
                return buf.decode()
            buf += c
            if c == b"\n":
                return buf.decode()


class FdWriter:
    def __init__(self, fd):
        self.fd = fd

    def write(self, s):
        os.write(self.fd, s.encode())

    def flush(self):
        pass


class SimBoard:
    """Start the firmware on a pseudo-terminal. `port` is the device a client opens."""

    def __init__(self, pinmap=None, missing_adc=()):
        if pinmap is None:
            sys.path.insert(0, str(FW))
            import pinmap as pm                      # noqa: E402
        else:
            pm = pinmap
        sys.modules["pinmap"] = pm
        self.world = World(pm)
        self.world.missing_adc.update(missing_adc)
        sys.modules["machine"] = machine_module(self.world)
        sys.path.insert(0, str(FW))
        for name in ("drivers", "ioboard", "main"):
            sys.modules.pop(name, None)              # fresh firmware for each simulated board
        import main as fw                            # noqa: E402  (the firmware's main.py)
        self.fw = fw
        # The Pico's flash: CAL stores cal.json here instead of in the current directory.
        self.flash = tempfile.mkdtemp(prefix="iob-sim-")
        atexit.register(shutil.rmtree, self.flash, True)
        sys.modules["ioboard"].CAL_FILE = os.path.join(self.flash, "cal.json")
        self.master, slave = os.openpty()
        tty.setraw(slave)
        self.slave = slave
        self.port = os.ttyname(slave)
        fw.stdout = FdWriter(self.master)
        self.board = fw.Board()
        self.loop = fw.Loop(self.board)
        self.thread = threading.Thread(target=self.loop.run, args=(FdReader(self.master),), daemon=True)
        self.thread.start()


def main():
    sim = SimBoard()
    w = sim.world
    print(f"Simulated io-board rev {w.pm.REV} on {sim.port}")
    print(f"  {len(w.pm.CURRENT)} x 4-20 mA, {len(w.pm.VOLTAGE)} x 0-10 V, {len(w.pm.TC_CS)} x thermocouple, "
          f"{len(w.pm.OUT_DRV)} x output")
    print(f"Try:  python host/iob.py -p {sim.port} watch      (Ctrl-C here stops the simulator)")
    try:
        sim.thread.join()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
