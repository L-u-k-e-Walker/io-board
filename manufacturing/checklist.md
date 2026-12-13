# Checklists: before you order, and when the boards arrive

## Before you upload

- [ ] The design checks pass. For this board, `tools/fab_outputs.py` runs DRC and stops if anything fails; `fab/io_board_drc.rpt` shows 0 violations, 0 unconnected items and 0 schematic-parity issues.
- [ ] All the files come from the same run. If you change the board, regenerate everything: Gerbers, drills, BOM check, placement.
- [ ] You know which revision you're ordering. The board's silkscreen and title block say rev A.

## In the vendor's preview

- [ ] **Four copper layers in the right order:** top, In1 (solid GND), In2 (+24 V plane), bottom.
- [ ] **The outline** is a closed rectangle, 196.1 × 132.1 mm, with four mounting holes in the corners.
- [ ] **The holes** sit in the pads. If they are scattered or scaled, the drill units were misread.
- [ ] **Bare copper shows on every pad**, i.e. the solder mask has openings there.
- [ ] **The silkscreen reads correctly:** CH1-CH16 along the top edge; OUT1-OUT8 and "24 VDC IN (10 A FUSE)" along the bottom; "rev A" in the title line.
- [ ] **The board options** match the spec card in [README.md](README.md), especially **1 oz inner copper**.

## Parts and substitutions

Don't let the assembler substitute these without reading the replacement's datasheet. Each
one was chosen for a specific reason:

| Part | Why it matters | Don't accept |
|---|---|---|
| NSI45030AZ (D101-D136) | the 30 mA limit is what protects every loop | another current, or an unrelated "equivalent" |
| 120 Ω 0.1 % shunt (R101-R116) | its tolerance is the measurement accuracy | 1 % or 5 % resistors |
| ADS1115IDGS (U3-U6) | 16-bit ADC | ADS1015, which is 12-bit with the same pinout |
| 74HCT541 (U7) | HCT inputs read the Pico's 3.3 V logic correctly at 5 V | 74HC541, which may not see 3.3 V as high |
| AOD4184A (Q1-Q8) | fully on with a 5 V gate drive | parts specified only at 10 V gate drive |
| SMCJ28A (D1) | unidirectional, 28 V standoff | SMCJ28**CA** (bidirectional), or a lower voltage |
| R-78C5.0-1.0 (U1) | runs from 24 V, same pinout as a 7805 | a regulator with an input range below 28 V |
| Phoenix MKDS terminal blocks (J1-J25) | the 5.08 mm pitch and 10.16 mm bodies fit side by side | other bodies without checking they fit at 11 mm pitch |

Also:
- [ ] **Decide how the Pico is mounted** and tell the assembler: soldered flat by its castellated edges, or on 2 × 20-pin headers or sockets.
- [ ] **Read the parts overlay.** The bar of every diode and LED, the tab of every SOT-223 and DPAK, and pin 1 of every IC must land on its silkscreen mark. The current regulators' tab is the cathode.
- [ ] **Ask the assembler to confirm the terminal blocks fit.** Their bodies sit 0.84 mm apart by design.
- [ ] **Order a small first batch:** 2 to 5 boards.

## When the boards arrive: bring-up

Work through these steps in order on one board, and stop at the first surprise. You need a
multimeter and, ideally, a bench supply with a current limit.

**1. Look before powering.**
- Look for solder bridges, especially on the 0.5 mm-pitch ADCs (U3-U6) and the 74HCT541.
- Check that every polarised part matches the silkscreen: C1, the diodes, the LEDs and the current regulators.
- Check that the fuse is in its holder.

**2. Check for shorts, unpowered.** Measure resistance from each rail to GND: +24 V (at J1 or C1), +5 V (at C3) and +3.3 V (at C4).
- None should read near 0 Ω.
- A reading that climbs slowly is the capacitors charging, which is fine.

**3. Apply 24 V with a current limit, without USB.**
- Set the supply to 24 V with the current limit at about 100 mA. Connect nothing to the terminals.
- The current should settle well below the limit, and the power LED (D3) should light.
- Measure +5 V at C3 (about 5.0 V) and +3.3 V at C4 (about 3.3 V).

**4. Connect USB and talk to the ADCs.**
- Flash MicroPython (or your firmware) onto the Pico.
- An I²C scan on GP4/GP5 should find exactly `0x48 0x49 0x4a 0x4b`.

**5. Test each input.**
- With nothing connected, every channel reads about 0 mA.
- Briefly short one channel's **+** and **−** screws with a wire. It should read near the top of its range, roughly 28-30 mA. This proves the current limiter, shunt, filter and ADC for that channel.
- Then use a real transmitter, or a loop calibrator in "simulate transmitter" mode, and check the 4 mA and 20 mA points.

**6. Test each output.**
- Drive GP14 low to enable the outputs, then set each output pin high in turn.
- The output's LED should light even with no load: it is powered through the MOSFET.
- Then connect a real load and check it switches.
- With GP14 high, or the Pico in reset, every output must stay off.

**7. Raise the current limit and connect your real wiring.**

Note what you find, especially anything you had to fix. That list is the start of rev B.
