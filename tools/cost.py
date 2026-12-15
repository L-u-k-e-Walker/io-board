#!/usr/bin/env python3
"""Bulk price estimate: parts, bare board and assembly per board, at 10, 100 and 1000 boards.

Run:  python3 tools/cost.py          (Python 3.11+, standard library only; KiCad not needed)

Reads
  board.toml, tools/design.py       the parts, and what each one is for (current input, ...)
  fab/io_board_BOM.csv              must match the model, which shows fab/ is up to date
  io_board.kicad_pcb                solder joints per board: surface-mount and through-hole pads
  fab/gerbers/io_board-job.gbrjob   board size
  docs/prices.toml                  part prices, and the bare-board and assembly fee models
Writes the tables between <!-- cost:NAME --> and <!-- /cost:NAME --> markers in docs/cost.md
and README.md, and prints the summary. After editing docs/prices.toml, run it again.
"""
import collections
import csv
import json
import math
import pathlib
import re
import sys
import tomllib

TOOLS = pathlib.Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import design as D  # noqa: E402

BOM = ROOT / "fab" / "io_board_BOM.csv"
BOARD = ROOT / "io_board.kicad_pcb"
JOB = ROOT / "fab" / "gerbers" / "io_board-job.gbrjob"
PRICES = ROOT / "docs" / "prices.toml"
DOC = ROOT / "docs" / "cost.md"
README = ROOT / "README.md"

GROUPS = {
    "tc": "Thermocouple inputs, with the isolated supply and isolators",
    "cur": "4-20 mA inputs, with their ADCs",
    "volt": "0-10 V inputs, with their ADCs",
    "out": "24 V outputs, with the gate buffer",
    "base": "Power entry, 5 V regulator, Pico, I²C pull-ups and Qwiic",
}
CHANNELS = (("tc", "n_tc", "thermocouple input"), ("cur", "n_cur", "4-20 mA input"),
            ("volt", "n_volt", "0-10 V input"), ("out", "n_out", "24 V output"))


# ------------------------------------------------------------------ price models
def price_at(breaks, q, below_exponent):
    """Unit price for quantity q from [[quantity, price], ...]; the rules are in docs/prices.toml."""
    pts = sorted((float(a), float(b)) for a, b in breaks)
    if q >= pts[-1][0]:
        return pts[-1][1]
    if q < pts[0][0]:
        return pts[0][1] * (pts[0][0] / q) ** below_exponent
    for (q1, p1), (q2, p2) in zip(pts, pts[1:]):
        if q < q2:
            return p1 * (p2 / p1) ** (math.log(q / q1) / math.log(q2 / q1))


def tier(table, total):
    """The price of the tier [[from, price], ...] that an order total falls in."""
    return [price for start, price in sorted(table) if start <= total][-1]


class Prices:
    def __init__(self, path):
        self.data = tomllib.loads(path.read_text())
        self.parts = self.data["parts"]

    def entry(self, mpn):
        """(MPN whose breaks are used, its entry), following same_as."""
        chain = [mpn]
        while True:
            if chain[-1] not in self.parts:
                sys.exit(f"docs/prices.toml: no price for {' -> '.join(chain)}")
            e = self.parts[chain[-1]]
            if "same_as" not in e:
                return chain[-1], e
            if e["same_as"] in chain:
                sys.exit(f"docs/prices.toml: same_as loop {' -> '.join(chain + [e['same_as']])}")
            chain.append(e["same_as"])

    def unit(self, mpn, q):
        return price_at(self.entry(mpn)[1]["breaks"], q, self.data["below_exponent"])


# ------------------------------------------------------------------ the board
def board_joints(path):
    """Per reference: (surface-mount pads, through-hole pads). Board-only footprints (mounting
    holes, fiducials) carry no parts and are left out."""
    fps, cur = [], None
    for line in path.read_text().splitlines():
        if line.startswith("\t(footprint "):
            cur = {"ref": None, "board_only": False, "smd": 0, "thru_hole": 0}
            fps.append(cur)
        elif line.startswith("\t("):
            cur = None                                  # a top-level item that isn't a footprint
        elif cur is not None:
            if line.startswith("\t\t(attr "):
                cur["board_only"] = "board_only" in line
            elif line.startswith('\t\t(property "Reference" '):
                cur["ref"] = line.split('"')[3]
            elif line.startswith("\t\t(pad "):
                kind = line.split()[2]                  # (pad "1" smd roundrect ...
                if kind in ("smd", "thru_hole"):
                    cur[kind] += 1
    return {f["ref"]: (f["smd"], f["thru_hole"]) for f in fps if not f["board_only"]}


def check_fresh(d, joints):
    """The board and fab/ must come from the current board.toml."""
    want = {(mpn, len(refs)) for refs, _, _, mpn, _, _ in D.bom_rows(d)}
    with BOM.open(newline="") as f:
        have = {(r["MPN"], int(r["Quantity"])) for r in csv.DictReader(f)}
    if want != have or {p.ref for p in d.parts} != set(joints):
        sys.exit("board.toml doesn't match io_board.kicad_pcb and fab/: run tools/build.sh first")


def group(d, p):
    if p.block in ("tc", "iso"):
        return "tc"
    if p.block == "adc":
        return d.adcs[p.ch - 1]["kind"] if p.ch else "base"
    if p.block in ("cur", "volt"):
        return p.block
    if p.block in ("out", "buf"):
        return "out"
    return "base"


# ------------------------------------------------------------------ costing
def parts_cost(d, prices, n):
    """At n boards: ({MPN: parts per board}, {MPN: unit price}, {group: cost per board})."""
    qty = collections.Counter(p.mpn for p in d.parts)
    unit = {m: prices.unit(m, q * n) for m, q in qty.items()}
    by_group = collections.Counter()
    for p in d.parts:
        by_group[group(d, p)] += unit[p.mpn]
    return qty, unit, by_group


def channel_step(d, prices, n):
    """Parts cost per board that one channel of each kind adds, at the current counts."""
    total = sum(parts_cost(d, prices, n)[2].values())
    counts = {attr: getattr(d, attr) for _, attr, _ in CHANNELS}
    step = {}
    for key, attr, _ in CHANNELS:
        if counts[attr] >= 1:
            fewer = D.build(**{**counts, attr: counts[attr] - 1})
            step[key] = total - sum(parts_cost(fewer, prices, n)[2].values())
    return step


def bare_board(pcb, area_m2, n):
    """(price per m2, price per board) for n boards."""
    per_m2 = price_at(pcb["per_m2"], area_m2 * n, pcb["below_exponent"])
    return per_m2, area_m2 * per_m2 * (1 + pcb["options_allowance"])


def assembly_fees(a, n, smt, tht, smt_lines, area_cm2):
    """Assembly fees per board for n boards, {fee: cost per board}."""
    fees = {"fixed": (a["setup"] + a["stencil"] + a["confirm_placement"]) / n,
            "feeders": a["feeder_per_unique_part"] * smt_lines / n,
            "fixtures": tier(a["fixture"], n) / n}
    if tht:
        fees["hand"] = a["hand_solder_labor"] / n
    if area_cm2 > a["large_size_cm2"]:
        fees["large"] = a["large_size_fee"] / n
    fees["smt"] = smt * tier(a["smt_joint"], smt * n)
    fees["tht"] = tht * tier(a["tht_joint"], tht * n)
    fees["packing"] = a["packing_base"] + a["packing_per_cm2"] * area_cm2
    return fees


# ------------------------------------------------------------------ output
def usd(x, places=0):
    return f"${x:,.{places}f}"


def unit_usd(x):
    return f"${x:.4f}" if x < 0.1 else f"${x:.2f}"


def table(header, rows, align=None):
    align = align or ["---"] + ["---:"] * (len(header) - 1)
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(align) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def fill(path, blocks):
    text = path.read_text()
    for name, body in blocks.items():
        pat = re.compile(rf"(<!-- cost:{name} -->\n).*?(<!-- /cost:{name} -->)", re.S)
        if not pat.search(text):
            sys.exit(f"{path.relative_to(ROOT)}: missing <!-- cost:{name} --> ... <!-- /cost:{name} -->")
        text = pat.sub(lambda m: m.group(1) + body.rstrip("\n") + "\n" + m.group(2), text, count=1)
    path.write_text(text)


def main():
    d = D.build()
    prices = Prices(PRICES)
    joints = board_joints(BOARD)
    check_fresh(d, joints)
    spec = json.loads(JOB.read_text())["GeneralSpecs"]
    w, h, layers = spec["Size"]["X"], spec["Size"]["Y"], spec["LayerNumber"]
    area_cm2, area_m2 = w * h / 100, w * h / 1e6
    smt = sum(joints[p.ref][0] for p in d.parts)
    tht = sum(joints[p.ref][1] for p in d.parts)
    mpns = {p.mpn for p in d.parts}
    tht_mpns = {p.mpn for p in d.parts if joints[p.ref][1]}
    smt_lines = len(mpns - tht_mpns)
    ns = prices.data["quantities"]
    ref = prices.data["reference"]
    if ref not in ns:
        sys.exit("docs/prices.toml: reference must be one of the quantities")
    pcb, asm = prices.data["pcb"], prices.data["assembly"]

    # For n boards wanted: `built` boards are assembled and `made` bare boards are made, which is
    # more than n when the order is below the assembler's minimums. Parts and assembly are per
    # board built, the bare board per board made; `order` is the whole order and `total` is that
    # order divided by the n boards wanted.
    res = {}
    for n in ns:
        built = max(n, asm.get("min_order", 1))
        made = max(built, pcb.get("min_order", 1))
        qty, unit, by_group = parts_cost(d, prices, built)
        per_m2, board = bare_board(pcb, area_m2, made)
        fees = assembly_fees(asm, built, smt, tht, smt_lines, area_cm2)
        parts = sum(by_group.values())
        assembly = sum(fees.values())
        order = (parts + assembly) * built + board * made
        res[n] = dict(built=built, made=made, qty=qty, unit=unit, by_group=by_group, per_m2=per_m2,
                      board=board, fees=fees, parts=parts, assembly=assembly, order=order,
                      total=order / n, step=channel_step(d, prices, built))

    def boards(k):
        return f"{k:,} board" + ("" if k == 1 else "s")

    def col(n, bare=False):
        """Column heading for n boards wanted, saying so when the minimum order builds more."""
        k, word = (res[n]["made"], "made") if bare else (res[n]["built"], "built")
        return boards(n) + (f" ({k} {word})" if k != n else "")

    small = [n for n in ns if res[n]["built"] > n or res[n]["made"] > n]
    blocks = {}
    blocks["summary"] = table(
        ["Boards", "Parts", "Bare board", "Assembly", "**Per board**", "Whole order"],
        [[f"{n:,}" + ("¹" if n in small else ""), usd(r["parts"] * r["built"] / n),
          usd(r["board"] * r["made"] / n), usd(r["assembly"] * r["built"] / n),
          f"**{usd(r['total'])}**", usd(r["order"])] for n, r in res.items()])
    for n in small:
        r = res[n]
        more = [f"{r['built'] - n} more assembled board" + ("s" if r["built"] - n > 1 else "")
                if r["built"] > n else "",
                f"{r['made'] - r['built']} bare board" + ("s" if r["made"] - r["built"] > 1 else "")
                if r["made"] > r["built"] else ""]
        blocks["summary"] += (
            f"\n¹ JLCPCB's smallest order is {r['made']} boards with {r['built']} of them assembled, so "
            f"{boards(n)} {'costs' if n == 1 else 'cost'} that whole order, and you also get "
            f"{' and '.join(m for m in more if m)}.\n")

    blocks["inputs"] = (
        f"Board: {w:g} × {h:g} mm ({area_cm2:.0f} cm²), {layers} layers. {len(d.parts)} parts on "
        f"{len(mpns)} BOM lines ({smt_lines} surface-mount, {len(tht_mpns)} through-hole), with "
        f"{smt} surface-mount and {tht} hand-soldered joints per board. Prices checked "
        f"{prices.data['checked']}.\n")

    base = GROUPS["base"] if d.qwiic else GROUPS["base"].replace(", I²C pull-ups and Qwiic", " and I²C pull-ups")
    blocks["groups"] = table(
        ["What it's for"] + [col(n) for n in ns] + [f"Share at {ref:,}"],
        [[base if g == "base" else GROUPS[g]]
         + [usd(res[n]["by_group"][g], 2) for n in ns]
         + [f"{100 * res[ref]['by_group'][g] / res[ref]['parts']:.0f} %"]
         for g in sorted(GROUPS, key=lambda g: (-res[ref]["by_group"][g], g)) if res[ref]["by_group"][g]]
        + [["**All parts**"] + [f"**{usd(res[n]['parts'], 2)}**" for n in ns] + ["100 %"]])

    blocks["channels"] = table(
        ["One more or one fewer"] + [col(n) for n in ns],
        [[label] + [usd(res[n]["step"][key], 2) for n in ns]
         for key, attr, label in CHANNELS if key in res[ref]["step"]])

    def line_cost(n, m):
        return res[n]["qty"][m] * res[n]["unit"][m]
    by_cost = sorted(mpns, key=lambda m: (-line_cost(ref, m), m))       # MPN breaks ties
    value = {p.mpn: p.value for p in d.parts}
    blocks["top"] = f"The most expensive BOM lines, at {ref:,} boards:\n\n" + table(
        ["Part", "Per board", "Cost per board", "Share of parts"],
        [[f"{value[m]} `{m}`", res[ref]["qty"][m], usd(line_cost(ref, m), 2),
          f"{100 * line_cost(ref, m) / res[ref]['parts']:.0f} %"] for m in by_cost[:6]])

    rows = []
    for m in by_cost:
        used, e = prices.entry(m)
        src = f"[{e['source']}]({e['url']})"
        if used != m:
            src = f"as {used}: {prices.parts[m]['note']}"
        rows.append([f"{value[m]} `{m}`", res[ref]["qty"][m]]
                    + [unit_usd(res[n]["unit"][m]) for n in ns]
                    + [usd(line_cost(ref, m), 2), src])
    blocks["parts"] = table(
        ["Part", "Per board"]
        + [f"Each, at {n:,}" + (f" ({res[n]['built']} built)" if res[n]["built"] != n else "") for n in ns]
        + [f"Per board, at {ref:,}", "Source"],
        rows, ["---", "---:"] + ["---:"] * len(ns) + ["---:", "---"])

    blocks["pcb"] = table(
        [""] + [col(n, bare=True) for n in ns],
        [["Area ordered"] + [f"{area_m2 * res[n]['made']:.2f} m²" for n in ns],
         ["JLCPCB 4-layer price per m²"] + [usd(res[n]["per_m2"]) for n in ns],
         [f"Plus {100 * pcb['options_allowance']:.0f} % for 1 oz inner copper and ENIG"]
         + [usd(res[n]["board"] - res[n]["board"] / (1 + pcb["options_allowance"]), 2) for n in ns],
         ["**Bare board, per board made**"] + [f"**{usd(res[n]['board'], 2)}**" for n in ns]])

    def rates(key, joints):
        return ", ".join(f"${tier(asm[key], joints * res[n]['built']):.4f}" for n in ns)
    labels = {
        "fixed": f"Setup, stencil and placement check "
                 f"(${asm['setup'] + asm['stencil'] + asm['confirm_placement']:.2f} per order)",
        "feeders": f"Feeder loading ({smt_lines} surface-mount part types × "
                   f"${asm['feeder_per_unique_part']:.2f}, per order)",
        "fixtures": "Fixtures (" + ", ".join(usd(tier(asm["fixture"], res[n]["built"]), 2) for n in ns)
                    + " per order)",
        "hand": f"Hand-soldering labour (${asm['hand_solder_labor']:.2f} per order)",
        "large": f"Large-board surcharge (${asm['large_size_fee']:.2f} per order)",
        "smt": f"Surface-mount joints ({smt} per board, at {rates('smt_joint', smt)} each)",
        "tht": f"Hand-soldered joints ({tht} per board, at {rates('tht_joint', tht)} each)",
        "packing": "Packing",
    }
    blocks["assembly"] = table(
        ["Per board built"] + [col(n) for n in ns],
        [[labels[k]] + [usd(res[n]["fees"][k], 2) for n in ns] for k in labels if k in res[ns[0]]["fees"]]
        + [["**Assembly, per board built**"] + [f"**{usd(res[n]['assembly'], 2)}**" for n in ns]])

    fill(DOC, blocks)
    fill(README, {"summary": blocks["summary"]})
    print(f"{w:g} x {h:g} mm, {len(d.parts)} parts, {smt} SMT + {tht} THT joints")
    for n, r in res.items():
        print(f"{n:>5} boards ({r['built']} built, {r['made']} made): parts {usd(r['parts'], 2):>8}  "
              f"board {usd(r['board'], 2):>7}  assembly {usd(r['assembly'], 2):>7} per board built  "
              f"-> {usd(r['total'], 2):>9} per board wanted, {usd(r['order']):>9} the order")
    print(f"wrote {DOC.relative_to(ROOT)} and the README table")


if __name__ == "__main__":
    main()
