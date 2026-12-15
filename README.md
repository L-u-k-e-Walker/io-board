# Pico Industrial I/O, rev D: 4-20 mA, 0-10 V and thermocouple inputs, 24 V outputs

**Industrial sensors, thermocouples and valves, controlled from a Python script on your laptop.**

A Raspberry Pi Pico carrier board for 2 standard 4-20 mA transmitters, 2 powered 0-10 V sensors,
2 thermocouples and 8 switched 24 V loads such as solenoid valves, relays, pumps and heaters. It
powers and protects the sensors, and the included PC tool reads, logs and switches over one USB
cable, so a process rig, test bench or lab experiment can run without a PLC.

<p align="center">
  <img src="docs/img/board_iso.png" alt="3D render of the assembled rev D board" width="900">
</p>

| | |
|---|---|
| **4-20 mA inputs** | 2, loop-powered by the board, so 2-wire transmitters connect directly. 30 mA limit on both sides of every loop. 16-bit: about 1 µA per count |
| **0-10 V inputs** | 2, with a 24 V sensor supply on each terminal (100 mA resettable fuse each). 20 kΩ input, about 0.5 mV per count; 24 V on the signal pin does no harm |
| **Thermocouple inputs** | 2, any type (B, E, J, K, N, R, S, T), on a galvanically isolated section. MAX31856 converters with cold-junction compensation, open-circuit detection and ±45 V input protection |
| **Outputs** | 8 × 24 V DC low-side switches, 2 A each (8 A total), with a flyback diode and LED on each. Off at power-up |
| **Controller** | Raspberry Pi Pico (RP2040) over USB, 16 of 26 GPIO in use. MicroPython firmware and PC tools included |
| **Power** | one 24 V DC supply: 10 A fuse, surge clamp, on-board 5 V and isolated 3.3 V |
| **Size** | 184 × 124 mm (7.24" × 4.88"), 4 layers, 4 × M3 mounting holes, 5.08 mm screw terminals |
| **Channel counts** | set in one file, [`board.toml`](board.toml). The schematic, board, firmware pin map and pictures are all generated from it |

**Status:** rev D is designed, routed and checked, but not yet built. It is ERC- and DRC-clean at
every severity, the board matches the schematic, and the fabrication files are ready to order. The
firmware and PC tools pass their tests against a simulated board.

**Contents:** [How it works](#how-it-works) · [Wiring](#wiring-it-up) · [Using it from a PC](#using-it-from-a-pc) ·
[Board layout](#board-layout) · [Changing the channel counts](#changing-the-channel-counts) ·
[Cost](#what-it-costs) · [Getting boards made](#getting-boards-made) · [Good to know](#good-to-know) ·
[Revisions](#revisions)

## How it works

<p align="center">
  <img src="docs/img/overview.svg" alt="Block diagram: transmitters, voltage sensors and thermocouples into ADCs and isolated converters, the Pico, a PC, the gate buffer, MOSFETs, loads and power entry" width="900">
</p>

- **4-20 mA inputs:** the board powers each 2-wire transmitter from 24 V. The loop current returns through a 0.1 % 120 Ω shunt, and an ADS1115 16-bit ADC reads the voltage over I²C. A 30 mA current limiter on each side of the loop means a shorted or reversed field wire just reads out of range.
- **0-10 V inputs:** each terminal feeds its sensor 24 V through a resettable fuse. A 0.1 % divider scales 0-10 V to 0-2.5 V for a second ADS1115, and a clamp protects it from anything higher.
- **Thermocouples:** each one connects straight to a MAX31856 converter, which measures the thermocouple and its own temperature (the cold junction) and reports °C. The converters sit on an isolated section; an ISOW7741 powers it and carries the SPI bus across.
- **Outputs:** a 74AHCT541 buffer lifts the Pico's 3.3 V logic to 5 V gate drive for eight MOSFETs, each switching its load to ground. Every output is off at power-up.

[docs/circuit.md](docs/circuit.md) has a simplified schematic of one channel of each kind and the
full six-sheet schematic.

## Who it's for

Lab and pilot-scale rigs (adsorption/PSA test rigs, gas-handling manifolds, reactors, environmental
chambers), test benches and teaching labs: anywhere you would otherwise use a PLC with analog and
thermocouple cards, or a DAQ box plus a relay board, but would rather control everything from
Python. It is not for mains voltage, safety functions or hazardous areas, and 4-wire
(self-powered) transmitters need modification.

## Wiring it up

<p align="center">
  <img src="docs/img/wiring.svg" alt="Wiring diagram, board to scale: a 2-wire transmitter, a 3-wire 0-10 V sensor, a thermocouple, a solenoid valve, the 24 V supply and USB to a PC" width="900">
</p>

| Terminal | Screws, left to right | Connect |
|---|---|---|
| **I1-I2** (top left) | **+** loop power out, **−** loop current in | 2-wire 4-20 mA transmitter: its + to **+**, its − to **−** |
| **V1-V2** (top, right of I2) | **GND**, **SIG**, **+24V** | 3-wire 0-10 V sensor: supply to **+24V**, 0 V / common to **GND**, output to **SIG** |
| **TC1-TC2** (bottom left, isolated) | **−**, **+** | thermocouple. In the US colour code the − leg is red; in the IEC code it is white |
| **OUT1-OUT8** (bottom) | **+24V**, **SW** | 24 V DC load between the two screws |
| **24V IN** (bottom right) | **+24V**, **GND** | 24 V DC supply, rated for the total load plus 0.5 A |
| **USB** (Pico, right edge) | | PC |

The board powers the loops and sensors, so don't add a separate supply for them. Every output has a
flyback diode, so valves and relays connect directly. Run thermocouple wire, or matching extension
cable, all the way to the terminal: copper wire in between adds an error.

## Using it from a PC

The Pico runs the MicroPython firmware in [firmware/](firmware), and [host/iob.py](host/iob.py)
(Python 3.8+ and `pyserial`) talks to it over USB. Once MicroPython is on the Pico:

```sh
pip install mpremote pyserial
mpremote cp firmware/drivers.py firmware/ioboard.py firmware/pinmap.py firmware/main.py :
mpremote reset

python host/iob.py read                       # every input once, as a table
python host/iob.py watch                      # live table
python host/iob.py log run1.csv -i 1 -d 3600  # one CSV row a second for an hour
python host/iob.py tctype K                   # thermocouple type (per channel with --ch)
python host/iob.py out 3 on                   # OUT3 on
```

Or from your own Python:

```python
from iob import IOBoard
with IOBoard() as b:
    r = b.read()               # {"I": [mA...], "V": [V...], "TC": [degC...], ...}
    if r["TC"][0] > 80:
        b.out(1, False)        # heater off
    b.watchdog(5000)           # all outputs off if this script stops talking for 5 s
```

**No board yet?** `python host/sim.py` runs the same firmware on your PC against simulated chips,
on a virtual serial port that `iob.py` can open. The test suite
(`python -m unittest host/test_sim.py`) uses it to check every command end to end.

[firmware/README.md](firmware/README.md) covers installing MicroPython, the line protocol,
calibration, and the pin map and conversions for writing your own firmware.
[host/README.md](host/README.md) covers the PC tool, CSV logging and the Python API.

## Board layout

<p align="center">
  <a href="docs/img/board_layout.png"><img src="docs/img/board_layout.png" alt="Board layout: top copper in red, bottom copper in blue, silkscreen, outline and inch dimensions" width="49%"></a>
  <a href="docs/img/board_top.png"><img src="docs/img/board_top.png" alt="Overhead 3D render of the board" width="49%"></a>
</p>

Left, the copper (top red, bottom blue, ground pours left out) with the outer dimensions; right,
the assembled board. Click either to enlarge.

- **Top left: the inputs,** each with its terminal, protection and filter, and an ADC below each kind.
- **Top right: the Pico and the 5 V regulator,** with the Pico's USB connector at the right edge.
- **Bottom left: the isolated thermocouple section,** inside a 4.5 mm copper-free strip on every layer. Only the two isolators cross it.
- **Bottom right: the outputs and power entry:** MOSFETs, flyback diodes and LEDs over the output terminals, the gate buffer above them, and the fuse and surge clamp by the 24 V input.

The inner layers are a ground plane and a +24 V plane, each split to give the isolated section its
own. [docs/design.md](docs/design.md) has the layout and verification details.

## Changing the channel counts

Edit the four numbers in [`board.toml`](board.toml):

```toml
[channels]
current = 2        # 4-20 mA loop inputs
voltage = 2        # 0-10 V sensor inputs
thermocouple = 2   # isolated MAX31856 inputs
outputs = 8        # 24 V low-side switched outputs
```

Then run `tools/build.sh` (KiCad 10 and Freerouting; see [docs/design.md](docs/design.md)) and
`tools/images.sh`. They check that the counts fit, then regenerate the schematic, the placed and
routed board, the fab files, `firmware/pinmap.py` and the pictures. The firmware and PC tools read
the counts from the board, so they need no changes. The limits:

- **ADCs:** each ADS1115 reads four channels of one kind, and there are four I²C addresses, so ⌈current / 4⌉ + ⌈voltage / 4⌉ ≤ 4.
- **GPIO:** 2 for I²C, 3 for SPI (if there are thermocouples), one chip select per thermocouple, one per output, 1 output enable and an optional ALERT line per ADC must come to 26 or fewer.

So 12 current, 4 voltage, 4 thermocouple and 4 outputs fit, and so does rev A's 16 current inputs
with 8 outputs. Two combinations have been routed and fully checked: 2/2/2/8 (this board) and
8/8/8/8 (rev B). Any other needs its own autoroute and checks before you order it, and
`fab_outputs.py` won't write the package unless ERC and DRC pass.

## What it costs

Estimated cost per finished board, in US dollars, from a turnkey assembler with parts at
distributor catalog prices (December 2026) and JLCPCB's published assembly fees:

<!-- cost:summary -->
| Boards | Parts | Bare board | Assembly | **Per board** | Whole order |
|---|---:|---:|---:|---:|---:|
| 1¹ | $180 | $39 | $108 | **$327** | $327 |
| 5 | $82 | $8 | $23 | **$113** | $564 |
| 10 | $77 | $6 | $13 | **$96** | $960 |
| 100 | $64 | $4 | $4 | **$72** | $7,158 |
| 1,000 | $58 | $4 | $2 | **$65** | $64,646 |

¹ JLCPCB's smallest order is 5 boards with 2 of them assembled, so 1 board costs that whole order, and you also get 1 more assembled board and 3 bare boards.
<!-- /cost:summary -->

From 5 boards up, parts are most of the cost, and the two thermocouple converters are the largest
line. Shipping, duties, tax and testing are not included, and a US assembler such as MacroFab will
likely cost more. [docs/cost.md](docs/cost.md) has the breakdown, what each channel adds, and every
part's price and source.

## Getting boards made

**Turnkey from MacroFab** (138 placements, all on the top side): upload
[fab/io_board_gerbers.zip](fab/io_board_gerbers.zip) (Gerber X2 and drills) and
[fab/io_board.XYRS](fab/io_board.XYRS) (placements with MPNs, in MacroFab's format), plus
[fab/io_board_BOM.csv](fab/io_board_BOM.csv) if it asks for a separate parts list. Choose 4 layers,
1.6 mm FR-4 and **1 oz copper on all layers**: the inner +24 V plane carries the output current.

**JLCPCB, PCBWay and others** work from the same Gerbers, the BOM and
[fab/io_board_pos.csv](fab/io_board_pos.csv); see [manufacturing/vendors.md](manufacturing/vendors.md).
**Bare boards** from any 4-layer fab need only the Gerber zip. The finest parts to solder yourself
are 0402 passives, the ADCs' 0.5 mm-pitch MSOP-10 and the converters' 0.65 mm-pitch TSSOP-14.

New to ordering boards? [manufacturing/](manufacturing) explains each file, what each vendor
needs, what to check before you pay (part stock, how the Pico is mounted, terminal-block fit) and
how to bring the boards up when they arrive.

## Good to know

- **Only the thermocouples are isolated,** and they share one isolated ground. That breaks ground loops, so a thermocouple welded to a grounded pipe or touching a heater doesn't upset the other readings. Several grounded-junction probes are fine if they touch the same metal; if they sit at different voltages, use insulated-junction probes. The 4 mm barrier is functional isolation, not a safety barrier.
- **Everything else shares one ground:** USB, the 24 V supply's 0 V and every 4-20 mA and 0-10 V return. If the PC and the 24 V supply are earthed at different points, use a USB isolator.
- **24 V DC only, and check the polarity.** The surge clamp starts conducting around 31 V. A reversed supply is held near −1 V by the clamp, but blows the 10 A fuse only if it can deliver well over 10 A; a typical supply of a few amps keeps pushing its current through the clamp, which heats up, so switch it off at once. There is no other reverse-polarity protection.
- **Outputs fail off:** at power-up, while the enable line is high, when the Pico is reset or unprogrammed, and when the firmware stops (for example on Ctrl-C from `mpremote`). If a PC script switches outputs, set the firmware watchdog. Don't rely on this board for safety interlocks.
- **Current limits:** 2 A per output and 8 A in total; each sensor supply is fused at 100 mA. Size the 24 V supply for your loads plus about 0.5 A.
- **Thermocouple accuracy** depends mostly on the thermocouple. The converter's cold junction is within ±0.7 °C from −20 to +85 °C and its voltage measurement within ±0.15 %, while standard type K wire alone is ±2.2 °C. Keep the board away from heat sources and draughts; [docs/thermocouples.md](docs/thermocouples.md) has the details.
- **A shorted loop runs warm:** about 0.7 W in that channel's current limiter, within its rating up to about 55 °C ambient.

## Revisions

**Rev D** (this one) is rev C with four fixes from review, made before any board was built:
- **U701 is a 74AHCT541** (was 74HCT541, same pinout). Its inputs draw under 1 µA even with its 5 V supply off, so when the Pico runs from USB alone, its 3.3 V signals no longer leak into the unpowered 5 V rail through the old part's input clamp diodes.
- **R622 is 220 Ω** (was 1 kΩ), so the isolated-supply LED runs at about 2 mA, as bright as the board's other LEDs.
- **The I1/I2 silkscreen labels** sit 0.4 mm higher, clear of the current limiters' pads.
- **The firmware checks each ADC at boot,** so `INFO` reports a missing one at once.

| Rev | Channels: 4-20 mA / 0-10 V / TC / out | Board | Notes | Files |
|---|---|---|---|---|
| D | 2 / 2 / 2 / 8 | 184 × 124 mm | rev C with the fixes above | [`rev-D` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-D) |
| C | 2 / 2 / 2 / 8 | 184 × 124 mm | rev B downsized: Pico moved to the top right, no ADC ALERT lines or Qwiic, about half the cost | [`rev-C` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-C) |
| B | 8 / 8 / 8 / 8 | 236 × 150 mm | added the 0-10 V and isolated thermocouple inputs, `board.toml`, the firmware, PC tool and simulator; ADC ALERT lines and Qwiic; about $143 a board at 100 | [`rev-B` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-B) |
| A | 16 / 0 / 0 / 8 | 196 × 132 mm | first version: 4-20 mA inputs and outputs only | [`rev-A` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-A) |

Each tag holds that revision's design, fab files and documentation. To rebuild rev B from this
version, set its counts and options in `board.toml` and run `tools/build.sh` (about 45 minutes of
autorouting), or check out the tag.

## Repository

| Path | What |
|---|---|
| `board.toml` | channel counts and options: the one file to edit |
| `io_board.kicad_pro`, `.kicad_sch`, `.kicad_pcb` | the KiCad 10 design (generated) |
| `fab/` | ready-to-order files, ERC and DRC reports, schematic, assembly and copper PDFs |
| `firmware/`, `host/` | the MicroPython firmware; the PC tool, Python API, simulator and tests |
| `manufacturing/` | getting boards made: the files explained, vendors, checklists, bring-up |
| `docs/` | the circuit, design notes and verification, the cost estimate, a thermocouple guide, and the pictures |
| `tools/`, `routing/` | the generators, the scripted routing and fab-output flow, and the Freerouting job |

## License

MIT; see [LICENSE](LICENSE). You may build, modify and sell boards made from this design, including
closed derivatives, as long as copies of these files keep the copyright and license notice. The
design comes with no warranty: it is your job to check it is fit for your use. Footprints from the
KiCad libraries stay under KiCad's library license, CC-BY-SA 4.0, whose exception lets designs and
generated files that use them carry any license.
