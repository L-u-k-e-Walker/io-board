# 16x 4-20 mA In / 8x 24 V Out I/O Board - rev A (UNROUTED)

Status: schematic complete, parts placed, BOM + placement final. Traces are NOT routed yet.
Ground (In1) and +24 V (In2) are filled inner planes. Board 196 x 132 mm, 4 layers, 1.6 mm, 1 oz.

## For a MacroFab quote
Upload fab/io_board_BOM.csv, fab/io_board.XYRS (mils, bottom-left origin) and fab/gerbers/*.
Board size, layer count, part count and SMT/THT split are final, so the quote holds once routing is done.
Do NOT order boards from these Gerbers: the copper is not routed.

## Spec
- 16 loop-powered 4-20 mA inputs: 24 V -> 30 mA CCR -> LOOP+ ... SIG- -> 30 mA CCR -> 120R 0.1% shunt -> GND
  4x ADS1115 (0x48-0x4B), 0.48-2.40 V, ~1 uA/LSB. Shorted/miswired loops are held to ~30 mA.
- 8 low-side 24 V outputs, 2 A each / 8 A total, AOD4184A + flyback diode + LED, 74HCT541 5 V gate drive.
- Raspberry Pi Pico over USB to a PC. GP4/5 I2C, GP6-13 OUT1-8, GP14 OE_N (low = outputs enabled), GP15 status LED, GP16-19 ADC ALERT.
- 24 V in: 10 A fuse, SMCJ28A TVS (reverse polarity blows fuse), RECOM R-78C5.0-1.0 for 5 V.

## Check before ordering
- NSI45030AZT1G SOT-223 pinout assumed pin1 = anode, pin2/tab = cathode (onsemi SOT-223 style 2). Confirm in the datasheet.
- Terminal footprint is MKDS 1,5; MKDSN 1729128 has the same pitch and pin size. Confirm the body outline.
- Confirm stock on MacroFab for each MPN.
