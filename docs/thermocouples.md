# Reading thermocouples (and RTDs)

The inputs measure 4-20 mA loops, so a thermocouple can't connect to them directly. A
thermocouple gives only about 41 µV/°C (type K) and needs a floating measurement and
cold-junction compensation. The standard fix is a **2-wire temperature transmitter**. It sits
between the thermocouple and the board, and turns temperature into a 4-20 mA loop that the
board powers and reads like any other sensor. One transmitter uses one input channel.

The same transmitters also accept RTDs (Pt100/Pt1000), so this page applies to those too.

## What a transmitter must have to work with this board

| Requirement | Why |
|---|---|
| **2-wire (loop-powered), 4-20 mA output** | the board supplies the loop power through the terminal's **+** screw |
| **Minimum supply voltage of 18 V or less** | at 20 mA about 20 V reaches the transmitter after the current limiters and shunt; most need 7-12 V |
| **Maximum supply voltage of at least 24 V** | it must withstand the board's full 24 V when the loop current is low |
| **Galvanic isolation, input to output** (strongly recommended) | the board is not isolated: every loop return is tied to the 24 V supply's 0 V and to USB ground. Sheathed thermocouples are often grounded at the tip, for example welded or clamped to a steel vessel or column. A non-isolated transmitter then creates a ground loop, which shows up as offset or noise that looks like a real temperature change. |
| **Upscale burnout** (set at configuration) | a broken thermocouple drives the output above 21 mA, which the firmware can flag (NAMUR NE43) |

## Suggested transmitters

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
extension wire of the matching type** all the way to the transmitter, because ordinary copper
wire in between adds an error.

## Wiring

```
thermocouple ──(TC or extension wire, matching type and polarity)──► transmitter input
transmitter loop + ──► board CHn  +  (LOOP+, left screw)
transmitter loop − ──► board CHn  −  (SIG−,  right screw)
```

Watch the thermocouple polarity. In the US (ANSI) colour code the **red** lead is **negative**.
A reversed thermocouple reads backwards as the temperature changes.

## Configuring the transmitter

1. **Type:** match the thermocouple (K, J, T, N, ...).
2. **Range:** set 4 mA and 20 mA to the range you actually need, for example 0-400 °C. A
   narrower range gives finer steps: on 0-400 °C one ADC count (about 1 µA) is about 0.025 °C.
3. **Burnout:** set it upscale.
4. **Damping:** set filtering to suit how fast your process moves. Use little or none for
   fast temperature fronts, such as an adsorption bed.

## Firmware

```python
ma = read_ma(ch)                                    # see README, "Programming it"
if ma > 20.5:   status = "sensor open / burnout"
elif ma < 3.8:  status = "loop broken or transmitter fault"
temp_c = t_low + (ma - 4.0) / 16.0 * (t_high - t_low)
```

## Expected accuracy

| Source | Typical size |
|---|---|
| Thermocouple tolerance, type K | class 1: ±1.5 °C or 0.4 %; class 2: ±2.5 °C or 0.75 % |
| Transmitter, including cold-junction compensation | about ±0.5-1 °C, plus about 0.1 % of span |
| This board (0.1 % shunt, ADS1115 gain error) | well under 0.2 % of reading; remove it with a one-point check against a loop calibrator |

The thermocouple itself is usually the largest error. If you need better than about ±1 °C, use
RTDs (Pt100 class A) through the same transmitters, or calibrate each thermocouple in place.

## More channels later

If a rig needs more temperatures than you can spare 4-20 mA channels for, a rev B could put
thermocouple-to-digital chips on the Pico's unused pins:
- **MAX31856 on SPI:** GP0-GP3 for the bus, one GP20-22/GP26-28 pin per chip select.
- **MCP9600 on I²C:** shares the existing bus, at addresses 0x60-0x67.

Grounded-tip thermocouples would still need isolation on that design.
