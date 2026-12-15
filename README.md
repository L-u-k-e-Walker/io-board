# Pico Industrial I/O, rev D: 4-20 mA, 0-10 V and thermocouple inputs, 24 V outputs

**Industrial sensors, thermocouples and valves, controlled from a Python script on your laptop.**

This board connects a Raspberry Pi Pico to 2 standard 4-20 mA transmitters, 2 powered 0-10 V
sensors, 2 thermocouples and 8 switched 24 V loads. It powers and protects the sensors, reads
them with 16-bit ADCs and isolated thermocouple converters, and switches solenoid valves, relays,
pumps and heaters at up to 2 A each. One USB cable connects it to a PC, and the included tools
read, log and switch from the command line or from Python. You can run a process rig, test bench
or lab experiment without a PLC.

<p align="center">
  <img src="docs/img/board_iso.png" alt="3D render of the assembled rev D board" width="900">
</p>

| | |
|---|---|
| **4-20 mA inputs** | 2, loop-powered by the board, so 2-wire transmitters connect directly. 30 mA limit on both sides of every loop. 16-bit: about 1 µA per count |
| **0-10 V inputs** | 2, with a 24 V sensor supply on each terminal (100 mA resettable fuse each). 20 kΩ input, about 0.5 mV per count; 24 V on the signal pin does no harm |
| **Thermocouple inputs** | 2, any type (B, E, J, K, N, R, S, T), on a galvanically isolated section. MAX31856 converters with cold-junction compensation, open-circuit detection and ±45 V input protection |
| **Outputs** | 8 × 24 V DC low-side switches, 2 A each (8 A total), with a flyback diode and LED on each |
| **Controller** | Raspberry Pi Pico (RP2040) over USB, 16 of 26 GPIO in use. MicroPython firmware and PC tools included |
| **Power** | one 24 V DC supply: 10 A fuse, surge clamp, on-board 5 V and isolated 3.3 V |
| **Size** | 184 × 124 mm (7.24" × 4.88"), 4 layers, 4 × M3 mounting holes, 5.08 mm screw terminals |
| **Channel counts** | set in one file, [`board.toml`](board.toml). The schematic, board, firmware pin map and pictures are all generated from it |

> **Status: rev D has been designed, routed and checked, but not yet built.** It is ERC- and
> DRC-clean at every severity, and the board matches the schematic. The fabrication files are
> ready to order. The firmware and PC tools pass their tests against a simulated board.
> Rev C (2/2/2/8 initial compact design) is preserved under the [`rev-C` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-C),
> rev B (8 of each channel type, 236 × 150 mm) under the [`rev-B` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-B),
> and rev A (16 × 4-20 mA in, 8 × 24 V out) under the [`rev-A` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-A).

**Jump to:** [What it does](#what-it-does) · [Wiring](#wiring-it-up) · [Board layout](#board-layout) ·
[Full schematic](#full-schematic) · [Using it from a PC](#using-it-from-a-pc) ·
[Changing the channel counts](#changing-the-channel-counts) · [What it costs](#what-it-costs) · [Get one](#get-one) ·
[Good to know](#good-to-know)

---

## What's new in rev D

Rev D keeps rev C's downsized 2/2/2/8 hardware and fixes three issues caught before fabrication:

- **No USB back-powering into `+5V`:** `U701` changes from `SN74HCT541DWR` to the pin-compatible **`SN74AHCT541DWR`** (`74AHCT541`), whose `I_off` inputs prevent current leaking through input clamp diodes into an unpowered `+5V` rail when the Pico runs from USB alone.
- **Readable isolated power indicator:** `R622` drops from `1 kΩ` to `220 Ω` so `D601` (`V_F ≈ 2.7–3.2 V`) draws ~2 mA on `+3V3_ISO` instead of staying dim.
- **Silkscreen & boot ADC probe:** `I1`/`I2` labels shift clear of the `D101`/`D102` solder mask openings, and `ADS1115.__init__` probes the config register when `ALERT/RDY` is unused so `INFO` (`adcs_found` / `errors`) detects missing ADCs at boot.

Rev C's own changes over rev B (184 × 124 mm compact layout with USB on the right edge, no ALERT/Qwiic, about half the cost at 100 boards) and rev B's additions over rev A are all preserved.

## What it does

<p align="center">
  <img src="docs/img/overview.svg" alt="Block diagram: transmitters, voltage sensors and thermocouples into ADCs and isolated converters, the Pico, a PC, the gate buffer, MOSFETs, loads and power entry" width="900">
</p>

**4-20 mA (current) inputs:**
1. Each input powers a 2-wire transmitter from the 24 V rail.
2. The transmitter sets the loop current: 4 mA at 0 % of its range, 20 mA at 100 %.
3. The current returns through a 0.1 % precision 120 Ω resistor, so 4-20 mA becomes 0.48-2.40 V.
4. An ADS1115 ADC digitises those voltages, and the Pico reads them over I²C.

**0-10 V (voltage) inputs:**
1. Each terminal supplies its sensor with 24 V through a 100 mA resettable fuse.
2. A 0.1 % divider scales the sensor's 0-10 V output to 0-2.5 V.
3. A second ADS1115 digitises it.

**Thermocouple inputs:**
1. Each thermocouple connects straight to a MAX31856 converter.
2. The converter measures the thermocouple voltage and its own temperature (the cold junction), and turns both into °C for the type you set.
3. The converters sit on an isolated section of the board, with their own 3.3 V supply. Digital isolators carry the SPI bus across.

**Switching:**
1. The Pico drives eight gate-driver channels through a buffer.
2. Each channel turns on a MOSFET that connects its load to ground.
3. The load is connected between +24 V and the output terminal, so it switches on.

All outputs stay off at power-up, and until the firmware sets an enable line.

## Who it's for

- **Lab and pilot-scale rigs:** read bed and wall thermocouples, pressure transducers, mass-flow meters and humidity sensors, and sequence solenoid valves. Examples are adsorption/PSA test rigs, gas-handling manifolds, reactors and environmental chambers.
- **Test benches:** cycle valves, heaters or actuators and log the response.
- **Teaching labs and makerspaces:** a safe, low-voltage way to work with real industrial signals.
- **Anyone choosing between a PLC with analog and thermocouple cards, or a DAQ box plus a relay board,** who would rather control everything from Python.

Not suitable for: mains voltage, safety functions or hazardous areas, or 4-wire (self-powered)
transmitters without modification. Only the thermocouple section is isolated (see [Good to know](#good-to-know)).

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

The board supplies the loop and sensor power, so don't add a separate supply for them.

Run the thermocouple wire, or matching thermocouple extension cable, all the way to the terminal.
Copper wire in between adds an error. Every output has a flyback diode, so inductive loads such as
valves and relays connect directly.

<p align="center">
  <img src="docs/img/board_top.png" alt="Overhead 3D render of the board" width="850">
</p>

## Board layout

<p align="center">
  <a href="docs/img/board_layout.png"><img src="docs/img/board_layout.png" alt="Board layout: top copper in red, bottom copper in blue, silkscreen and outline" width="900"></a>
</p>

Top copper is red, bottom copper blue (the ground pours on both are left out so the traces show).
The dimension lines give the outer size: 7.24" × 4.88" (184 × 124 mm).
The board is laid out in four areas:

- **Top left: the inputs.** Each 4-20 mA column holds a terminal, two current limiters (SOT-223, with copper to spread their heat), the shunt, the filter and the clamp. Each 0-10 V column holds a terminal, the polyfuse, the divider, the filter and the clamp. Each kind has its ADC below it.
- **Top right: the Pico and the 5 V regulator,** with the Pico's USB connector at the right edge.
- **Bottom left: the isolated thermocouple section.** A 4.5 mm copper-free strip on every layer surrounds it, and design rules keep its copper 4 mm from everything else. Only the two isolators straddle the strip.
- **Bottom right: the outputs and power entry.** The MOSFETs, flyback diodes and LEDs sit over the output terminals, the gate buffer above them, and the fuse, surge clamp and bulk capacitor by the 24 V input.

The two inner layers are planes: ground on In1 and +24 V on In2, each split to give the isolated
section its own ground and 3.3 V. Freerouting routed the signals, and scripts placed the power copper.
[docs/design.md](docs/design.md) has the details.

## How each channel works

<p align="center">
  <img src="docs/img/current_channel.svg" alt="Simplified schematic of one 4-20 mA input channel" width="850">
</p>

There is a 30 mA current limiter on each side of the loop. If a field wire shorts to 0 V or to
+24 V, or a transmitter is wired backwards, the current still cannot exceed 30 mA. Nothing burns,
and the channel simply reads out of range. A 1 kΩ / 10 nF filter and a clamp protect the ADC input.

<p align="center">
  <img src="docs/img/voltage_channel.svg" alt="Simplified schematic of one 0-10 V input channel with its sensor supply" width="850">
</p>

The divider loads the sensor with about 20 kΩ, which any 0-10 V output can drive. Readings are
valid up to about 13 V. Above that the clamp holds the ADC input, and even 24 V wired to SIG
does no harm. A shorted sensor supply trips its 100 mA resettable fuse; it resets once the
short is removed.

<p align="center">
  <img src="docs/img/tc_channel.svg" alt="Simplified schematic of one thermocouple channel on the isolated section" width="850">
</p>

The MAX31856 measures the thermocouple's microvolts and its own die temperature, then applies
cold-junction compensation and the linearisation for the type you set. The capacitors on each
input (10 nF from each leg to the isolated ground, 100 nF across the pair) filter out
radio-frequency noise. The ISOW7741 carries the SPI bus across the barrier and also powers the
isolated side from its built-in DC-DC converter, and the first chip select. An ISO6740 carries
the second (it has room for three more). A green LED on the isolated side shows that its supply is up.

<p align="center">
  <img src="docs/img/output_channel.svg" alt="Simplified schematic of one 24 V output channel" width="850">
</p>

A 74AHCT541 buffer lifts the Pico's 3.3 V logic to 5 V to drive the MOSFET gate hard. A 100 kΩ
pull-down keeps each MOSFET off whenever the buffer is disabled. The buffer is disabled at
power-up, and enabled when GP14 is pulled low.

## Full schematic

The whole circuit on six sheets, every part and every wire. Click a sheet to open it full size.
Labels with the same name, such as `SDA` or `+24V`, are connected across sheets.

**Sheet 1: power entry, regulator, the Pico and I²C.** The fuse and surge clamp, the 5 V regulator, the Pico's VSYS feed and the I²C pull-ups. It also shows every Pico pin and what it connects to.

<p align="center">
  <a href="docs/img/schematic_1_power_mcu.svg"><img src="docs/img/schematic_1_power_mcu.svg" alt="Schematic sheet 1: power entry, regulator, Raspberry Pi Pico and I2C pull-ups" width="900"></a>
</p>

**Sheet 2: the 4-20 mA inputs and their ADC.**

<p align="center">
  <a href="docs/img/schematic_2_current.svg"><img src="docs/img/schematic_2_current.svg" alt="Schematic sheet 2: two 4-20 mA input channels and an ADS1115 ADC" width="900"></a>
</p>

**Sheet 3: the 0-10 V inputs, their sensor supplies and their ADC.**

<p align="center">
  <a href="docs/img/schematic_3_voltage.svg"><img src="docs/img/schematic_3_voltage.svg" alt="Schematic sheet 3: two 0-10 V input channels, sensor supplies and an ADS1115 ADC" width="900"></a>
</p>

**Sheet 4: the isolation barrier.** The isolated DC-DC supply and its filters, the SPI isolator, the chip-select isolator and the pull-ups.

<p align="center">
  <a href="docs/img/schematic_4_isolation.svg"><img src="docs/img/schematic_4_isolation.svg" alt="Schematic sheet 4: ISOW7741 isolated supply and SPI isolator, ISO6740 chip-select isolator" width="900"></a>
</p>

**Sheet 5: the two thermocouple converters** (isolated side).

<p align="center">
  <a href="docs/img/schematic_5_thermocouples.svg"><img src="docs/img/schematic_5_thermocouples.svg" alt="Schematic sheet 5: two MAX31856 thermocouple converters" width="900"></a>
</p>

**Sheet 6: the gate buffer and all eight outputs.**

<p align="center">
  <a href="docs/img/schematic_6_outputs.svg"><img src="docs/img/schematic_6_outputs.svg" alt="Schematic sheet 6: 74AHCT541 gate buffer and eight MOSFET output channels" width="900"></a>
</p>

`tools/schematic.py` draws these sheets and checks every drawn connection against the KiCad
schematic's netlist (423 pins on 138 parts). It refuses to write the sheets if any differ. The
KiCad schematic itself is in [fab/io_board_schematic.pdf](fab/io_board_schematic.pdf). It joins
every part with net labels rather than wires, which is accurate but harder to follow.

## Using it from a PC

The Pico runs the MicroPython firmware in [firmware/](firmware). The PC talks to it over USB with
[host/iob.py](host/iob.py), which needs Python 3.8+ and `pyserial`.

1. **Install the firmware:** put MicroPython on the Pico, then copy the four files:
   ```sh
   pip install mpremote pyserial
   mpremote cp firmware/drivers.py firmware/ioboard.py firmware/pinmap.py firmware/main.py :
   mpremote reset
   ```
2. **Read, log and switch:**
   ```sh
   python host/iob.py read                       # every input once
   python host/iob.py watch                      # live table
   python host/iob.py log run1.csv -i 1 -d 3600  # one CSV row a second for an hour
   python host/iob.py tctype K                   # thermocouple type (per channel with --ch)
   python host/iob.py out 3 on                   # OUT3 on
   ```
   `read` prints a table. This one comes from the simulator described below:
   ```text
   4-20 mA:
     I1       4.000 mA
     I2       6.000 mA
   0-10 V:
     V1        0.500 V
     ...
   Thermocouple:
     TC1        20.00 C   cold junction 24.75 C
     ...
   Outputs (enabled): 1:off 2:off 3:ON  4:off 5:off 6:off 7:off 8:off
   ```
3. **Or from your own Python:**
   ```python
   from iob import IOBoard
   with IOBoard() as b:
       r = b.read()               # {"I": [mA...], "V": [V...], "TC": [degC...], ...}
       if r["TC"][0] > 80:
           b.out(1, False)        # heater off
       b.watchdog(5000)           # all outputs off if this script stops talking for 5 s
   ```

**No board yet?** `python host/sim.py` runs the same firmware on your PC against simulated ADCs and
thermocouple converters, on a virtual serial port that `iob.py` can open. The test suite
(`python -m unittest host/test_sim.py`) uses it to check every command end to end.

[firmware/README.md](firmware/README.md) covers installing, the line protocol and calibration.
[host/README.md](host/README.md) covers the PC tool, CSV logging and the Python API.

## Programming it yourself

You can also write your own firmware in MicroPython, C/C++ or Arduino. The pin map is generated
from `board.toml` into [firmware/pinmap.py](firmware/pinmap.py):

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
faulty sensor (NAMUR NE43). The thermocouple converters report °C directly. Their registers are
in the MAX31856 datasheet, and [firmware/drivers.py](firmware/drivers.py) has a short driver.

The two ADCs convert in parallel. Each one runs at 8-860 samples per second, shared across its
inputs, so slower data rates give quieter readings.

## Changing the channel counts

Edit the four numbers in [`board.toml`](board.toml):

```toml
[channels]
current = 2        # 4-20 mA loop inputs
voltage = 2        # 0-10 V sensor inputs
thermocouple = 2   # isolated MAX31856 inputs
outputs = 8        # 24 V low-side switched outputs
```

Then run `tools/build.sh` (KiCad 10 and Freerouting; see [docs/design.md](docs/design.md)). It
checks that the counts fit, then regenerates the GPIO map, the schematic, the placed board, the
routing, the fab files and `firmware/pinmap.py`. `tools/images.sh` redraws the pictures on this
page. The firmware and PC tools read the counts from the board, so they need no changes.

The limits come from the Pico and the ADC addresses:
- **ADCs:** each ADS1115 reads four channels of one kind, and there are four I²C addresses, so ⌈current / 4⌉ + ⌈voltage / 4⌉ ≤ 4.
- **GPIO:** 2 for I²C, 3 for SPI (if there are thermocouples), one chip select per thermocouple, one per output, 1 output enable, and 1 ALERT line per ADC (optional; turn it off in `board.toml`). That must come to 26 or fewer.

For example, 12 current inputs, 4 voltage inputs, 4 thermocouples and 4 outputs fit, and so does
rev A's 16 current inputs with 8 outputs. The board grows or shrinks to fit the channels. When the
inputs leave the top right of the board empty, as on rev C/D, the Pico and regulator move up there
and the board gets shorter. Two combinations have been routed and fully checked: 8/8/8/8 (rev B)
and 2/2/2/8 (rev D). A new combination needs its own autoroute (a few minutes for rev D, about 45
for rev B), and `fab_outputs.py` won't write the package unless ERC and DRC pass.

## What it costs

Estimated cost per finished board, in US dollars, built by a turnkey assembler with parts at
distributor catalog prices (December 2026). Assembly is costed with JLCPCB's published fees:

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

From 5 boards up, parts are most of it, and the two thermocouple converters are the largest
single line. A single board costs JLCPCB's whole minimum order, so ordering a few at once is much
cheaper per board. Shipping, import duties, tax and testing are not included, and a US assembler such as MacroFab
will likely cost more. [docs/cost.md](docs/cost.md) has the breakdown, what each channel adds,
every part's price and source, and how to update the estimate.

## Get one

**New to ordering boards?** [manufacturing/](manufacturing) explains the whole process:
- what each file is for
- what MacroFab, JLCPCB, PCBWay and OSH Park each need
- a checklist for before you order
- a step-by-step bring-up for when the boards arrive

**Assembled, from MacroFab** (all parts on the top side, 138 placements). Upload these files and accept the quote:
- [fab/io_board_gerbers.zip](fab/io_board_gerbers.zip): board fabrication files (Gerber X2 and drills)
- [fab/io_board.XYRS](fab/io_board.XYRS): part placement, with each part's MPN, in MacroFab's format
- [fab/io_board_BOM.csv](fab/io_board_BOM.csv): parts list, if the platform asks for one separately

Board options: 4 layers, 1.6 mm FR-4, **1 oz copper on all layers** (the inner +24 V plane carries the output current).

Before you order:
- check MacroFab stock for every part number, especially the MAX31856, ISOW7741 and ISO6740
- decide how to mount the Pico: solder the castellated module straight onto its pads, or use 2 × 20-pin headers or sockets
- confirm the MKDSN terminal-block bodies fit side by side (0.84 mm apart for the 2-pin input blocks, 0.76 mm for the 3-pin ones)

**Other assemblers** (JLCPCB, PCBWay and others) work from the same Gerbers, the BOM and
[fab/io_board_pos.csv](fab/io_board_pos.csv). See [manufacturing/vendors.md](manufacturing/vendors.md).

**Bare boards, assembled yourself.** Any 4-layer PCB fab accepts the same Gerber zip. The smallest
parts are 0402 capacitors and ferrite beads at the isolated supply, the ADCs' 0.5 mm-pitch
MSOP-10 and the converters' 0.65 mm-pitch TSSOP-14. All are fine with solder paste and a hot-air
station or reflow oven.

## Good to know

- **Only the thermocouples are isolated.** The isolated section breaks ground loops, so a thermocouple welded to a grounded pipe or touching a heater doesn't upset the other readings. The isolator chips are rated 5 kV rms, but the board's 4 mm barrier is functional isolation, not a safety barrier.
- **The thermocouples share one isolated ground.** They are isolated from the rest of the board, not from each other. Several grounded-junction probes are fine if they touch the same metal. If they sit at different voltages, use insulated-junction probes.
- **Everything else shares one ground.** The USB ground, the 24 V supply's 0 V and every 4-20 mA and 0-10 V return are the same node. If the PC and the 24 V supply are earthed at different points, use a USB isolator.
- **24 V DC only, and check the polarity.** The surge clamp starts conducting around 31 V. A reversed supply flows through the clamp, which holds the board near −1 V, but it blows the 10 A fuse (replaceable) only if the supply can deliver well over 10 A. A typical current-limited supply of a few amps keeps pushing its full current through the clamp, which heats up, so switch a reversed supply off at once. The board has no other reverse-polarity protection.
- **Outputs fail off.** They stay off at power-up, when the enable line is high, when the Pico is reset or unprogrammed, and when the firmware stops (for example on Ctrl-C from `mpremote`). If a PC script switches outputs, set the firmware watchdog. Don't rely on this board for safety interlocks.
- **Current limits:** 2 A per output and 8 A in total. Each 0-10 V sensor supply is fused at 100 mA. Size the 24 V supply for your loads plus about 0.5 A (the two sensor supplies, the two loops and the board itself).
- **Thermocouple accuracy** depends mostly on the thermocouple. The converter's cold junction is within ±0.7 °C from −20 to +85 °C, and its voltage measurement within ±0.15 %; standard type K wire alone is ±2.2 °C. Keep the board away from heat sources and draughts so the terminals and the converters stay at the same temperature. [docs/thermocouples.md](docs/thermocouples.md) has the details.
- **A shorted loop runs warm.** A sustained short puts about 0.7 W into that channel's current limiter. That is within its rating up to about 55 °C ambient, and the limiter reduces its own current as it heats.

## Repository

| Path | What |
|---|---|
| `board.toml` | channel counts and options: the one file to edit |
| `io_board.kicad_pro` / `.kicad_sch` / `.kicad_pcb` | the KiCad 10 design (generated) |
| `fab/` | ready-to-order files, ERC and DRC reports, schematic, assembly and copper PDFs |
| `firmware/` | MicroPython firmware for the Pico |
| `host/` | PC tool, Python API, simulator and its tests |
| `manufacturing/` | how to get boards made: the files explained, vendors, checklists, bring-up |
| `docs/design.md` | design decisions, verification, how to rebuild everything |
| `docs/cost.md`, `docs/prices.toml` | bulk price estimate at 10, 100 and 1000 boards, and the prices behind it (`tools/cost.py`) |
| `docs/thermocouples.md` | thermocouple wiring, settings, faults, accuracy and grounding; 4-20 mA transmitters for RTDs, extra channels and rev A |
| `docs/img/` | the pictures on this page (`tools/images.sh`) |
| `tools/` | the generators and the scripted routing and fabrication-output flow |
| `routing/` | the placed board and the Freerouting job, result and log |
| `LICENSE` | MIT |

## Earlier revisions

- **Rev B** has 8 of each channel type, ADC ALERT lines and a Qwiic connector on a 236 × 150 mm board, using all 26 GPIO. Estimated $143 a board at 100. Frozen under the [`rev-B` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-B).
- **Rev A** has 16 × 4-20 mA inputs and 8 outputs on a 196 × 132 mm board. Frozen under the [`rev-A` tag](https://github.com/L-u-k-e-Walker/io-board/tree/rev-A).

Each tag holds that revision's design, fab files and documentation. To build rev B again from
this version, set its counts and options in `board.toml` and run `tools/build.sh` (a fresh
autoroute, about 45 minutes), or check out the tag.

## License

MIT; see [LICENSE](LICENSE). You may build, modify and sell boards made from this design,
including closed derivatives, as long as copies of these files keep the copyright and license
notice. The design comes with no warranty: it is your job to check it is fit for your use.

Footprints taken from the KiCad libraries stay under KiCad's library license, CC-BY-SA 4.0.
That license includes an exception that lets designs and generated files that use them carry
any license.
