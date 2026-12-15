# io-board firmware (MicroPython)

The Pico runs a small command loop. The PC sends one line of text, and the board answers with one line of JSON. [`host/iob.py`](../host/iob.py) is the PC side: it reads, watches, logs to CSV and switches outputs. [`host/sim.py`](../host/sim.py) runs this same firmware on a PC against simulated chips, so you can try all of it without a board.

**Status:** the firmware passes 40 tests against the simulator ([`host/test_sim.py`](../host/test_sim.py)), for both this board (rev D, 2/2/2/8) and rev B's 8/8/8/8. It has not run on a built board yet.

## Files

| File | What it does |
|---|---|
| [`main.py`](main.py) | Command loop on the USB serial port. It starts at power-up. |
| [`ioboard.py`](ioboard.py) | `Board` class: inputs in mA, V and °C, outputs, thermocouple setup and calibration. |
| [`drivers.py`](drivers.py) | Drivers for the ADS1115 (I²C ADC) and the MAX31856 (thermocouple converter). |
| [`pinmap.py`](pinmap.py) | GPIO map and channel counts. `tools/design.py` generates it from [`board.toml`](../board.toml); don't edit it by hand. |

## Install

1. **Put MicroPython on the Pico.** Hold the BOOTSEL button while you plug in USB, and the Pico shows up as a drive called `RPI-RP2`. Copy the latest `.uf2` for the Raspberry Pi Pico from <https://micropython.org/download/RPI_PICO/> onto it. The Pico reboots into MicroPython.
2. **Copy the firmware.** From the repository root:
   ```sh
   pip install mpremote
   mpremote cp firmware/drivers.py firmware/ioboard.py firmware/pinmap.py firmware/main.py :
   mpremote reset
   ```
3. **Check it.** Run `python host/iob.py info`. It should list two ADCs (`adcs_found: [72, 73]`, which are 0x48 and 0x49) and an empty `errors` list.

`mpremote` still works while `main.py` is running: it interrupts the program with Ctrl-C. The firmware then switches every output off and disables them, because nothing is watching them any more. To stop the firmware from starting at power-up, delete it with `mpremote rm :main.py`.

USB alone powers the Pico and the ADCs. The isolated thermocouple section and the output driver run from the 24 V supply. Without 24 V, the thermocouple channels report `NO_RESPONSE`, and sensors on the other inputs have no power. When the 24 V comes on, the converters start with their power-on settings; the firmware notices on the next read and sets them up again, so you don't need to restart anything.

## Protocol

The board appears as a USB serial port (`COMx` on Windows, `/dev/ttyACM0` on Linux, `/dev/cu.usbmodem…` on macOS). Send one command per line. Commands are case-insensitive, and channels count from 1. Every reply is one line of JSON with `"ok": true`, or `"ok": false` and an `"error"` message.

| Command | Does | Reply (besides `"ok"`) |
|---|---|---|
| `PING` | Checks the link. | `{"pong": true}` |
| `INFO` | Reports the board. | `rev`, channel counts, `tc_types`, `mains_hz`, `adcs_found`, `i2c_scan`, `errors`, `firmware` |
| `READ` | Reads every input. | `I` (mA), `V` (V), `TC` (°C), `CJ` (cold junction, °C), `TCF` (fault lists), `OUT`, `EN` |
| `READ I`, `READ V`, `READ TC` | Reads one kind of input. | that kind, plus `OUT` and `EN` |
| `OUT <n\|ALL> <1\|0\|ON\|OFF>` | Switches one output, or all of them. | `OUT`, `EN` |
| `ENABLE <1\|0>` | `0` releases every output, whatever `OUT` says. `1` re-enables them. | `OUT`, `EN` |
| `TCTYPE <B\|E\|J\|K\|N\|R\|S\|T> [n]` | Sets the thermocouple type for all channels, or for channel `n`. | `tc_types` |
| `MAINS <50\|60>` | Sets the thermocouple noise filter for the local mains frequency. | `mains_hz` |
| `STREAM <ms>` | Sends a `READ` reply every `ms` milliseconds (minimum 100). `STREAM 0` or `STOP` ends it. | `stream_ms`; then replies with `"stream": true` |
| `WATCHDOG <ms>` | Switches every output off if no command arrives for `ms` milliseconds. `0` turns it off. | `watchdog_ms` |
| `CAL <I\|V> <n> <gain> <offset>` | Stores a calibration (value = gain × reading + offset) in `cal.json` on the Pico. | `cal` |

Example session:

```text
> READ TC
< {"TC": [20.0, 70.0], "CJ": [24.75, 24.75], "TCF": [[], []], "OUT": [0, 0, 0, 0, 0, 0, 0, 0], "EN": 1, "ok": true}
> OUT 3 ON
< {"OUT": [0, 0, 1, 0, 0, 0, 0, 0], "EN": 1, "ok": true}
> OUT 9 1
< {"ok": false, "error": "OUT channel must be 1..8"}
```

A value the board couldn't read comes back as `null`. For example, a current or voltage channel reads `null` when its ADC doesn't answer, and a thermocouple channel reads `null` when it has a fault. The thermocouple faults in `TCF` are the MAX31856's own flags: `OPEN` (broken or unplugged thermocouple), `TC_RANGE` and `CJ_RANGE` (out of range), `TC_HIGH`, `TC_LOW`, `CJ_HIGH` and `CJ_LOW` (threshold faults), and `OVER_UNDER_VOLTAGE` (input outside the converter's supply rails). The firmware adds `NO_RESPONSE` when the converter doesn't answer at all, and `STARTING` for 0.25 s after a converter starts (power-up, `TCTYPE`, `MAINS`, or the 24 V coming back), until its first new result is ready.

## Behaviour worth knowing

- **Power-up:** every output starts off, and the outputs are enabled (`EN` = 1). The watchdog and streaming are off.
- **Thermocouples:** every channel starts as type K with the 60 Hz filter. The settings are not saved, so send `TCTYPE` and `MAINS` after each power-up, or change the defaults in `MAX31856.__init__`. Each converter runs continuously (one conversion every 100–200 ms, including the open-circuit check), so a read returns the latest result.
- **Speed:** one ADC conversion takes about 8 ms at 128 samples/s. A full `READ` of this board's 4 analog channels takes about 40 ms (rev B's 16 take about 150 ms), so `STREAM` faster than about 50 ms doesn't give new values.
- **Calibration:** `CAL I 2 1.002 -0.015` sets channel I2 to read 1.002 × reading − 0.015 mA. The values survive power cycles (`cal.json` on the Pico). `CAL I 3 1 0` clears it.
- **Pin map:** `pinmap.py` is generated from `board.toml`. If you change the channel counts there, run `tools/build.sh` and copy the new `pinmap.py` to the Pico. The other firmware files stay the same.

## Using it from Python on the Pico

`ioboard.Board` works on its own, for example from the MicroPython REPL (`mpremote repl`, then Ctrl-C to stop `main.py`):

```python
from ioboard import Board
b = Board()
b.current_ma(1)        # 4-20 mA input 1, in mA
b.voltage_v(2)         # 0-10 V input 2, in volts at the terminal
b.thermocouple(2)      # (degC, cold-junction degC, faults)
b.tc_config(tc_type="J", ch=2)
b.set_output(4, True)  # OUT4 on
```

## Writing your own firmware

You can also program the Pico yourself, in MicroPython, C/C++ or Arduino. `tools/design.py`
generates the pin map from [`board.toml`](../board.toml) into [`pinmap.py`](pinmap.py); for this
board (rev D) it is:

| Pico pin | Function |
|---|---|
| GP2 / GP3 / GP4 | SPI0 SCK / MOSI / MISO to the thermocouple converters, through the isolators (SPI mode 1) |
| GP5, GP0 | chip select for TC1, TC2, active low, pulled high |
| GP6 … GP13 | OUT1 … OUT8 (high = on) |
| GP14 | output enable, **active low**; pulled high so outputs start off |
| GP20 / GP21 | I²C0 SDA / SCL to the ADCs (4.7 kΩ pull-ups) |
| GP1, GP15-GP19, GP22, GP26-GP28 | free |

| Inputs | ADC | I²C address | ADC inputs |
|---|---|---|---|
| I1-I2 | U501 | 0x48 | AIN0-AIN1 |
| V1-V2 | U502 | 0x49 | AIN0-AIN1 |

**Converting a reading:** with the ADC set to ±4.096 V, one count is 125 µV.
```
mA    = raw × 0.00104167                      # 125 µV across the 120 Ω shunt
volts = raw × 0.00050075                      # 125 µV × (15 k + 4.99 k) / 4.99 k
value = low + (mA − 4) / 16 × (high − low)    # scale a transmitter to its range
```
Current readings below about 3.8 mA or above about 20.5 mA usually mean a broken wire or a
faulty sensor (NAMUR NE43). The thermocouple converters report °C directly; their registers are in
the MAX31856 datasheet, and [`drivers.py`](drivers.py) has a short driver.

The two ADCs convert in parallel. Each one runs at 8-860 samples per second, shared across its
inputs, so slower data rates give quieter readings.
