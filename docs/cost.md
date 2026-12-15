# What it costs to build

This is an estimate of the cost of finished, assembled boards when you order 10, 100 or 1000 at
once. It adds up three things: the parts, the bare circuit board and the assembly, all from
published prices, in US dollars. [`tools/cost.py`](../tools/cost.py) recomputes every table on
this page from [`prices.toml`](prices.toml) and the board files.

<!-- cost:summary -->
| Boards | Parts | Bare board | Assembly | **Per board** | Whole order |
|---|---:|---:|---:|---:|---:|
| 10 | $155 | $9 | $14 | **$178** | $1,780 |
| 100 | $132 | $7 | $5 | **$143** | $14,312 |
| 1,000 | $126 | $7 | $3 | **$136** | $135,719 |
<!-- /cost:summary -->

<!-- cost:inputs -->
Board: 236.1 × 150.1 mm (354 cm²), 4 layers. 282 parts on 37 BOM lines (32 surface-mount, 5 through-hole), with 778 surface-mount and 117 hand-soldered joints per board. Prices checked 2026-12-14.
<!-- /cost:inputs -->

These are estimates, not quotes. Catalog prices move, and at 1000 boards you would ask
distributors for quotes, which usually come in below catalog prices. Get real quotes before you
commit to a budget.

## What each column includes

- **Parts:** every BOM line, priced for the quantity bought (parts per board × boards) from distributor catalog listings. Each part's source is in [Part prices](#part-prices).
- **Bare board:** the 4-layer circuit board, estimated from JLCPCB's published 4-layer prices scaled by area, plus an allowance for the 1 oz inner copper and ENIG finish this board calls for. See [Bare board](#bare-board).
- **Assembly:** JLCPCB's published fees for its Standard assembly service: setup, stencil, feeders, fixtures, each machine-placed joint and each hand-soldered through-hole joint. See [Assembly](#assembly).

Not included:
- shipping, import duties and tariffs (US tariffs on boards made in China have changed often since 2025), and sales tax or VAT;
- the assembler's own parts prices and sourcing fees, which replace the catalog prices used here;
- spare parts the assembler asks for, and boards that fail;
- programming and testing: each Pico needs MicroPython and the firmware (a minute or two over USB), and each board a check on the bench;
- the enclosure, cables, sensors and the 24 V supply;
- engineering time.

**MacroFab and other US assemblers** don't publish their prices. MacroFab quotes when you upload
the files, and will likely cost more than this estimate. Upload
[`fab/io_board.XYRS`](../fab/io_board.XYRS) and compare.

## Where the money goes

Parts are most of the cost at every quantity. Here they are by function, per board:

<!-- cost:groups -->
| What it's for | 10 boards | 100 boards | 1,000 boards | Share at 100 |
|---|---:|---:|---:|---:|
| Thermocouple inputs, with the isolated supply and isolators | $80.82 | $70.74 | $68.34 | 54 % |
| 0-10 V inputs, with their ADCs | $21.93 | $18.79 | $18.10 | 14 % |
| Power entry, 5 V regulator, Pico, I²C pull-ups and Qwiic | $19.20 | $16.26 | $15.59 | 12 % |
| 4-20 mA inputs, with their ADCs | $20.08 | $16.05 | $14.71 | 12 % |
| 24 V outputs, with the gate buffer | $13.17 | $10.14 | $9.28 | 8 % |
| **All parts** | **$155.21** | **$131.96** | **$126.02** | 100 % |
<!-- /cost:groups -->

<!-- cost:top -->
The most expensive BOM lines, at 100 boards:

| Part | Per board | Cost per board | Share of parts |
|---|---:|---:|---:|
| MAX31856 `MAX31856MUD+T` | 8 | $54.95 | 42 % |
| TB 2P `1729128` | 24 | $14.16 | 11 % |
| ADS1115IDGS `ADS1115IDGSR` | 4 | $13.41 | 10 % |
| TB 3P `1729131` | 8 | $10.24 | 8 % |
| R-78C5.0-1.0 `R-78C5.0-1.0` | 1 | $9.12 | 7 % |
| ISOW7741 `ISOW7741DFMR` | 1 | $6.57 | 5 % |
<!-- /cost:top -->

### What each channel costs

The channel counts are set in [`board.toml`](../board.toml), so the script also prices the
design with one channel fewer of each kind. The difference is what each channel adds in parts,
per board:

<!-- cost:channels -->
| One more or one fewer | 10 boards | 100 boards | 1,000 boards |
|---|---:|---:|---:|
| thermocouple input | $7.64 | $7.24 | $7.45 |
| 4-20 mA input | $1.30 | $1.11 | $1.04 |
| 0-10 V input | $1.52 | $1.48 | $1.49 |
| 24 V output | $1.39 | $1.12 | $1.12 |
<!-- /cost:channels -->

These are for one channel more or less, starting from the current counts. Some parts come in
steps: the 5th and 9th current or voltage input each add an ADS1115, and the 2nd, 6th and 10th
thermocouples each add an ISO6740 isolator. The bare board and the assembly change too, because
the board grows or shrinks with the channels. A channel fewer also means buying fewer of its
parts, at a slightly higher price each, which is why a thermocouple channel adds less at 100
boards than at 1000.

## Getting the cost down

- **Build only the channels you need.** Set the counts in `board.toml` and rebuild; a thermocouple channel costs the most.
- **Buy the terminal blocks elsewhere, or use another make.** The 33 Phoenix Contact blocks are a large part of the parts cost. [LCSC](https://www.lcsc.com/product-detail/Pluggable-System-Terminal-Block_Phoenix-Contact_MKDSN1-5-3-5-08_Phoenix-Contact-MKDSN1-5-3-5-08_C91154.html) lists the same 3-pole block (1729131) at $0.50 each for 1,080 or more, against the $1.28 used here, and other makers' 5.08 mm screw terminals can cost less still. Check that a substitute fits the footprint and carries the current.
- **Replace the 5 V regulator module.** The RECOM R-78C costs about $9. A buck regulator built from discrete parts costs much less, but needs design and layout work.
- **Order more at once.** Setup, stencil, feeders and fixtures are charged per order, so their share of each board shrinks as the order grows.
- **Ask for quotes at volume.** At 1000 boards, distributor quotes and manufacturers' volume prices are usually lower than the catalog prices used here.

## Part prices

Every part, priced for the quantity bought at each order size. "Per board, at 100" is what that
line adds to each board when you order 100.

<!-- cost:parts -->
| Part | Per board | Each, at 10 | Each, at 100 | Each, at 1,000 | Per board, at 100 | Source |
|---|---:|---:|---:|---:|---:|---|
| MAX31856 `MAX31856MUD+T` | 8 | $7.64 | $6.87 | $6.81 | $54.95 | [Digi-Key](https://www.digikey.com/en/products/detail/maxim-integrated/MAX31856MUD-T/5050206) |
| TB 2P `1729128` | 24 | $0.72 | $0.59 | $0.59 | $14.16 | [Electric Automation Network (packs of 250)](https://www.electricautomationnetwork.com/en/phoenixcontact/pcb-terminal-block-phoenix-contact-mkdsn-15-2-508-1729128) |
| ADS1115IDGS `ADS1115IDGSR` | 4 | $4.22 | $3.35 | $3.06 | $13.41 | [Octopart (price at 1000)](https://octopart.com/part/texas-instruments/ADS1115IDGSR) |
| TB 3P `1729131` | 8 | $1.39 | $1.28 | $1.28 | $10.24 | [Electric Automation Network](https://www.electricautomationnetwork.com/en/phoenixcontact/pcb-terminal-block-phoenix-contact-mkdsn-15-3-508-1729131) |
| R-78C5.0-1.0 `R-78C5.0-1.0` | 1 | $11.16 | $9.12 | $9.12 | $9.12 | [Future Electronics](https://www.futureelectronics.com/p/electromechanical--power-supplies--dc-dc/r-78c5-0-1-0-recom-9008672) |
| ISOW7741 `ISOW7741DFMR` | 1 | $8.29 | $6.57 | $5.14 | $6.57 | [Digi-Key (1-25), Mouser (850, reel)](https://www.digikey.com/en/products/detail/texas-instruments/ISOW7741DFMR/15769146) |
| Raspberry Pi Pico `SC0915` | 1 | $4.00 | $4.00 | $4.00 | $4.00 | [Mouser](https://www.mouser.com/en/ProductDetail/Raspberry-Pi/SC0915?qs=T%2BzbugeAwjgnLi4azxXVFA%3D%3D) |
| NSI45030AZ `NSI45030AZT1G` | 16 | $0.27 | $0.22 | $0.18 | $3.45 | [OEMsTrade](https://www.oemstrade.com/search/NSI45030AZT1G) |
| ISO6740 `ISO6740DWR` | 2 | $1.88 | $1.63 | $1.48 | $3.27 | [Digi-Key, via electronicsdatasheets.com](https://www.electronicsdatasheets.com/parts/texas-instruments/ISO6740DWR) |
| AOD4184A `AOD4184A` | 8 | $0.46 | $0.36 | $0.31 | $2.87 | [Digi-Key](https://www.digikey.com/en/products/detail/alpha-omega-semiconductor-inc/AOD4184A/2353886) |
| 100mA PTC `MF-MSMF010-2` | 8 | $0.20 | $0.16 | $0.15 | $1.26 | [Mouser, via Findchips](https://findchips.com/search/MF-MSMF010-2) |
| Green `150060GS75000` | 10 | $0.16 | $0.12 | $0.12 | $1.24 | [Octopart (price at 1000)](https://octopart.com/part/wurth-elektronik/150060GS75000) |
| B340A `B340A-13-F` | 9 | $0.20 | $0.12 | $0.0870 | $1.11 | [TME, via Findchips (price range)](https://www.findchips.com/search/B340A-13-F) |
| 10A `0154010.DR` | 1 | $1.20 | $0.96 | $0.77 | $0.96 | [LCSC](https://www.lcsc.com/product-detail/C206921.html) |
| 120R 0.1% `RT1206BRD07120RL` | 8 | $0.14 | $0.11 | $0.0893 | $0.86 | [Future Electronics](https://www.futureelectronics.com/p/passives--resistors--fixed-resistors/rt1206brd07120rl-yageo-8109540) |
| 24V IN `1715721` | 1 | $0.99 | $0.79 | $0.59 | $0.79 | as 1729128: no US-dollar listing found; priced like the 1729128 from the same series |
| 74HCT541 `SN74HCT541DWR` | 1 | $0.55 | $0.44 | $0.35 | $0.44 | [Digi-Key (reel)](https://www.digikey.com/en/products/detail/texas-instruments/SN74HCT541DWR/562935) |
| 100nF `CL10B104KB8NNNC` | 35 | $0.0210 | $0.0119 | $0.0115 | $0.42 | [TME, via Findchips (price range)](https://www.findchips.com/search/CL10B104KB8NNNC) |
| BAT54S `BAT54S,215` | 16 | $0.0328 | $0.0250 | $0.0223 | $0.40 | [Digi-Key](https://www.digikey.com/en/products/detail/nexperia-usa-inc/BAT54S-215/763218) |
| 10uF 50V `GRM31CR61H106KA12L` | 1 | $0.55 | $0.40 | $0.29 | $0.40 | [Bristol Electronics, via Findchips (price range)](https://www.findchips.com/search/GRM31CR61H106KA12L) |
| 47uF 10V `GRM31CR61A476ME15L` | 2 | $0.17 | $0.13 | $0.11 | $0.26 | [Digi-Key](https://www.digikey.com/en/products/detail/GRM31CR61A476ME15L/490-5528-1-ND/2334924) |
| Qwiic `SM04B-SRSS-TB(LF)(SN)` | 1 | $0.34 | $0.26 | $0.20 | $0.26 | [TME, via Findchips (price range)](https://www.findchips.com/search/SM04B-SRSS-TB%28LF%29%28SN%29) |
| 100uF 50V `EEE-FK1H101P` | 1 | $0.29 | $0.23 | $0.20 | $0.23 | [Future Electronics](https://www.futureelectronics.com/p/passives--capacitors--aluminum-electrolytic-capacitors/eee-fk1h101p-panasonic-industry-5028617) |
| 10nF `CL10B103KB8NNNC` | 32 | $0.0096 | $0.0063 | $0.0061 | $0.20 | [TME, via Findchips (price range)](https://www.findchips.com/search/CL10B103KB8NNNC) |
| SMCJ28A `SMCJ28A` | 1 | $0.19 | $0.17 | $0.15 | $0.17 | [TME, via Findchips (price range)](https://www.findchips.com/search/SMCJ28A) |
| 15k 0.1% `RT0603BRD0715KL` | 8 | $0.0213 | $0.0171 | $0.0151 | $0.14 | [LCSC](https://lcsc.com/product-detail/Chip-Resistor-Surface-Mount_YAGEO-RT0603BRD0715KL_C326733.html) |
| 4.99k 0.1% `RT0603BRD074K99L` | 8 | $0.0213 | $0.0171 | $0.0151 | $0.14 | as RT0603BRD0715KL: same series and size as the 15k |
| 330R@100MHz `BLM15EX331SN1D` | 2 | $0.0967 | $0.0666 | $0.0459 | $0.13 | as GRM188R71E105KA12D: no listing found; priced like a small Murata capacitor |
| 1uF `GRM188R71E105KA12D` | 2 | $0.0967 | $0.0666 | $0.0459 | $0.13 | [TME, via Findchips (price range)](https://www.findchips.com/search/GRM188R71E105KA12D) |
| 10uF 25V `GRM21BR61E106KA73L` | 2 | $0.0767 | $0.0610 | $0.0519 | $0.12 | [Digi-Key (Mexico store, US dollars)](https://punchouttest.digikey.com.mx/en/products/detail/murata-electronics/GRM21BR61E106KA73L/2334919) |
| 1k `RC0603FR-071KL` | 17 | $0.0089 | $0.0033 | $0.0021 | $0.06 | as RC0603FR-0710KL: same series, other value |
| 10k `RC0603FR-0710KL` | 14 | $0.0097 | $0.0036 | $0.0021 | $0.05 | [TME, via Findchips (price range)](https://www.findchips.com/search/RC0603FR-0710KL) |
| 10k `RC0805FR-0710KL` | 9 | $0.0117 | $0.0044 | $0.0021 | $0.04 | as RC0603FR-0710KL: no listing found; priced like the 0603 size |
| 100k `RC0603FR-07100KL` | 8 | $0.0123 | $0.0046 | $0.0021 | $0.04 | as RC0603FR-0710KL: same series, other value |
| 100R `RC0603FR-07100RL` | 8 | $0.0123 | $0.0046 | $0.0021 | $0.04 | as RC0603FR-0710KL: same series, other value |
| 10nF `GRM155R71H103KA88D` | 2 | $0.0158 | $0.0105 | $0.0069 | $0.02 | as CL10B103KB8NNNC: no listing found; priced like the 0603 10 nF |
| 4.7k `RC0603FR-074K7L` | 2 | $0.0222 | $0.0083 | $0.0031 | $0.02 | as RC0603FR-0710KL: same series, other value |
<!-- /cost:parts -->

How a price is read from a listing (the rules are also in [`prices.toml`](prices.toml)):
- at or above the largest quantity break the listing shows, that break's price;
- between two breaks, a smooth curve between them (a straight line on log-log axes), standing in for the breaks the listing didn't show;
- below the smallest break, that price raised by about 26 % for every factor of ten fewer parts. The IC price tables found rise 10-35 % per factor of ten.

Where a listing gave only a price range, the range is taken to run from 1 part to a full reel.
A few parts had no usable listing and are priced like a similar part, as their Source says. The
sources are a mix of distributors, so any one assembler's prices will differ line by line.

## Bare board

<!-- cost:pcb -->
|  | 10 boards | 100 boards | 1,000 boards |
|---|---:|---:|---:|
| Area ordered | 0.35 m² | 3.54 m² | 35.44 m² |
| JLCPCB 4-layer price per m² | $198 | $149 | $149 |
| Plus 25 % for 1 oz inner copper and ENIG | $1.75 | $1.32 | $1.32 |
| **Bare board, per board** | **$8.77** | **$6.60** | **$6.60** |
<!-- /cost:pcb -->

The basis is JLCPCB's price for 4-layer, 100 × 100 mm, 1.6 mm boards with HASL finish, as listed
by [pcbtools.eu](https://pcbtools.eu/pcb-price-comparison) on 3 December 2026: $62.20 for 30
boards and $149.00 for 100. Per square metre of boards ordered, that is $207 and $149. Prices are
interpolated between those two points and held at $149 per m² above 1 m², which overstates the
cost of large orders. PCBWay's prices in the same comparison are 1.7 to 2.3 times JLCPCB's.

The [spec card](../manufacturing/README.md#this-boards-spec-card) asks for 1 oz inner copper
and prefers ENIG. JLCPCB doesn't publish those surcharges, so a 25 % allowance stands in for
them. That allowance is an assumption, not a price.

## Assembly

<!-- cost:assembly -->
| Per board | 10 boards | 100 boards | 1,000 boards |
|---|---:|---:|---:|
| Setup, stencil and placement check ($34.22 per order) | $3.42 | $0.34 | $0.03 |
| Feeder loading (32 surface-mount part types × $1.53, per order) | $4.90 | $0.49 | $0.05 |
| Fixtures ($16.42, $41.04, $164.18 per order) | $1.64 | $0.41 | $0.16 |
| Hand-soldering labour ($3.58 per order) | $0.36 | $0.04 | $0.00 |
| Surface-mount joints (778 per board, at $0.0016, $0.0013, $0.0012 each) | $1.24 | $1.01 | $0.93 |
| Hand-soldered joints (117 per board, at $0.0164, $0.0150, $0.0120 each) | $1.92 | $1.75 | $1.40 |
| Packing | $0.51 | $0.51 | $0.51 |
| **Assembly, per board** | **$13.99** | **$4.56** | **$3.10** |
<!-- /cost:assembly -->

The fees are from JLCPCB's [assembly price page](https://jlcpcb.com/help/article/pcb-assembly-price)
(updated 22 October 2026), for its Standard service with all parts on one side. The through-hole
parts (the terminal blocks, the regulator and the Pico) are soldered by hand and charged per
joint. The page doesn't say when fixtures are charged, so they are included. Two fees are left
out:
- the handling fee, which applies only when JLCPCB's cheaper Economic service could also build the order;
- "pre-reflow soldering", which the page lists but doesn't explain.

JLCPCB buys most parts from its own LCSC stock and charges extra to source the rest; that isn't
modelled here.

## Updating the estimate

Prices change. To refresh them:
1. Edit [`prices.toml`](prices.toml): each part's price breaks and source, and the board and assembly fee models.
2. Run `python3 tools/cost.py` (Python 3.11 or later; nothing else is needed).

It rewrites the tables on this page and the summary in the README. If you change the channel
counts in `board.toml`, run `tools/build.sh` first. The script checks that the board files match
`board.toml`, and stops if they don't.

## Sources

- Parts: the Source column in [Part prices](#part-prices), checked 14 December 2026.
- Bare boards: [pcbtools.eu PCB price comparison](https://pcbtools.eu/pcb-price-comparison), checked 3 December 2026.
- Assembly: [JLCPCB PCB assembly price](https://jlcpcb.com/help/article/pcb-assembly-price), updated 22 October 2026.
