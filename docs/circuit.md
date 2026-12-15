# How the circuit works

The [README](../README.md#how-it-works) has the block diagram. This page goes one level down: a
simplified schematic of one channel of each kind, then the full schematic. The pictures show rev D
(2 current, 2 voltage and 2 thermocouple inputs, 8 outputs), and `tools/images.sh` redraws them
from the design whenever it changes.

## One channel of each kind

### 4-20 mA input

<p align="center">
  <img src="img/current_channel.svg" alt="Simplified schematic of one 4-20 mA input channel" width="850">
</p>

The board powers the transmitter from 24 V, and the loop current returns through a 0.1 % 120 Ω
shunt, so 4-20 mA becomes 0.48-2.40 V at the ADC. There is a 30 mA current limiter on each side of
the loop. If a field wire shorts to 0 V or to +24 V, or a transmitter is wired backwards, the
current still cannot exceed 30 mA: nothing burns, and the channel reads out of range. A 1 kΩ /
10 nF filter and a clamp protect the ADC input.

### 0-10 V input

<p align="center">
  <img src="img/voltage_channel.svg" alt="Simplified schematic of one 0-10 V input channel with its sensor supply" width="850">
</p>

The divider loads the sensor with about 20 kΩ, which any 0-10 V output can drive. Readings are
valid up to about 13 V. Above that the clamp holds the ADC input, and even 24 V wired to SIG does no
harm. A shorted sensor supply trips its 100 mA resettable fuse, which resets once the short is
removed.

### Thermocouple input

<p align="center">
  <img src="img/tc_channel.svg" alt="Simplified schematic of one thermocouple channel on the isolated section" width="850">
</p>

The MAX31856 measures the thermocouple's microvolts and its own die temperature, then applies
cold-junction compensation and the linearisation for the type you set. The capacitors on each input
(10 nF from each leg to the isolated ground, 100 nF across the pair) filter out radio-frequency
noise. The ISOW7741 powers the isolated side from its built-in DC-DC converter and carries the SPI
bus and the first chip select across the barrier. An ISO6740 carries the second chip select (it has
room for three more). A green LED on the isolated side shows that its supply is up.

### 24 V output

<p align="center">
  <img src="img/output_channel.svg" alt="Simplified schematic of one 24 V output channel" width="850">
</p>

A 74AHCT541 buffer lifts the Pico's 3.3 V logic to 5 V to drive the MOSFET gate hard. A 100 kΩ
pull-down keeps each MOSFET off whenever the buffer is disabled. The buffer is disabled at
power-up, and enabled when GP14 is pulled low. The buffer's inputs draw under 1 µA even with its
5 V supply off, so a Pico running from USB alone doesn't feed the unpowered 5 V rail.

## Full schematic

The whole circuit on six sheets, every part and every wire. Click a sheet to open it full size.
Labels with the same name, such as `SDA` or `+24V`, are connected across sheets.

**Sheet 1: power entry, regulator, the Pico and I²C.** The fuse and surge clamp, the 5 V regulator,
the Pico's VSYS feed and the I²C pull-ups. It also shows every Pico pin and what it connects to.

<p align="center">
  <a href="img/schematic_1_power_mcu.svg"><img src="img/schematic_1_power_mcu.svg" alt="Schematic sheet 1: power entry, regulator, Raspberry Pi Pico and I2C pull-ups" width="900"></a>
</p>

**Sheet 2: the 4-20 mA inputs and their ADC.**

<p align="center">
  <a href="img/schematic_2_current.svg"><img src="img/schematic_2_current.svg" alt="Schematic sheet 2: two 4-20 mA input channels and an ADS1115 ADC" width="900"></a>
</p>

**Sheet 3: the 0-10 V inputs, their sensor supplies and their ADC.**

<p align="center">
  <a href="img/schematic_3_voltage.svg"><img src="img/schematic_3_voltage.svg" alt="Schematic sheet 3: two 0-10 V input channels, sensor supplies and an ADS1115 ADC" width="900"></a>
</p>

**Sheet 4: the isolation barrier.** The isolated DC-DC supply and its filters, the SPI isolator,
the chip-select isolator and the pull-ups.

<p align="center">
  <a href="img/schematic_4_isolation.svg"><img src="img/schematic_4_isolation.svg" alt="Schematic sheet 4: ISOW7741 isolated supply and SPI isolator, ISO6740 chip-select isolator" width="900"></a>
</p>

**Sheet 5: the two thermocouple converters** (isolated side).

<p align="center">
  <a href="img/schematic_5_thermocouples.svg"><img src="img/schematic_5_thermocouples.svg" alt="Schematic sheet 5: two MAX31856 thermocouple converters" width="900"></a>
</p>

**Sheet 6: the gate buffer and all eight outputs.**

<p align="center">
  <a href="img/schematic_6_outputs.svg"><img src="img/schematic_6_outputs.svg" alt="Schematic sheet 6: 74AHCT541 gate buffer and eight MOSFET output channels" width="900"></a>
</p>

`tools/schematic.py` draws these sheets and checks every drawn connection against the KiCad
schematic's netlist (423 pins on 138 parts). It refuses to write the sheets if any differ. The KiCad
schematic itself is in [fab/io_board_schematic.pdf](../fab/io_board_schematic.pdf). It joins every
part with net labels rather than wires, which is accurate but harder to follow.
