#!/usr/bin/env python3
"""Talk to the io-board from a PC over USB: read inputs, log them to CSV, switch outputs.

Needs Python 3.8+ and pyserial (pip install pyserial). The board must run the firmware in
firmware/ (see firmware/README.md).

Command line:
    python host/iob.py info                     board revision, channel counts, ADCs found
    python host/iob.py read                     every input once, as a table
    python host/iob.py watch [-i 0.5]           live table, refreshed every 0.5 s (Ctrl-C stops)
    python host/iob.py log run1.csv [-i 1] [-d 3600]   CSV log, one row per interval, for -d seconds
    python host/iob.py out 3 on                 switch OUT3 on ("all" for every output)
    python host/iob.py enable off               release every output (outputs stay off)
    python host/iob.py tctype K [--ch 2]        thermocouple type, all channels or one
    python host/iob.py mains 50                 thermocouple filter for 50 Hz mains
    python host/iob.py raw "READ TC"            send one firmware command, print the reply
Add -p PORT (e.g. COM5 or /dev/ttyACM0) if the board isn't found automatically.

From Python:
    from iob import IOBoard
    with IOBoard() as b:
        r = b.read()                # {"I": [mA...], "V": [V...], "TC": [degC...], ...}
        b.out(1, True)              # OUT1 on
"""
import argparse
import csv
import datetime
import json
import os
import sys
import time

try:
    import serial
    import serial.tools.list_ports
except ImportError:                                   # pragma: no cover
    sys.exit("pyserial is required: pip install pyserial")

PICO_VID = 0x2E8A                 # Raspberry Pi (MicroPython's USB serial)


class BoardError(RuntimeError):
    pass


def find_port():
    ports = [p for p in serial.tools.list_ports.comports() if p.vid == PICO_VID]
    if not ports:
        raise BoardError("no Raspberry Pi Pico found on USB; pass -p PORT")
    if len(ports) > 1:
        names = ", ".join(p.device for p in ports)
        raise BoardError(f"several Picos found ({names}); pass -p PORT")
    return ports[0].device


class IOBoard:
    """One io-board on a serial port. Methods return the firmware's JSON replies as dicts."""

    def __init__(self, port=None, timeout=3.0):
        self.port = port or find_port()
        self.timeout = timeout
        self.ser = serial.Serial(self.port, 115200, timeout=0.2)
        self.ser.reset_input_buffer()
        self.command("STOP")                          # in case a previous session left a stream on

    # ------------------------------------------------------------------ plumbing
    def close(self):
        self.ser.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _lines(self, deadline):
        buf = b""
        while time.monotonic() < deadline:
            chunk = self.ser.readline()
            if not chunk:
                continue
            buf += chunk
            if not buf.endswith(b"\n"):
                continue
            line, buf = buf.decode(errors="replace").strip(), b""
            if line:
                yield line

    def command(self, cmd):
        """Send one command line and return its reply (stream lines in between are skipped)."""
        self.ser.write((cmd.strip() + "\n").encode())
        self.ser.flush()
        for line in self._lines(time.monotonic() + self.timeout):
            try:
                r = json.loads(line)
            except ValueError:
                continue                              # REPL banner or other noise
            if not isinstance(r, dict) or r.get("stream") or "watchdog" in r:
                continue
            if not r.get("ok"):
                raise BoardError(f"{cmd}: {r.get('error', 'failed')}")
            return r
        raise BoardError(f"no reply to {cmd!r} from {self.port}: is the io-board firmware running?")

    # ------------------------------------------------------------------ commands
    def ping(self):
        return self.command("PING").get("pong", False)

    def info(self):
        return self.command("INFO")

    def read(self, kind=None):
        return self.command("READ" + (f" {kind}" if kind else ""))

    def out(self, ch, on):
        """Switch output ch (1-based, or 'all')."""
        return self.command(f"OUT {ch} {1 if on else 0}")

    def enable(self, on):
        return self.command(f"ENABLE {1 if on else 0}")

    def tc_type(self, tc_type, ch=None):
        return self.command(f"TCTYPE {tc_type}" + (f" {ch}" if ch else ""))

    def mains(self, hz):
        return self.command(f"MAINS {hz}")

    def watchdog(self, ms):
        return self.command(f"WATCHDOG {int(ms)}")

    def calibrate(self, kind, ch, gain, offset):
        return self.command(f"CAL {kind} {ch} {gain} {offset}")


# ----------------------------------------------------------------------------- formatting
def table(r):
    rows = []

    def fmt(v, unit, digits):
        return "  --  " if v is None else f"{v:.{digits}f} {unit}"
    for name, key, unit, digits in (("4-20 mA", "I", "mA", 3), ("0-10 V", "V", "V", 3),
                                    ("Thermocouple", "TC", "C", 2)):
        vals = r.get(key, [])
        if not vals:
            continue
        rows.append(f"{name}:")
        for i, v in enumerate(vals, 1):
            extra = ""
            if key == "TC":
                faults = r.get("TCF", [[]] * len(vals))[i - 1]
                cj = r.get("CJ", [None] * len(vals))[i - 1]
                extra = f"   cold junction {fmt(cj, 'C', 2)}" + (f"   FAULT {','.join(faults)}" if faults else "")
                if "NO_RESPONSE" in faults:
                    extra += " (converter not answering: is the 24 V supply on?)"
                if "STARTING" in faults:
                    extra += " (converter just started: a reading follows within 0.25 s)"
            if key == "I" and v is not None and v < 3.6:
                extra = "   (below 4 mA: open loop?)"
            label = {"I": "I", "V": "V", "TC": "TC"}[key]
            rows.append(f"  {label}{i:<3} {fmt(v, unit, digits):>12}{extra}")
    if "OUT" in r:
        outs = " ".join(f"{i}:{'ON ' if s else 'off'}" for i, s in enumerate(r["OUT"], 1))
        rows.append(f"Outputs ({'enabled' if r.get('EN') else 'DISABLED'}): {outs}")
    return "\n".join(rows)


def csv_header(info):
    h = ["time", "elapsed_s"]
    h += [f"I{i}_mA" for i in range(1, info["current"] + 1)]
    h += [f"V{i}_V" for i in range(1, info["voltage"] + 1)]
    h += [f"TC{i}_C" for i in range(1, info["thermocouple"] + 1)]
    h += [f"CJ{i}_C" for i in range(1, info["thermocouple"] + 1)]
    h += [f"OUT{i}" for i in range(1, info["outputs"] + 1)]
    return h


def csv_row(r, t0):
    now = time.time()
    row = [datetime.datetime.fromtimestamp(now).isoformat(timespec="milliseconds"), f"{now - t0:.3f}"]
    for key in ("I", "V", "TC", "CJ", "OUT"):
        row += ["" if v is None else v for v in r.get(key, [])]
    return row


def log(board, path, interval, duration=None, quiet=False):
    info = board.info()
    t0 = time.time()
    n = 0
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(csv_header(info))
        next_t = time.monotonic()
        while duration is None or time.time() - t0 < duration:
            r = board.read()
            w.writerow(csv_row(r, t0))
            f.flush()
            n += 1
            if not quiet:
                print(f"\r{n} rows -> {path}", end="", flush=True)
            next_t += interval
            time.sleep(max(0.0, next_t - time.monotonic()))
    if not quiet:
        print()
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description="io-board PC tool", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("Command line:")[1].split("From Python:")[0])
    ap.add_argument("-p", "--port", help="serial port (default: find the Pico on USB)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    sub.add_parser("read")
    w = sub.add_parser("watch")
    w.add_argument("-i", "--interval", type=float, default=0.5)
    lg = sub.add_parser("log")
    lg.add_argument("file")
    lg.add_argument("-i", "--interval", type=float, default=1.0)
    lg.add_argument("-d", "--duration", type=float, default=None, help="seconds (default: until Ctrl-C)")
    o = sub.add_parser("out")
    o.add_argument("channel", help="1..n or all")
    o.add_argument("state", choices=["on", "off", "1", "0"])
    e = sub.add_parser("enable")
    e.add_argument("state", choices=["on", "off", "1", "0"])
    t = sub.add_parser("tctype")
    t.add_argument("type", choices=list("BEJKNRST") + list("bejknrst"))
    t.add_argument("--ch", type=int, default=None)
    m = sub.add_parser("mains")
    m.add_argument("hz", type=int, choices=[50, 60])
    rw = sub.add_parser("raw")
    rw.add_argument("command")
    a = ap.parse_args(argv)

    try:
        with IOBoard(a.port) as b:
            if a.cmd == "info":
                print(json.dumps(b.info(), indent=2))
            elif a.cmd == "read":
                print(table(b.read()))
            elif a.cmd == "watch":
                if os.name == "nt":
                    os.system("")              # lets the Windows console handle the screen-clear codes
                while True:
                    r = b.read()
                    print("\033[2J\033[H" + time.strftime("%H:%M:%S") + f"  {b.port}\n" + table(r), flush=True)
                    time.sleep(a.interval)
            elif a.cmd == "log":
                n = log(b, a.file, a.interval, a.duration)
                print(f"wrote {n} rows to {a.file}")
            elif a.cmd == "out":
                r = b.out(a.channel, a.state in ("on", "1"))
                print("outputs:", r["OUT"], "enabled" if r["EN"] else "DISABLED")
            elif a.cmd == "enable":
                r = b.enable(a.state in ("on", "1"))
                print("outputs:", r["OUT"], "enabled" if r["EN"] else "DISABLED")
            elif a.cmd == "tctype":
                print(b.tc_type(a.type.upper(), a.ch))
            elif a.cmd == "mains":
                print(b.mains(a.hz))
            elif a.cmd == "raw":
                print(json.dumps(b.command(a.command)))
    except KeyboardInterrupt:
        pass
    except (BoardError, serial.SerialException) as ex:
        sys.exit(f"error: {ex}")


if __name__ == "__main__":
    main()
