# Checklists: before you order, and when the boards arrive

## Before you upload

- [ ] The design checks pass. For this board, `tools/fab_outputs.py` runs ERC and DRC and stops if anything fails. `fab/io_board_erc.rpt` and `fab/io_board_drc.rpt` show 0 violations, 0 unconnected items and 0 schematic-parity issues.
- [ ] All the files come from the same run. If you change the board, regenerate everything: Gerbers, drills, BOM check, placement.
- [ ] You know which revision you're ordering. The board's silkscreen title says IO-BOARD REV D.

## In the vendor's preview

- [ ] **Four copper layers in the right order:** top, In1 (GND plane), In2 (+24 V plane), bottom. In the bottom-left corner both inner planes have a separate island: the isolated ground and 3.3 V.
- [ ] **The outline** is a closed rectangle, 184.1 × 124.1 mm, with four mounting holes in the corners.
- [ ] **The isolation barrier** is intact: a 4.5 mm copper-free strip on every layer around the thermocouple section in the bottom-left corner. Only the two isolator chips cross it.
- [ ] **The holes** sit in the pads. If they are scattered or scaled, the drill units were misread.
- [ ] **Bare copper shows on every pad**, i.e. the solder mask has openings there.
- [ ] **The silkscreen reads correctly:** I1-I2 and V1-V2 along the top edge; TC1-TC2, OUT1-OUT8 and "24 VDC IN (10 A FUSE)" along the bottom; "IO-BOARD REV D" as the title.
- [ ] **The board options** match the spec card in [README.md](README.md), especially **1 oz inner copper**.

## Parts and substitutions

Don't let the assembler substitute these without reading the replacement's datasheet. Each
one was chosen for a specific reason:

| Part | Why it matters | Don't accept |
|---|---|---|
| NSI45030AZ (D101, D102, D121, D122) | the 30 mA limit is what protects every loop | another current, or an unrelated "equivalent" |
| 120 Ω 0.1 % shunt (R101, R102) | its tolerance is the 4-20 mA accuracy | 1 % or 5 % resistors |
| 15 kΩ and 4.99 kΩ 0.1 % dividers (R201, R202, R221, R222) | their ratio is the 0-10 V accuracy | 1 % or 5 % resistors |
| ADS1115IDGS (U501, U502) | 16-bit ADC | ADS1015, which is 12-bit with the same pinout |
| MAX31856MUD+ (U301, U302) | any thermocouple type, cold-junction compensation, fault detection | MAX31855 or MAX6675, which are different chips |
| ISOW7741DFMR (U601) | isolated 3.3 V supply and SPI isolation in one; its outputs default high | ISOW7741**F**, whose outputs default low |
| ISO6740DWR (U602) | four channels in the same direction, outputs default high | ISO6741 or ISO6742 (channels in the other direction), or the F version |
| 74AHCT541 (U701) | its TTL-level inputs read the Pico's 3.3 V logic at 5 V, and they have no clamp diode to the 5 V supply, so a Pico on USB alone can't back-power the unpowered 5 V rail | 74HC541, which may not see 3.3 V as high; 74HCT541, whose input clamps feed the unpowered 5 V rail |
| AOD4184A (Q401-Q408) | fully on with a 5 V gate drive | parts specified only at 10 V gate drive |
| MF-MSMF010-2 (F201, F202) | 100 mA hold current, rated for 60 V | a higher hold current, which weakens the sensor-supply protection |
| SMCJ28A (D1) | unidirectional, 28 V standoff | SMCJ28**CA** (bidirectional), or a lower voltage |
| R-78C5.0-1.0 (PS1) | runs from 24 V, same pinout as a 7805 | a regulator with an input range below 28 V |
| Phoenix MKDS terminal blocks (J1, J101-J408) | the 5.08 mm pitch and the body widths fit side by side | other bodies without checking they fit at 11 and 16 mm pitch |

Also:
- [ ] **Decide how the Pico is mounted** and tell the assembler: soldered flat by its castellated edges, or on 2 × 20-pin headers or sockets.
- [ ] **Read the parts overlay.** The bar of every diode and LED, the tab of every SOT-223 and DPAK, and pin 1 of every IC must land on its silkscreen mark. The current regulators' tab is the cathode.
- [ ] **Ask the assembler to confirm the terminal blocks fit.** The bodies sit 0.84 mm apart (2-pin input blocks) and 0.76 mm apart (3-pin blocks) by design.
- [ ] **Order a small first batch:** 2 to 5 boards.

## When the boards arrive: bring-up

Work through these steps in order on one board, and stop at the first surprise. You need a
multimeter and, ideally, a bench supply with a current limit. The PC commands use
[host/iob.py](../host/iob.py); see [firmware/README.md](../firmware/README.md) to install the firmware.

**1. Look before powering.**
- Look for solder bridges, especially on the 0.5 mm-pitch ADCs (U501, U502), the 0.65 mm-pitch thermocouple converters (U301, U302), the isolators (U601, U602) and the 74AHCT541 (U701).
- Check that every polarised part matches the silkscreen: C1, the diodes, the LEDs and the current regulators.
- Check that the fuse is in its holder.

**2. Check for shorts and for the barrier, unpowered.**
- Measure resistance from each rail to its ground: +24 V (at J1 or C1), +5 V (at C3) and +3.3 V (at C501) to GND, and the isolated 3.3 V across C609. None should read near 0 Ω. A reading that climbs slowly is the capacitors charging, which is fine.
- Measure from GND (the GND screw of 24V IN) to each pad of C609, which sits on the isolated side. Both should read open, in the megohms or more. A low reading means something bridges the barrier.

**3. Apply 24 V with a current limit, without USB.**
- Set the supply to 24 V with the current limit at about 150 mA. Connect nothing to the terminals.
- The current should settle well below the limit. The power LED (D3) and the isolated-supply LED (D601, marked ISO) should light.
- Measure +5 V at C3 (about 5.0 V), +3.3 V at C501 (about 3.3 V), and across C609 (about 3.3 V). Measure C609 across its own two pads, not to the board's GND.

**4. Connect USB and install the firmware.**
- Put MicroPython and the firmware on the Pico ([firmware/README.md](../firmware/README.md)).
- `python host/iob.py info` should list two ADCs (`adcs_found: [72, 73]`, which is 0x48 and 0x49) and no `errors`.

**5. Test each 4-20 mA input.**
- With nothing connected, every channel reads about 0 mA (`python host/iob.py read`).
- Briefly short one channel's **+** and **−** screws with a wire. It should read near the top of its range, roughly 28-30 mA. This proves the current limiter, shunt, filter and ADC for that channel.
- Then use a real transmitter, or a loop calibrator in "simulate transmitter" mode, and check the 4 mA and 20 mA points.

**6. Test each 0-10 V input.**
- Measure about 24 V between each terminal's **+24V** and **GND** screws.
- With nothing connected, the channel reads about 0 V.
- Apply a known voltage between **SIG** and **GND**: a calibrator, a bench supply at 5 V, or a fresh 9 V battery. Check the reading against your meter.

**7. Test each thermocouple input.**
- With nothing connected, each channel reports the fault `OPEN`.
- Connect a thermocouple, set its type (`python host/iob.py tctype K`, or `--ch 2` for one channel) and the mains filter (`mains 50` or `mains 60`). It should read room temperature, and the cold junction should read near the board's temperature.
- Warm the tip with your fingers and watch the reading rise.

**8. Test each output.**
- `python host/iob.py out 1 on`, then each output in turn. The output's LED should light even with no load: it is powered through the MOSFET.
- Then connect a real load and check it switches.
- `python host/iob.py enable off` must turn every output off. So must resetting the Pico.

**9. Raise the current limit and connect your real wiring.**

Note what you find, especially anything you had to fix. That list is the start of rev E.
