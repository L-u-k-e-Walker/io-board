# PC tools: read the board, log to CSV, switch outputs

| File | What it is |
|---|---|
| [`iob.py`](iob.py) | Command-line tool and Python class (`IOBoard`) that talk to the board over USB. Works on Windows, macOS and Linux. |
| [`sim.py`](sim.py) | Simulated board: the real firmware runs on your PC against simulated chips, on a virtual serial port. Linux and macOS (on Windows, use WSL). |
| [`test_sim.py`](test_sim.py) | End-to-end tests: `iob.py` ↔ serial port ↔ firmware ↔ simulated ADCs and thermocouple converters. |

The board needs the firmware in [`firmware/`](../firmware) (see [its README](../firmware/README.md) to install it).

## Setup

You need Python 3.8 or newer and pyserial:

```sh
pip install pyserial
```

(or `conda env create -f environment.yml`, which also installs the board-generation tools).

`iob.py` finds the Pico by its USB ID. If you have more than one Pico plugged in, or the search fails, add `-p PORT`: for example `-p COM5` on Windows, `-p /dev/ttyACM0` on Linux, or `-p /dev/cu.usbmodem1101` on macOS. On Linux, your user needs to be in the `dialout` group to open the port.

## Command line

```sh
python host/iob.py info                     # board revision, channel counts, ADCs found
python host/iob.py read                     # every input once, as a table
python host/iob.py watch -i 0.5             # live table, refreshed every 0.5 s (Ctrl-C stops)
python host/iob.py log run1.csv -i 1 -d 3600   # CSV log: one row a second for an hour
python host/iob.py out 3 on                 # switch OUT3 on ("all" for every output)
python host/iob.py enable off               # release every output
python host/iob.py tctype J --ch 2          # thermocouple type (all channels without --ch)
python host/iob.py mains 50                 # thermocouple noise filter for 50 Hz mains
python host/iob.py raw "READ TC"            # send any firmware command, print the JSON reply
```

`read` prints:

```text
4-20 mA:
  I1       4.000 mA
  I2       6.000 mA
0-10 V:
  V1        0.500 V
  V2        1.750 V
Thermocouple:
  TC1        20.00 C   cold junction 24.75 C
  TC2        70.00 C   cold junction 24.75 C
Outputs (enabled): 1:off 2:off 3:ON  4:off 5:off 6:off 7:off 8:off
```

A current input below 3.6 mA is flagged `(below 4 mA: open loop?)`. A thermocouple with a fault shows `--` and the fault names, such as `OPEN` for a broken or unplugged thermocouple.

`log` writes one row per interval, flushed as it goes, so the file is usable even if the run is cut short. The columns are `time` (ISO 8601, local time), `elapsed_s`, `I1_mA`…, `V1_V`…, `TC1_C`…, `CJ1_C`… (cold junctions) and `OUT1`…. A channel that couldn't be read is left empty.

## From Python

```python
import sys; sys.path.insert(0, "host")     # or copy iob.py next to your script
from iob import IOBoard

with IOBoard() as b:                       # IOBoard("COM5") to pick the port
    print(b.info()["thermocouple"], "thermocouple channels")
    b.tc_type("K")
    r = b.read()                           # {"I": [mA...], "V": [V...], "TC": [degC...], "CJ": [...],
                                           #  "TCF": [[faults]...], "OUT": [0/1...], "EN": 1, "ok": True}
    if r["TC"][0] is not None and r["TC"][0] > 80:
        b.out(1, True)                     # OUT1 on
    b.watchdog(5000)                       # outputs go off if this script stops talking for 5 s
```

Every method returns the firmware's reply as a dict and raises `iob.BoardError` if the board reports an error or doesn't answer. The methods are `ping`, `info`, `read(kind=None)`, `out(ch, on)`, `enable(on)`, `tc_type(type, ch=None)`, `mains(hz)`, `watchdog(ms)`, `calibrate(kind, ch, gain, offset)`, and `command(line)` for anything else.

If a script switches outputs, set the watchdog. Then a crashed script or a pulled USB cable doesn't leave a heater or valve on.

## Without a board: the simulator

```sh
python host/sim.py
# Simulated io-board rev C on /dev/pts/5
#   2 x 4-20 mA, 2 x 0-10 V, 2 x thermocouple, 8 x output
# Try:  python host/iob.py -p /dev/pts/5 watch      (Ctrl-C here stops the simulator)
```

Then use any `iob.py` command with that port in a second terminal. The simulator runs the unchanged firmware files, with only MicroPython's `machine` module replaced. It models the ADS1115 and MAX31856 at register level, including the board's shunts, dividers and input clamps. The tests use it to check readings against the simulated sensors, calibration, open and unpowered thermocouples, a thermocouple section that loses power and comes back, the Pico's millisecond counter wrapping after 6 days, a missing ADC, the outputs and watchdog, the outputs switching off when the command loop stops, streaming (also past an error), error replies and CSV logging, on this board (rev C) and on rev B's 8/8/8/8 with ALERT lines:

```sh
python -m unittest host/test_sim.py -v
```

## Talking to the board without these tools

Any serial terminal or language works. The baud rate doesn't matter over USB. Send a command such as `READ`, end the line with LF (or CR LF), and read back one line of JSON. The firmware doesn't echo, so turn on local echo if you type commands by hand. [`firmware/README.md`](../firmware/README.md#protocol) lists the commands.
