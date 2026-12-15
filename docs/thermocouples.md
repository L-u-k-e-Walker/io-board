# Reading thermocouples

Rev D reads thermocouples directly. It has two 2-wire inputs, **TC1-TC2**, on an isolated
section at the bottom left of the board. Each input has its own MAX31856 converter. The
converter measures the thermocouple voltage and its own temperature (the cold junction),
applies the conversion for the type you set, and reports °C.

This page covers wiring, settings, faults, accuracy and grounding. The last part covers 4-20 mA
temperature transmitters. Those still suit RTDs, rigs that need more temperatures than the board has inputs,
and rev A boards, which have no thermocouple inputs.

## Wiring

The TC terminal screws are, left to right, **−** then **+**.

| Type | + leg (US / IEC colour) | − leg (US / IEC colour) | Good for |
|---|---|---|---|
| K | yellow / green | red / white | general purpose; the usual default |
| T | blue / brown | red / white | below about 350 °C; the tightest standard tolerance near room temperature |
| J | white / black | red / white | equipment that specifies it |
| E | purple / violet | red / white | the largest signal of the common types |
| N | orange / pink | red / white | high temperatures; drifts less than K |

The platinum types R, S and B also work. R and S give a quarter of type K's signal or less,
and B less still, so expect noisier readings.

- **Run thermocouple wire, or matching extension cable, all the way to the screw.** Every joint
  between different metals is another thermocouple, so a stretch of copper wire in the middle
  adds an error that depends on how far that joint's temperature is from the board's.
- **Check the polarity.** In the US colour code the red lead is negative; in the IEC code the
  white lead is. A reversed thermocouple reads *lower* when the tip gets hotter.
- **Keep the pair twisted** and away from valve, motor and mains wiring.
- **Unused channels** read `null` with an `OPEN` fault. That's harmless.

## Settings

Every channel starts as type K, with its noise filter set for 60 Hz mains. The settings are
not saved, so send them after each power-up:

```
python host/iob.py tctype K            # all channels
python host/iob.py tctype T --ch 2     # one channel
python host/iob.py mains 50            # 50 Hz mains (Europe, most of Asia); 60 in the Americas
```

From Python, `b.tc_type("T", 3)` and `b.mains(50)` do the same. To change the power-up defaults,
edit `MAX31856.__init__` in [firmware/drivers.py](../firmware/drivers.py). Each converter runs
continuously, with one new reading every 100-200 ms including the open-circuit check.

## What a reading contains

`READ` (or `b.read()` in Python) returns three lists for the thermocouples:

- **`TC`:** the temperature of each channel in °C, in steps of 0.0078125 °C. It is `null`
  (`None`) whenever the channel has a fault.
- **`CJ`:** each converter's own temperature in °C, the cold junction.
- **`TCF`:** each channel's faults, as names.

| Fault | Meaning | What to check |
|---|---|---|
| `OPEN` | no thermocouple, or a broken wire | the screws; the probe's continuity |
| `TC_RANGE` | the temperature is outside the range of the type you set | the type setting; the probe |
| `CJ_RANGE` | the converter itself is outside its rated range for that type | whether the board is too hot or too cold |
| `OVER_UNDER_VOLTAGE` | an input is outside the converter's supply rails | a probe touching something powered; grounded probes at different voltages (see [Isolation and grounding](#isolation-and-grounding)) |
| `NO_RESPONSE` | the converter doesn't answer | the 24 V supply, which powers the isolated section; the green LED on that section |
| `STARTING` | the converter has just started and has no new result yet: after power-up, `TCTYPE`, `MAINS`, or the 24 V coming back while USB kept the Pico on | nothing: it clears within 0.25 s, and the firmware restores the converter's settings by itself |
| `TC_HIGH`, `TC_LOW`, `CJ_HIGH`, `CJ_LOW` | threshold faults | nothing: the firmware leaves the thresholds at the chip's defaults, which normal use never reaches |

## Accuracy

| Source | Size |
|---|---|
| Thermocouple wire, US standard limits | type K: ±2.2 °C or ±0.75 % of the reading, whichever is larger; type T: ±1.0 °C or ±0.75 % |
| Thermocouple wire, US special limits | type K: ±1.1 °C or ±0.4 %; type T: ±0.5 °C or ±0.4 % |
| Converter, cold junction | ±0.7 °C max, with the board between −20 and +85 °C |
| Converter, thermocouple voltage | ±0.15 % max full-scale and linearity error |
| Terminal temperature vs converter temperature | the whole difference; see below |

The IEC grades are similar: for type K, class 2 is ±2.5 °C or ±0.75 % and class 1 is ±1.5 °C
or ±0.4 %.

The thermocouple is usually the largest error. There is also one error the board's layout
decides. The real cold junction is where the thermocouple meets the copper terminal screw, but
the converter measures its own temperature, about 18 mm away. Any difference between the two
adds straight to the reading. Keep the board out of draughts and away from heat sources, such as
the 24 V supply, so the terminals and the converters stay at the same temperature.

For better than about ±1 °C, calibrate each probe in place against a reference, such as an ice
bath or a calibrated probe, and apply the offset in your script. The firmware's `CAL` command
covers only the current and voltage inputs.

## Isolation and grounding

- **The section is isolated** from the rest of the board, the 24 V supply and the PC. An
  ISOW7741 carries the SPI bus across and powers the section from its built-in DC-DC converter.
  An ISO6740 carries the second chip select. A 4.5 mm copper-free strip on every layer surrounds
  the section, and design rules keep its copper 4 mm from everything else. This is functional
  isolation, which breaks ground loops. It is not a safety barrier, so keep thermocouples away
  from mains voltages.
- **Grounded-junction probes are fine.** A probe welded to a grounded vessel pulls the whole
  section to that vessel's voltage, and nothing else on the board notices.
- **The channels share one isolated ground**, so they are not isolated from each other.
  Several grounded probes on the same metal are fine. If grounded probes touch metal at
  different voltages, for example two separately earthed skids, or a heater element, use
  insulated-junction probes. Otherwise expect offsets or `OVER_UNDER_VOLTAGE` faults.
- **Each input survives ±45 V** relative to the isolated ground, for example a probe that
  brushes a 24 V line.
- **Speed:** for fast temperature fronts, such as in an adsorption bed, the probe is usually
  slower than the converter. Grounded and exposed junctions respond faster than insulated ones,
  and thin probes faster than thick ones. The isolated inputs make grounded-junction probes
  usable.

## Changing the number of thermocouple channels

Set `thermocouple` in [`board.toml`](../board.toml), then rebuild. The GPIO budget and the
limits are in the README under [Changing the channel counts](../README.md#changing-the-channel-counts).
Two counts are routed and checked: 2/2/2/8 (rev D) and 8/8/8/8 (rev B, under the `rev-B` tag).
Any other count must be routed and checked before you order it. Rev B has eight thermocouple
inputs.

## 4-20 mA temperature transmitters

A **2-wire temperature transmitter** sits between the sensor and the board. It turns
temperature into a 4-20 mA loop that a current input (I1, I2) powers and reads like any other
transmitter. One transmitter uses one current input. Use one when:

- **The sensor is an RTD** (Pt100/Pt1000). The board has no RTD inputs, and the same
  transmitters accept RTDs.
- **You need more temperatures than there are thermocouple inputs**, and have a current input spare. For many more, rev B (eight of each) or a custom `board.toml` fits better.
- **The run is long or electrically noisy.** A 4-20 mA loop on ordinary copper cable is far less
  sensitive to interference than a thermocouple's microvolts.
- **The board is rev A**, which has no thermocouple inputs.

### What a transmitter must have to work with this board

| Requirement | Why |
|---|---|
| **2-wire (loop-powered), 4-20 mA output** | the board supplies the loop power through the terminal's **+** screw |
| **Minimum supply voltage of 18 V or less** | at 20 mA about 20 V reaches the transmitter after the current limiters and the shunt; most need 7-12 V |
| **Maximum supply voltage of at least 24 V** | it must withstand the board's full 24 V when the loop current is low |
| **Galvanic isolation, input to output** (strongly recommended) | the current inputs are not isolated: every loop return is tied to the 24 V supply's 0 V and to USB ground. Sheathed thermocouples are often grounded at the tip, for example welded or clamped to a steel vessel or column. A non-isolated transmitter then creates a ground loop, which shows up as offset or noise that looks like a real temperature change. |
| **Upscale burnout** (set at configuration) | a broken thermocouple drives the output above 21 mA, which your script can flag (NAMUR NE43) |

### Suggested transmitters

All of these are isolated, loop-powered and configurable for the common thermocouple types. Each
one works within the board's supply window. Prices are list prices seen in December 2026; check
before ordering.

| Transmitter | Mounting | Supply | Isolation | Thermocouple types | Notes |
|---|---|---|---|---|---|
| **INOR IPAQ C330** / **IPAQ R330** | C330: in the probe's head (DIN B); R330: DIN rail | 8-36 V | 1500 VAC | B, C, D, E, J, K, N, R, S, T; also RTD, mV, Ω | 0.08 % of span typical. Part 70C3300012 has NFC configuration from a phone. About $210-225. |
| **PR electronics 5334B** | in head | 7.2-30 V | 1.5 kVAC test / 50 VAC working | the common types | PC-programmable. Very widely used, and stocked by RS and other distributors. |
| **Omega TX13** | in head | check the datasheet (needs a minimum ≤ 18 V) | galvanic | thermocouples (and RTDs) | a "smart", configurable transmitter; about $200-215 |
| **Acromag TT233** | DIN rail | 12-32 V (series spec; confirm for the TT233) | input to output | thermocouple / mV | rail-mount; good for a panel next to the board |

**Not recommended** unless every thermocouple is insulated from ground (ungrounded junction):
- **Non-isolated budget transmitters** such as the Omega TX91A (about $140).
- **Acromag TT231**, which is non-isolated and also RTD-only.

**Head or rail?** Use head-mount when the probe has a connection head: the thermocouple wire
stays short, and the long run back to the board is ordinary copper cable carrying 4-20 mA.
Use DIN-rail units when bare probes come back to a panel. In that case run **thermocouple
extension wire of the matching type** all the way to the transmitter.

### Wiring a transmitter

```
thermocouple ──(TC or extension wire, matching type and polarity)──► transmitter input
transmitter loop + ──► board In  +  (left screw)
transmitter loop − ──► board In  −  (right screw)
```

### Configuring the transmitter

1. **Type:** match the thermocouple (K, J, T, N, ...).
2. **Range:** set 4 mA and 20 mA to the range you actually need, for example 0-400 °C. A
   narrower range gives finer steps: on 0-400 °C one ADC count (about 1 µA) is about 0.026 °C.
3. **Burnout:** set it upscale.
4. **Damping:** set filtering to suit how fast your process moves. Use little or none for
   fast temperature fronts, such as an adsorption bed.

### Reading it

```python
from iob import IOBoard

T_LOW, T_HIGH = 0.0, 400.0            # the range set in the transmitter
with IOBoard() as b:
    ma = b.read()["I"][1]             # input I2
if ma is None:   print("no reading from the ADC")
elif ma > 20.5:  print("sensor open / burnout")
elif ma < 3.8:   print("loop broken or transmitter fault")
else:            print(T_LOW + (ma - 4.0) / 16.0 * (T_HIGH - T_LOW), "°C")
```

### Expected accuracy

| Source | Typical size |
|---|---|
| Thermocouple tolerance | the same as for a direct input; see [Accuracy](#accuracy) |
| Transmitter, including cold-junction compensation | about ±0.5-1 °C, plus about 0.1 % of span |
| This board (0.1 % shunt, ADS1115 gain error) | well under 0.2 % of reading. Remove it with a check against a loop calibrator, and store the correction with `CAL I <n> <gain> <offset>` |

The thermocouple itself is usually the largest error. If you need better than about ±1 °C, use
RTDs (Pt100 class A) through the same transmitters, or calibrate each thermocouple in place.
