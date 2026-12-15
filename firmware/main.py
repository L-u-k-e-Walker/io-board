"""io-board firmware: a line-based command loop on the Pico's USB serial port.

Every command is one line of text; every reply is one line of JSON with "ok": true or false.
Commands (case-insensitive; channels count from 1):

  PING                      -> {"ok": true, "pong": true}
  INFO                      -> board revision, channel counts, TC types, ADCs found
  READ [I|V|TC]             -> all inputs (or one kind) plus output states
                               {"I": [mA...], "V": [volts...], "TC": [degC...], "CJ": [degC...],
                                "TCF": [[faults]...], "OUT": [0/1...], "EN": 1}
  OUT <n|ALL> <1|0|ON|OFF>  -> switch an output (or all of them)
  ENABLE <1|0>              -> output enable (0 releases every output, whatever OUT says)
  TCTYPE <B|E|J|K|N|R|S|T> [n]   thermocouple type, for all channels or channel n
  MAINS <50|60>             -> thermocouple noise filter for the local mains frequency
  STREAM <ms>               -> send a READ reply every <ms> (0 or STOP ends it; minimum 100)
  WATCHDOG <ms>             -> switch all outputs off if no command arrives for <ms> (0 = off)
  CAL <I|V> <n> <gain> <offset>   store a calibration (value = gain * reading + offset)

Install: copy main.py, ioboard.py, drivers.py and pinmap.py to the Pico (see firmware/README.md).
"""
import json
import select
import sys

try:
    from time import ticks_diff, ticks_ms
except ImportError:                       # CPython (host/sim.py)
    from drivers import ticks_diff, ticks_ms

from ioboard import Board

VERSION = "1.0.0"
stdout = sys.stdout            # the simulator (host/sim.py) points this at a virtual serial port


def send(obj):
    stdout.write(json.dumps(obj) + "\n")
    try:
        stdout.flush()
    except AttributeError:
        pass


class Loop:
    def __init__(self, board):
        self.b = board
        self.stream_ms = 0
        self.next_stream = 0
        self.watchdog_ms = 0
        self.last_cmd = ticks_ms()

    def handle(self, line):
        words = line.strip().upper().split()
        if not words:
            return None
        cmd, args = words[0], words[1:]
        b = self.b
        if cmd == "PING":
            return {"pong": True}
        if cmd == "INFO":
            r = b.info()
            r["firmware"] = VERSION
            return r
        if cmd == "READ":
            r = b.read_all()
            if args:
                keep = {"I": ("I",), "V": ("V",), "TC": ("TC", "CJ", "TCF")}.get(args[0])
                if keep is None:
                    raise ValueError("READ takes I, V or TC")
                r = {k: v for k, v in r.items() if k in keep or k in ("OUT", "EN")}
            return r
        if cmd == "OUT":
            if len(args) != 2:
                raise ValueError("usage: OUT <n|ALL> <1|0>")
            on = _onoff(args[1])
            if args[0] == "ALL":
                b.set_all(on)
            else:
                b.set_output(int(args[0]), on)
            return {"OUT": b.outputs(), "EN": b.enabled()}
        if cmd == "ENABLE":
            if len(args) != 1:
                raise ValueError("usage: ENABLE <1|0>")
            b.enable(_onoff(args[0]))
            return {"OUT": b.outputs(), "EN": b.enabled()}
        if cmd == "TCTYPE":
            if not args:
                raise ValueError("usage: TCTYPE <B|E|J|K|N|R|S|T> [n]")
            b.tc_config(tc_type=args[0], ch=int(args[1]) if len(args) > 1 else None)
            return {"tc_types": [t.tc_type for t in b.tc]}
        if cmd == "MAINS":
            if len(args) != 1:
                raise ValueError("usage: MAINS <50|60>")
            b.tc_config(mains_hz=int(args[0]))
            return {"mains_hz": int(args[0])}
        if cmd in ("STREAM", "STOP"):
            ms = int(args[0]) if (cmd == "STREAM" and args) else 0
            if ms and ms < 100:
                raise ValueError("STREAM interval must be >= 100 ms")
            self.stream_ms = ms
            self.next_stream = ticks_ms()
            return {"stream_ms": ms}
        if cmd == "WATCHDOG":
            if len(args) != 1:
                raise ValueError("usage: WATCHDOG <ms>")
            self.watchdog_ms = int(args[0])
            return {"watchdog_ms": self.watchdog_ms}
        if cmd == "CAL":
            if len(args) != 4 or args[0] not in ("I", "V"):
                raise ValueError("usage: CAL <I|V> <n> <gain> <offset>")
            b.set_cal(args[0], int(args[1]), float(args[2]), float(args[3]))
            return {"cal": b.cal}
        raise ValueError("unknown command " + cmd)

    def reply(self, line):
        try:
            r = self.handle(line)
            if r is None:
                return
            r["ok"] = True
        except Exception as e:            # report, never crash the loop
            r = {"ok": False, "error": str(e) or e.__class__.__name__}
        send(r)

    def tick(self):
        now = ticks_ms()
        if self.stream_ms and ticks_diff(now, self.next_stream) >= 0:
            self.next_stream = now + self.stream_ms
            try:
                r = self.b.read_all()
                r["ok"] = True
            except Exception as e:            # report it; streaming and the watchdog carry on
                r = {"ok": False, "error": str(e) or e.__class__.__name__}
            r["stream"] = True
            send(r)
        if self.watchdog_ms and ticks_diff(now, self.last_cmd) > self.watchdog_ms and any(self.b.outputs()):
            self.b.set_all(False)
            send({"ok": True, "watchdog": "all outputs off: no command for %d ms" % self.watchdog_ms})

    def run(self, stdin=None):
        stdin = stdin or sys.stdin
        poll = select.poll()
        poll.register(stdin, select.POLLIN)
        try:
            while True:
                wait = 50 if (self.stream_ms or self.watchdog_ms) else 1000
                if poll.poll(wait):
                    line = stdin.readline()
                    if not line:              # host side closed (simulator)
                        return
                    self.last_cmd = ticks_ms()
                    self.reply(line)
                self.tick()
        finally:
            # However the loop ends (Ctrl-C from mpremote, an error), nothing watches the outputs
            # any more, the watchdog included: switch them off rather than leave them as they were.
            self.b.set_all(False)
            self.b.enable(False)


def _onoff(word):
    if word in ("1", "ON", "TRUE"):
        return True
    if word in ("0", "OFF", "FALSE"):
        return False
    raise ValueError("expected 1/0 or ON/OFF, got " + word)


def main():
    Loop(Board()).run()


if __name__ == "__main__":
    main()
