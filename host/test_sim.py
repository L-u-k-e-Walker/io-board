"""End-to-end tests: PC client (iob.py) <-> virtual serial port <-> real firmware <-> simulated chips.

    python -m unittest host/test_sim.py -v        (needs pyserial; Linux/macOS)

The second test class builds rev B's board (8 of each, with ALERT lines) from the design model
and runs the same firmware on it, to show the firmware follows board.toml through pinmap.py.
"""
import csv
import json
import os
import pathlib
import sys
import tempfile
import time
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))

import iob  # noqa: E402
import sim  # noqa: E402


class BoardTest(unittest.TestCase):
    pinmap = None                                    # None: firmware/pinmap.py (the real board)

    @classmethod
    def setUpClass(cls):
        cls.sim = sim.SimBoard(cls.pinmap)
        cls.w = cls.sim.world
        cls.b = iob.IOBoard(cls.sim.port, timeout=5)

    @classmethod
    def tearDownClass(cls):
        cls.b.close()

    def setUp(self):
        self.b.command("STREAM 0")
        self.b.command("WATCHDOG 0")
        self.b.out("all", False)
        self.b.enable(True)
        self.w.tc_open.clear()
        self.w.tc_dead.clear()

    def test_info(self):
        r = self.b.info()
        pm = self.w.pm
        self.assertEqual(r["rev"], pm.REV)
        self.assertEqual((r["current"], r["voltage"], r["thermocouple"], r["outputs"]),
                         (len(pm.CURRENT), len(pm.VOLTAGE), len(pm.TC_CS), len(pm.OUT_DRV)))
        self.assertEqual(r["adcs_found"], sorted(a for a, _ in pm.ADCS))
        self.assertEqual(r["errors"], [])

    def test_current_inputs(self):
        self.w.current_ma[:] = [4.0 + 16.0 * i / max(1, len(self.w.current_ma) - 1)
                                for i in range(len(self.w.current_ma))]
        r = self.b.read("I")
        for want, got in zip(self.w.current_ma, r["I"]):
            self.assertAlmostEqual(got, want, delta=0.002)   # 1 count = 125 uV / 120 ohm = 1 uA

    def test_voltage_inputs(self):
        self.w.voltage_v[:] = [10.0 * i / max(1, len(self.w.voltage_v) - 1) for i in range(len(self.w.voltage_v))]
        r = self.b.read("V")
        for want, got in zip(self.w.voltage_v, r["V"]):
            self.assertAlmostEqual(got, want, delta=0.001)   # 1 count = 0.5 mV at the terminal

    def test_overrange_is_clamped(self):
        if not self.w.voltage_v:
            self.skipTest("no voltage inputs")
        self.w.voltage_v[0] = 24.0                           # a 24 V miswire on SIG
        r = self.b.read("V")
        self.assertAlmostEqual(r["V"][0], sim.CLAMP_V * (15000 + 4990) / 4990, delta=0.01)
        self.w.voltage_v[0] = 1.0

    def read_tc(self):
        """READ TC once every converter is past its first conversion after a (re)start."""
        deadline = time.monotonic() + 2
        while True:
            r = self.b.read("TC")
            if not any("STARTING" in f for f in r["TCF"]) or time.monotonic() > deadline:
                return r
            time.sleep(0.05)

    def test_thermocouples(self):
        self.w.tc_c[:] = [-40.0 + 150.0 * i for i in range(len(self.w.tc_c))]
        self.w.cj_c = 23.5
        r = self.read_tc()
        for want, got in zip(self.w.tc_c, r["TC"]):
            self.assertAlmostEqual(got, want, delta=0.01)
        self.assertTrue(all(abs(c - 23.5) < 0.02 for c in r["CJ"]))
        self.assertTrue(all(f == [] for f in r["TCF"]))

    def test_open_thermocouple(self):
        self.w.tc_open.add(2)
        r = self.read_tc()
        self.assertIsNone(r["TC"][1])
        self.assertIn("OPEN", r["TCF"][1])
        self.assertIsNotNone(r["TC"][0])

    def test_unpowered_thermocouple(self):
        if len(self.w.tc_c) < 2:
            self.skipTest("needs two thermocouple inputs")
        self.w.tc_dead.add(2)                                # e.g. no 24 V: isolated side is off
        r = self.read_tc()
        self.assertIsNone(r["TC"][1])
        self.assertEqual(r["TCF"][1], ["NO_RESPONSE"])
        self.assertIsNotNone(r["TC"][0])

    def test_thermocouple_power_cycle(self):
        # The 24 V goes off and on while USB keeps the Pico running: every converter comes back
        # with its power-on settings, which stop conversions. The firmware sets them up again.
        self.b.tc_type("J")
        self.read_tc()
        for chip in self.w.tcs.values():
            chip.power_on_reset()
        r = self.b.read("TC")
        self.assertTrue(all(f == ["STARTING"] for f in r["TCF"]), r["TCF"])
        for chip in self.w.tcs.values():
            self.assertEqual(chip.regs[0] & 0x80, 0x80)       # automatic conversion again
            self.assertEqual(chip.regs[1] & 0x0F, 2)          # and still type J
        r = self.read_tc()
        for want, got in zip(self.w.tc_c, r["TC"]):
            self.assertAlmostEqual(got, want, delta=0.01)
        self.b.tc_type("K")

    def test_thermocouple_after_tick_wrap(self):
        # MicroPython's ms tick counter wraps every 2**30 ms, and ticks_diff is only valid within
        # half that (about 6 days). A converter started that long ago must not read STARTING again.
        tc = self.sim.board.tc[0]
        fw = type(tc).read.__globals__                       # the driver module's namespace
        period, half = 1 << 30, 1 << 29
        now = [0]
        saved = fw["ticks_ms"], fw["ticks_diff"]
        fw["ticks_ms"] = lambda: now[0]
        fw["ticks_diff"] = lambda a, b: ((a - b + half) & (period - 1)) - half   # MicroPython's
        try:
            tc.configure()
            self.assertEqual(tc.read()[2], ["STARTING"])
            now[0] = half + 1000                              # ticks_diff now comes out negative
            self.assertNotIn("STARTING", tc.read()[2])
        finally:
            fw["ticks_ms"], fw["ticks_diff"] = saved

    def test_calibration(self):
        if not self.w.current_ma:
            self.skipTest("no current inputs")
        self.w.current_ma[0] = 10.0
        self.b.calibrate("I", 1, 2.0, 0.5)
        try:
            self.assertAlmostEqual(self.b.read("I")["I"][0], 20.5, delta=0.005)
        finally:
            self.b.calibrate("I", 1, 1, 0)
        self.assertAlmostEqual(self.b.read("I")["I"][0], 10.0, delta=0.002)
        self.assertFalse(pathlib.Path("cal.json").exists())  # stored in the simulated flash

    def test_tc_type_and_mains(self):
        r = self.b.tc_type("J")
        self.assertEqual(set(r["tc_types"]), {"J"})
        chip = next(iter(self.w.tcs.values()))
        self.assertEqual(chip.regs[1] & 0x0F, 2)              # CR1 type J
        self.b.tc_type("T", 1)
        self.assertEqual(self.b.info()["tc_types"][0], "T")
        self.b.mains(50)
        self.assertEqual(chip.regs[0] & 0x01, 1)              # CR0 50 Hz notch
        self.assertEqual(chip.regs[0] & 0x80, 0x80)           # back in automatic conversion
        self.b.mains(60)
        self.b.tc_type("K")

    def test_outputs(self):
        n = len(self.w.pm.OUT_DRV)
        r = self.b.out(1, True)
        self.assertEqual(r["OUT"], [1] + [0] * (n - 1))
        self.assertEqual(self.w.outputs(), [1] + [0] * (n - 1))
        self.b.out(n, True)
        self.assertEqual(self.w.outputs()[-1], 1)
        self.b.enable(False)                                  # OE_N high: every gate released
        self.assertEqual(self.w.outputs(), [0] * n)
        self.b.enable(True)
        self.assertEqual(self.w.outputs()[0], 1)
        self.b.out("all", False)
        self.assertEqual(self.w.outputs(), [0] * n)

    def test_watchdog(self):
        self.b.out(1, True)
        self.b.watchdog(300)
        time.sleep(0.8)
        self.assertEqual(self.w.outputs()[0], 0)
        r = self.b.read()
        self.assertEqual(r["OUT"][0], 0)

    def test_loop_exit_switches_outputs_off(self):
        # Ctrl-C (as mpremote sends) or an error ends the command loop, and the watchdog with it:
        # the outputs must not stay as they were.
        self.b.out(1, True)
        self.assertEqual(self.w.outputs()[0], 1)
        rfd, wfd = os.pipe()
        os.write(wfd, b"PING\n")

        class CtrlC:
            def fileno(self):
                return rfd

            def readline(self):
                raise KeyboardInterrupt
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.sim.fw.Loop(self.sim.board).run(CtrlC())
        finally:
            os.close(rfd)
            os.close(wfd)
        self.assertEqual(self.w.outputs(), [0] * len(self.w.pm.OUT_DRV))
        self.assertEqual(self.b.read()["EN"], 0)

    def test_stream_survives_an_error(self):
        board, calls = self.sim.board, []
        real = board.read_all

        def flaky():
            calls.append(1)
            if len(calls) == 1:
                raise MemoryError("simulated")
            return real()
        board.read_all = flaky
        got = []
        try:
            self.b.command("STREAM 100")
            for line in self.b._lines(time.monotonic() + 1.5):
                if '"stream"' in line:
                    got.append(json.loads(line))
                if len(got) >= 3:
                    break
        finally:
            self.b.command("STOP")
            del board.read_all
        self.assertEqual(len(got), 3)
        self.assertEqual((got[0]["ok"], got[0]["error"]), (False, "simulated"))
        self.assertTrue(all(r["ok"] for r in got[1:]))

    def test_stream(self):
        self.b.command("STREAM 100")
        lines = []
        deadline = time.monotonic() + 1.5
        for line in self.b._lines(deadline):
            if '"stream"' in line:
                lines.append(line)
            if len(lines) >= 4:
                break
        self.b.command("STOP")
        self.assertGreaterEqual(len(lines), 4)

    def test_errors_are_reported(self):
        with self.assertRaises(iob.BoardError):
            self.b.command("FROB")
        with self.assertRaises(iob.BoardError):
            self.b.out(99, True)
        with self.assertRaises(iob.BoardError):
            self.b.tc_type("X")
        self.assertTrue(self.b.ping())                         # still alive

    def test_missing_adc(self):
        addr = self.w.pm.ADCS[0][0]
        self.w.missing_adc.add(addr)
        try:
            r = self.b.read("I" if self.w.pm.CURRENT else "V")
            vals = r["I"] if self.w.pm.CURRENT else r["V"]
            self.assertIsNone(vals[0])                       # reported as null, loop keeps running
        finally:
            self.w.missing_adc.discard(addr)

    def test_missing_adc_at_boot(self):
        addr = self.w.pm.ADCS[0][0]
        saved = {k: sys.modules.get(k) for k in ("pinmap", "machine", "drivers", "ioboard", "main")}
        sb = sim.SimBoard(self.w.pm, missing_adc={addr})
        b = iob.IOBoard(sb.port, timeout=5)
        try:
            info = b.info()
            self.assertNotIn(addr, info["adcs_found"])
            self.assertNotIn(addr, info["i2c_scan"])
            self.assertTrue(any(f"0x{addr:02x}" in e for e in info["errors"]))
        finally:
            b.close()
            for fd in (sb.master, sb.slave):
                try:
                    os.close(fd)
                except OSError:
                    pass
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v

    def test_csv_log(self):
        with tempfile.TemporaryDirectory() as td:
            path = pathlib.Path(td) / "log.csv"
            n = iob.log(self.b, path, interval=0.2, duration=0.7, quiet=True)
            with path.open(newline="") as f:
                rows = list(csv.reader(f))
        self.assertGreaterEqual(n, 3)
        self.assertEqual(len(rows), n + 1)
        self.assertEqual(rows[0][:3], ["time", "elapsed_s", "I1_mA" if self.w.pm.CURRENT else rows[0][2]])
        self.assertEqual(len(rows[1]), len(rows[0]))


def _pinmap_for(**counts):
    """A firmware pin map for another board configuration, straight from the design model."""
    import design
    d = design.build(**counts)
    mod = types.ModuleType("pinmap")
    exec(design.pinmap_source(d), mod.__dict__)
    return mod


class OtherConfigTest(BoardTest):
    """Same tests on rev B's 8 + 8 + 8 + 8 board with ALERT lines (board.toml holds rev D)."""
    pinmap = _pinmap_for(n_cur=8, n_volt=8, n_tc=8, n_out=8, alerts=True, qwiic=True)


if __name__ == "__main__":
    unittest.main()
