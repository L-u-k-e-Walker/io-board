# Pico Industrial I/O: 16 × 4-20 mA in, 8 × 24 V out

**Industrial sensors and valves, controlled from a Python script on your laptop.**

This board connects a Raspberry Pi Pico to 16 standard 4-20 mA sensors and 8 switched 24 V loads.
It powers and protects the sensor loops, reads them with 16-bit ADCs, and switches solenoid valves,
relays, pumps and lamps at up to 2 A each. A single USB cable connects it to a PC, so you can run a
process rig, test bench or lab experiment without a PLC.

<p align="center">
  <img src="docs/img/board_iso.png" alt="3D render of the assembled board" width="900">
</p>

| | |
|---|---|
| **Inputs** | 16 × 4-20 mA, loop-powered by the board, so 2-wire transmitters connect directly |
| **Resolution** | 16-bit: about 1 µA per count, 0.007 % of the 4-20 mA span |
| **Protection** | 30 mA current limiter on both sides of every loop; shorts and miswiring are harmless |
| **Outputs** | 8 × 24 V DC low-side switches, 2 A each (8 A total), with a flyback diode and LED on each |
| **Controller** | Raspberry Pi Pico (RP2040) over USB; MicroPython, C/C++ or Arduino |
| **Power** | one 24 V DC supply: 10 A fuse, surge clamp, reverse-polarity protection, on-board 5 V |
| **Size** | 196 × 132 mm, 4 × M3 mounting holes, 5.08 mm screw terminals |

> **Status: rev A has been designed, routed and checked (DRC-clean, matches the schematic) but not
> yet built.** The fabrication files are ready to order. Expect a rev B once the first boards have
> been tested.

**Jump to:** [What it does](#what-it-does) · [Wiring](#wiring-it-up) · [Full schematic](#full-schematic) ·
[Programming](#programming-it) · [Get one](#get-one) · [Good to know](#good-to-know)

---

## What it does

<p align="center">
  <img src="docs/img/overview.svg" alt="Block diagram: transmitters, loop power, ADCs, Pico, PC, gate driver, MOSFETs, loads, power entry" width="900">
</p>

**Measuring:**
1. Each input powers a 2-wire transmitter from the 24 V rail.
2. The transmitter sets the loop current: 4 mA at 0 % of its range, 20 mA at 100 %.
3. The current returns through a 0.1 % precision 120 Ω resistor, so 4-20 mA becomes 0.48-2.40 V.
4. Four ADS1115 ADCs digitise those voltages, and the Pico reads them over I²C.

**Switching:**
1. The Pico drives eight gate-driver channels.
2. Each channel turns on a MOSFET that connects its load to ground.
3. The load is connected between +24 V and the output terminal, so it switches on.

All outputs stay off at power-up, and until the firmware sets an enable line.

## Who it's for

- **Lab and pilot-scale rigs:** read pressure transducers, mass-flow meters, level and temperature transmitters, and sequence solenoid valves. Examples are gas-handling and adsorption/PSA test rigs, reactors and environmental chambers.
- **Test benches:** cycle valves or actuators and log the sensor response.
- **Teaching labs and makerspaces:** a safe, low-voltage way to work with real industrial signals.
- **Anyone choosing between a PLC with analog cards or a DAQ box plus a relay board** who would rather control everything from Python.

Not suitable for: mains voltage, safety functions or hazardous areas, 4-wire (self-powered)
transmitters without modification, or setups that need galvanic isolation (see [Good to know](#good-to-know)).

## Wiring it up

<p align="center">
  <img src="docs/img/wiring.svg" alt="Wiring diagram: transmitters to the input terminals, valve and relay to the output terminals, 24 V supply, USB to a PC" width="900">
</p>

| Terminal | Left screw | Right screw | Connect |
|---|---|---|---|
| **CH1-CH16** (top edge) | **+** LOOP+ | **−** SIG− | 2-wire transmitter: its + to **+**, its − to **−** |
| **OUT1-OUT8** (bottom edge) | **+24V** | **SW** | 24 V DC load between the two screws |
| **24V IN** (bottom right) | **+24V** | **GND** | 24 V DC supply, rated for the total load plus 1 A |
| **USB** (Pico, left edge) | | | PC |

The board supplies the loop power, so don't add a separate loop supply.

**Thermocouples and RTDs** connect through a 2-wire temperature transmitter, which turns the
sensor into a 4-20 mA loop. [docs/thermocouples.md](docs/thermocouples.md) lists suitable
isolated models, and covers wiring, configuration and accuracy.

Every output has a flyback diode, so inductive loads such as valves and relays connect directly.

<p align="center">
  <img src="docs/img/board_top.png" alt="Top view of the board" width="800">
</p>

## How each channel works

<p align="center">
  <img src="docs/img/input_channel.svg" alt="Simplified schematic of one 4-20 mA input channel" width="850">
</p>

There is a 30 mA current limiter on each side of the loop. If a field wire shorts to 0 V or to
+24 V, or a transmitter is wired backwards, the current still cannot exceed 30 mA. Nothing burns
and the channel simply reads out of range. A 1 kΩ / 10 nF filter and a clamp protect the ADC input.

<p align="center">
  <img src="docs/img/output_channel.svg" alt="Simplified schematic of one 24 V output channel" width="850">
</p>

A 74HCT541 buffer lifts the Pico's 3.3 V logic to 5 V to drive the MOSFET gate hard. A 100 kΩ
pull-down keeps each MOSFET off whenever the buffer is disabled. The buffer is disabled at
power-up, and enabled when GP14 is pulled low.

## Full schematic

The whole circuit on three sheets, every part and every wire. Click a sheet to open it full
size. Labels with the same name, such as `SDA` or `+24V`, are connected across sheets.

**Sheet 1: power entry, 5 V regulator and the Pico.** This sheet shows the fuse and surge clamp,
the 5 V regulator and the Pico's VSYS feed. It also shows every Pico pin and what it connects
to, the I²C and enable pull-ups, and the LEDs.

<p align="center">
  <a href="docs/img/schematic_1_power_mcu.svg"><img src="docs/img/schematic_1_power_mcu.svg" alt="Schematic sheet 1: power entry, regulator and Raspberry Pi Pico" width="900"></a>
</p>

**Sheet 2: all sixteen inputs, wired into the four ADCs.**

<p align="center">
  <a href="docs/img/schematic_2_inputs.svg"><img src="docs/img/schematic_2_inputs.svg" alt="Schematic sheet 2: sixteen 4-20 mA input channels and four ADS1115 ADCs" width="900"></a>
</p>

**Sheet 3: the gate buffer and all eight outputs.**

<p align="center">
  <a href="docs/img/schematic_3_outputs.svg"><img src="docs/img/schematic_3_outputs.svg" alt="Schematic sheet 3: 74HCT541 gate buffer and eight MOSFET output channels" width="900"></a>
</p>

These sheets are generated from the KiCad schematic by `tools/schematic.py`. The generator
checks every drawn connection against the schematic's netlist (535 pins on 195 parts) and
refuses to write the sheets if any differ. The KiCad schematic itself is in
[fab/io_board_schematic.pdf](fab/io_board_schematic.pdf). It joins every part with net labels
rather than wires, which is accurate but harder to follow.

## Programming it

| Pico pin | Function |
|---|---|
| GP4 / GP5 | I²C SDA / SCL to the ADCs (4.7 kΩ pull-ups on board) |
| GP6 … GP13 | OUT1 … OUT8 (high = on) |
| GP14 | output enable, **active low**; pulled high so outputs start off |
| GP15 | status LED |
| GP16 … GP19 | ALERT/READY from ADC 1 … 4 (optional) |

| Inputs | ADC | I²C address | ADC input |
|---|---|---|---|
| CH1-CH4 | U3 | 0x48 | AIN0-AIN3 |
| CH5-CH8 | U4 | 0x49 | AIN0-AIN3 |
| CH9-CH12 | U5 | 0x4A | AIN0-AIN3 |
| CH13-CH16 | U6 | 0x4B | AIN0-AIN3 |

**Converting a reading:** with the ADC set to ±4.096 V, one count is 125 µV. Across the 120 Ω
shunt that is 1.0417 µA.
```
mA    = raw × 0.0010417
value = low + (mA − 4) / 16 × (high − low)       # scale to the transmitter's range
```
Readings below about 3.8 mA or above about 20.5 mA usually mean a broken wire or a faulty sensor (NAMUR NE43).

A minimal MicroPython example. It follows the schematic but has not been run on hardware yet:

```python
from machine import Pin, I2C
import time

i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=400_000)
outputs = [Pin(gp, Pin.OUT, value=0) for gp in range(6, 14)]   # OUT1..OUT8, start off
enable_n = Pin(14, Pin.OUT, value=1)                            # high = outputs disabled

def read_ma(ch):
    """Loop current of input ch (1-16) in mA."""
    addr, ain = 0x48 + (ch - 1) // 4, (ch - 1) % 4
    # single-shot, AINx vs GND, ±4.096 V range, 128 samples/s, comparator off
    cfg = 0x8000 | (4 + ain) << 12 | 1 << 9 | 1 << 8 | 4 << 5 | 3
    i2c.writeto_mem(addr, 1, cfg.to_bytes(2, "big"))
    time.sleep_ms(9)
    raw = int.from_bytes(i2c.readfrom_mem(addr, 0, 2), "big")
    if raw & 0x8000:
        raw -= 1 << 16
    return raw * 4.096 / 32768 / 120 * 1000

enable_n.value(0)       # outputs live
outputs[0].value(1)     # OUT1 on: e.g. open a valve
print([round(read_ma(ch), 3) for ch in range(1, 17)])
```

The Pico appears on the PC as a USB serial port. Print readings as lines and read them with
`pyserial`, or drive the board interactively with `mpremote`.

The four ADCs convert in parallel. Each one runs at 8-860 samples per second, shared across its
four inputs, so slower data rates give quieter readings.

## Get one

**New to ordering boards?** [manufacturing/](manufacturing) explains the whole process:
- what each file is for
- what MacroFab, JLCPCB, PCBWay and OSH Park each need
- a checklist for before you order
- a step-by-step bring-up for when the boards arrive

**Assembled, from MacroFab** (all parts on the top side, 195 placements). Upload these files and accept the quote:
- [fab/io_board_gerbers.zip](fab/io_board_gerbers.zip): board fabrication files (Gerber X2 and drills)
- [fab/io_board.XYRS](fab/io_board.XYRS): part placement, with each part's MPN, in MacroFab's format
- [fab/io_board_BOM.csv](fab/io_board_BOM.csv): parts list, if the platform asks for one separately

Board options: 4 layers, 1.6 mm FR-4, **1 oz copper on all layers** (the inner +24 V plane carries the output current).

Before you order:
- check MacroFab stock for every part number
- decide how to mount the Pico: solder the castellated module straight onto its pads, or use 2 × 20-pin headers or sockets
- confirm the MKDSN terminal-block bodies fit side by side (they sit 0.84 mm apart)

**Other assemblers** (JLCPCB, PCBWay and others) work from the same Gerbers, the BOM and
[fab/io_board_pos.csv](fab/io_board_pos.csv). See [manufacturing/vendors.md](manufacturing/vendors.md).

**Bare boards, assembled yourself.** Any 4-layer PCB fab accepts the same Gerber zip. The
smallest parts are 0603 passives and the ADCs' 0.5 mm-pitch MSOP-10, which are fine with solder
paste and a hot-air station or reflow oven.

**Make it yours.** Everything is KiCad 10 and scripted. Open `io_board.kicad_pro`, change what you
need, then run `tools/fab_outputs.py`: it refuses to build the files unless the design checks
pass. See [docs/design.md](docs/design.md).

## Good to know

- **Not isolated.** The USB ground, the 24 V supply's 0 V and every loop return are the same node. If the PC and the 24 V supply are earthed at different points, use a USB isolator.
- **24 V DC only.** The surge clamp starts conducting around 31 V. A reversed supply is caught by the clamp and blows the 10 A fuse, which is replaceable.
- **Outputs fail off.** They stay off at power-up, when the enable line is high, and when the Pico is reset or unprogrammed. Don't rely on this board for safety interlocks.
- **Current limits:** 2 A per output and 8 A in total. Size the supply for your loads plus about 1 A.
- **A shorted loop runs warm.** A sustained short puts about 0.7 W into that channel's current limiter. That is within its rating up to about 55 °C ambient, and the limiter reduces its own current as it heats.

## Repository

| Path | What |
|---|---|
| `io_board.kicad_pro` / `.kicad_sch` / `.kicad_pcb` | the KiCad 10 design |
| `fab/` | ready-to-order files, DRC report, schematic, assembly and copper PDFs |
| `manufacturing/` | how to get boards made: the files explained, vendors, checklists, bring-up |
| `docs/design.md` | layout decisions, verification, how to rebuild everything |
| `docs/thermocouples.md` | reading thermocouples and RTDs through 2-wire transmitters |
| `docs/img/` | the pictures on this page (`tools/render_3d.py`, `tools/diagrams.py`, `tools/schematic.py`) |
| `tools/` | the scripted routing and fabrication-output flow |
| `routing/` | input placement and the Freerouting job and result |
| `LICENSE` | MIT |

## License

MIT; see [LICENSE](LICENSE). You may build, modify and sell boards made from this design,
including closed derivatives, as long as copies of these files keep the copyright and license
notice. The design comes with no warranty: it is your job to check it is fit for your use.

Footprints taken from the KiCad libraries stay under KiCad's library license, CC-BY-SA 4.0.
That license includes an exception that lets designs and generated files that use them carry
any license.
