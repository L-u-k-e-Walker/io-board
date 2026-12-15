"""Write io_board.kicad_sch (rev B) from the design model, then check it with KiCad.

Run:  python3 tools/gen_schematic.py          (any Python 3.11+; needs kicad-cli for the checks)

The schematic is one sheet wired with local labels: every connected pin carries a label with its
net name, unused pins get a no-connect flag, and nets that only passive parts drive get a
PWR_FLAG. Parts are grouped into titled sections, one column per channel.

Symbols are copied from KiCad 10's libraries (and the project library IOB.kicad_sym), with
derived symbols flattened the way eeschema embeds them, so ERC finds no library mismatches.

After writing, the script
  1. exports KiCad's netlist and checks every pin of every part against the model
     (same net for every pin; no-connect pins unconnected), and
  2. runs ERC and prints the result (fab/io_board_erc.rpt).
UUIDs are derived from the reference designators, so regenerating gives an identical file.
"""
import copy
import datetime
import json
import math
import pathlib
import subprocess
import sys
import tempfile
import uuid

import design as D
import sexpr as S
from sexpr import Str

ROOT = D.ROOT
SCH = ROOT / "io_board.kicad_sch"
SYSLIB = pathlib.Path("/usr/share/kicad/symbols")
NS = uuid.UUID("6b1f1f0e-3c1a-4b8e-9a51-2f0c6d1e7b42")
G = 1.27                      # schematic grid
FONT = 1.27
CHAR_W = 1.1                  # label text width per character (mm, generous)
COL_GAP = 6.35
ROW_GAP = 3.81
SECTION_GAP = 15.24
MARGIN = 25.4


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(map(str, parts))))


def snap(v):
    return round(round(v / G) * G, 4)


# ----------------------------------------------------------------------------- symbols
class Library:
    def __init__(self):
        self.files = {}
        self.cache = {}

    def _symbols(self, lib):
        path = ROOT / "IOB.kicad_sym" if lib == "IOB" else SYSLIB / f"{lib}.kicad_sym"
        if path not in self.files:
            tree = S.parse(path.read_text())[0]
            self.files[path] = {c[1]: c for c in S.find_all(tree, "symbol")}
        return self.files[path]

    def _flat(self, syms, name):
        node = copy.deepcopy(syms[name])
        ext = S.find(node, "extends")
        if not ext:
            return node
        base, pname = self._flat(syms, ext[1]), ext[1]
        props = S.find_all(node, "property")
        names = {p[1] for p in props}
        # 'ki_locked' is the parent's units-locked flag, not a field: the derived symbol keeps it
        props += [p for p in S.find_all(base, "property") if p[1] == "ki_locked" and p[1] not in names]
        out, done = [base[0], Str(name)], False
        for c in base[2:]:
            if isinstance(c, list) and c[0] == "property":
                if not done:
                    out.extend(props)
                    done = True
                continue
            if isinstance(c, list) and c[0] == "symbol" and c[1].startswith(pname + "_"):
                c = [c[0], Str(name + c[1][len(pname):])] + c[2:]
            out.append(c)
        return out

    def get(self, lib_id):
        """(embedded symbol node named 'Lib:Name', pin list, body box)."""
        if lib_id not in self.cache:
            lib, name = lib_id.split(":")
            node = self._flat(self._symbols(lib), name)
            node[1] = Str(lib_id)
            self.cache[lib_id] = (node, pins_of(node), body_of(node))
        return self.cache[lib_id]


def pins_of(node):
    out = []
    for sub in S.find_all(node, "symbol"):
        unit, style = (int(v) for v in sub[1].rsplit("_", 2)[1:])
        if unit not in (0, 1) or style not in (0, 1):
            continue
        for p in S.find_all(sub, "pin"):
            at = S.find(p, "at")
            hide = S.find(p, "hide")
            out.append(dict(num=S.find(p, "number")[1], name=S.find(p, "name")[1], type=p[1],
                            x=float(at[1]), y=float(at[2]), a=int(float(at[3])) % 360,
                            length=float(S.find(p, "length")[1]),
                            hidden=("hide" in p) or bool(hide and hide[1] == "yes")))
    return out


def body_of(node):
    xs, ys = [], []
    for sub in S.find_all(node, "symbol"):
        for g in sub:
            if not isinstance(g, list):
                continue
            if g[0] == "rectangle":
                for k in ("start", "end"):
                    v = S.find(g, k)
                    xs.append(float(v[1]))
                    ys.append(float(v[2]))
            elif g[0] in ("polyline", "bezier"):
                for v in S.find_all(S.find(g, "pts"), "xy"):
                    xs.append(float(v[1]))
                    ys.append(float(v[2]))
            elif g[0] == "circle":
                c, r = S.find(g, "center"), float(S.find(g, "radius")[1])
                xs += [float(c[1]) - r, float(c[1]) + r]
                ys += [float(c[2]) - r, float(c[2]) + r]
            elif g[0] == "arc":
                for k in ("start", "mid", "end"):
                    v = S.find(g, k)
                    xs.append(float(v[1]))
                    ys.append(float(v[2]))
    if not xs:
        xs, ys = [-1.27, 1.27], [-1.27, 1.27]
    return min(xs), min(ys), max(xs), max(ys)


def rot(px, py, r):
    """Library point (y up) -> offset on the sheet (y down) for symbol rotation r (deg, CCW)."""
    c, s = round(math.cos(math.radians(r))), round(math.sin(math.radians(r)))
    return px * c - py * s, -(px * s + py * c)


# ----------------------------------------------------------------------------- placement
class Placed:
    """A part with its rotation, pin endpoints and the box it needs (relative to its origin)."""

    def __init__(self, lib, part=None, lib_id=None, ref=None, net_of_pin=None):
        self.part = part
        self.lib_id = lib_id or part.lib
        self.ref = ref or part.ref
        self.node, self.pins, body = lib.get(self.lib_id)
        self.nets = net_of_pin if net_of_pin is not None else part.pins
        vis = [p for p in self.pins if not p["hidden"]]
        vertical_2pin = len(vis) == 2 and all(abs(p["x"]) < 0.01 for p in vis)
        self.rot = 90 if vertical_2pin else 0
        # box: body + pins + labels
        pts = [rot(x, y, self.rot) for x in body[::2] for y in body[1::2]]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self.ends = {}
        for p in self.pins:
            ex, ey = rot(p["x"], p["y"], self.rot)
            self.ends.setdefault(p["num"], (ex, ey))
            xs.append(ex)
            ys.append(ey)
            net = self.nets.get(p["num"])
            if net is None:
                continue
            ang = (p["a"] + self.rot + 180) % 360
            ln = len(net) * CHAR_W + 2.0
            dx, dy = {0: (ln, 0), 180: (-ln, 0), 90: (0, -ln), 270: (0, ln)}[ang]
            xs.append(ex + dx)
            ys.append(ey + dy)
            if dx:
                ys += [ey - 1.6, ey + 0.4]
            else:
                xs += [ex - 1.6, ex + 0.4]
        self.box = [min(xs), min(ys) - 3.0, max(xs), max(ys) + 3.0]   # room for ref / value text
        self.body_box = (min(pts, key=lambda q: q[1])[1], max(pts, key=lambda q: q[1])[1])
        self.x = self.y = 0.0

    @property
    def w(self):
        return self.box[2] - self.box[0]

    @property
    def h(self):
        return self.box[3] - self.box[1]


def layout_column(items, x_center, y_top):
    y = y_top
    for it in items:
        it.x = snap(x_center - (it.box[0] + it.box[2]) / 2)
        it.y = snap(y - it.box[1] + G)
        y = it.y + it.box[3] + ROW_GAP
    return y


def layout_section(columns, x0, y0):
    """columns: lists of Placed. Returns (width, height)."""
    x = x0
    bottom = y0
    for col in columns:
        if not col:
            continue
        w = max(it.w for it in col)
        bottom = max(bottom, layout_column(col, x + w / 2, y0))
        x += w + COL_GAP
    return x - x0, bottom - y0


# ----------------------------------------------------------------------------- writer
def prop(name, value, x, y, hide=False, size=FONT, justify=None, angle=0):
    eff = ["effects", ["font", ["size", size, size]]]
    if justify:
        eff.append(["justify", *justify])
    node = ["property", Str(name), Str(value), ["at", x, y, angle]]
    if hide:
        node.append(["hide", "yes"])
    node += [["show_name", "no"], ["do_not_autoplace", "no"], eff]
    return node


def symbol_node(it, root_uuid, value, fields):
    X, Y = it.x, it.y
    # reference above, value below everything the part needs (labels included), both
    # horizontal: a field's angle is relative to the symbol, so a rotated symbol gets the same angle
    top = Y + it.box[1] + 1.8
    bot = Y + it.box[3] - 1.0
    n = ["symbol", ["lib_id", Str(it.lib_id)], ["at", X, Y, it.rot], ["unit", 1], ["body_style", 1],
         ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["in_pos_files", "yes"],
         ["dnp", "no"], ["uuid", Str(uid("sym", it.ref))],
         prop("Reference", it.ref, X, round(top, 4), angle=it.rot),
         prop("Value", value, X, round(bot, 4), angle=it.rot)]
    for k, v in fields:
        n.append(prop(k, v, X, Y, hide=True))
    for num in dict.fromkeys(p["num"] for p in it.pins):
        n.append(["pin", Str(num), ["uuid", Str(uid("pin", it.ref, num))]])
    n.append(["instances", ["project", Str("io_board"),
                            ["path", Str("/" + root_uuid), ["reference", Str(it.ref)], ["unit", 1]]]])
    return n


def label_node(net, x, y, ang):
    just = ["left", "bottom"] if ang in (0, 90) else ["right", "bottom"]
    return ["label", Str(net), ["at", x, y, ang], ["fields_autoplaced", "yes"],
            ["effects", ["font", ["size", FONT, FONT]], ["justify", *just]],
            ["uuid", Str(uid("label", net, x, y))]]


def text_node(txt, x, y, size=2.54, key=None):
    return ["text", Str(txt), ["exclude_from_sim", "no"], ["at", x, y, 0],
            ["effects", ["font", ["size", size, size], ["thickness", 0.3 if size > 2 else 0.2]] +
             ([["bold", "yes"]] if size > 2 else []), ["justify", "left", "bottom"]],
            ["uuid", Str(uid("text", key or txt))]]


def sections(d, place):
    """[(title, note, [[Placed, ...] column, ...]), ...] grouped for the two page columns."""
    P = place

    def refs(block, ch=None, roles=None):
        return [p for p in d.parts if p.block == block and (ch is None or p.ch == ch)
                and (roles is None or p.role in roles)]

    def col(parts):
        return [P(p) for p in parts]

    left, right = [], []
    pwr = refs("power")
    left.append(("POWER: 24 V in, 10 A fuse, TVS, 5 V regulator, Pico supply", "",
                 [col([p for p in pwr if p.role in ("terminal", "fuse", "tvs", "bulk", "reg_in")]),
                  col([p for p in pwr if p.role in ("reg", "reg_out", "vsys_diode", "pwr_led", "pwr_led_r")]),
                  col(refs("mcu")), "FLAGS"]))
    adc_cols = [col(refs("adc", k)) for k in range(1, d.n_adc + 1)]
    left.append(("ADS1115 ADCs (I2C0, 0x48-0x4B), I2C pull-ups, Qwiic", "",
                 adc_cols + [col(refs("adc", 0))]))
    if d.n_cur:
        left.append(("4-20 mA INPUTS: 30 mA current limiters, 120R 0.1% shunt, RC filter + clamp",
                     "Terminal: pin 2 = LOOP+ (24 V through D10n), pin 1 = SIG- (returns through D12n and the shunt)",
                     [col(refs("cur", n)) for n in range(1, d.n_cur + 1)]))
    if d.n_volt:
        left.append(("0-10 V INPUTS: sensor supply through 100 mA polyfuse, 15k/4.99k 0.1% divider, RC filter + clamp",
                     "Terminal: pin 1 = +24V out, pin 2 = SIG (0-10 V), pin 3 = GND",
                     [col(refs("volt", n)) for n in range(1, d.n_volt + 1)]))
    if d.n_tc:
        iso = refs("iso")
        right.append(("ISOLATION: ISOW7741 (isolated 3.3 V + SCK/MOSI/CS1 across, MISO back), ISO6740 (CS2..)",
                      "Everything on +3V3_ISO / GND_ISO is galvanically isolated from the rest of the board",
                      [col([p for p in iso if p.role in ("isow", "en_pullup")]),
                       col([p for p in iso if p.role in ("vdd_bulk", "vdd_1u", "vdd_hf", "vio")]),
                       col([p for p in iso if p.role in ("viso_bulk", "viso_1u", "viso_hf", "fb_v", "fb_g")]),
                       col([p for p in iso if p.role in ("visoin", "iso_bulk", "iso_led", "iso_led_r")])] +
                      [col([p for p in iso if p.role in ("iso6740", "vcc1", "vcc2") and p.ch == k])
                       for k in range(1, 1 + math.ceil((d.n_tc - 1) / 4))] +
                      [col([p for p in iso if p.role == "cs_pullup"])]))
        right.append(("THERMOCOUPLE INPUTS (isolated): MAX31856, BIAS tied to T-, input filter 10n / 100n / 10n",
                      "Terminal: pin 1 = TC-, pin 2 = TC+. The whole section floats; all channels share GND_ISO",
                      [col(refs("tc", n)) for n in range(1, d.n_tc + 1)]))
    if d.n_out:
        right.append(("OUTPUTS: 74HCT541 gate buffer (OE_N pulled up: off at boot), AOD4184A low-side switches",
                      "Terminal: pin 1 = +24V, pin 2 = OUT (switched to GND). LED lights when the output is on",
                      [col(refs("buf"))] + [col(refs("out", n)) for n in range(1, d.n_out + 1)]))
    return left, right


def power_flags(d, lib):
    """Nets with power-input pins but no power output get a PWR_FLAG."""
    types = {}
    for p in d.parts:
        _, pins, _ = lib.get(p.lib)
        for pin in pins:
            net = p.pins.get(pin["num"])
            if net is not None:
                types.setdefault(net, set()).add(pin["type"])
    return sorted(n for n, t in types.items() if "power_in" in t and "power_out" not in t)


def generate(d):
    lib = Library()
    for p in d.parts:                      # every pin of every symbol must be decided by the model
        _, pins, _ = lib.get(p.lib)
        nums = {pin["num"] for pin in pins}
        missing = [pin["num"] for pin in pins if pin["num"] not in p.pins and pin["type"] != "no_connect"]
        extra = set(p.pins) - nums
        if missing or extra:
            raise SystemExit(f"{p.ref} ({p.lib}): pins missing from model {missing}, unknown {sorted(extra)}")

    root_uuid = uid("root", "io_board")
    flags = power_flags(d, lib)
    flag_items = [Placed(lib, lib_id="power:PWR_FLAG", ref=f"#FLG{i + 1:02d}", net_of_pin={"1": n})
                  for i, n in enumerate(flags)]

    def place(p):
        return Placed(lib, p)

    left, right = sections(d, place)
    texts = []
    page_w = 0
    col_x = MARGIN
    for side in (left, right):
        y = MARGIN
        width = 0
        for title, note, cols in side:
            cols = [flag_items if c == "FLAGS" else c for c in cols]
            texts.append(text_node(title, col_x, y + 2.54, 2.54, key=title))
            if note:
                texts.append(text_node(note, col_x, y + 7.62, 1.8, key=note))
            w, h = layout_section(cols, col_x, y + 10.16)
            width = max(width, w)
            y += h + 10.16 + SECTION_GAP
        page_w = col_x + width
        page_h_side = y
        if side is left:
            left_h = y
            col_x = snap(col_x + width + 2 * SECTION_GAP)
        else:
            right_h = y
    page_w = math.ceil((page_w + MARGIN) / 10) * 10
    page_h = math.ceil((max(left_h, right_h) + MARGIN) / 10) * 10

    placed = [it for side in (left, right) for _, _, cols in side for c in cols if c != "FLAGS" for it in c]
    placed += flag_items

    # labels and no-connect flags
    labels, ncs = [], []
    for it in placed:
        seen = set()
        for p in it.pins:
            ex, ey = it.ends[p["num"]]
            x, y = round(it.x + ex, 4), round(it.y + ey, 4)
            if (x, y) in seen:
                continue                   # stacked pins share one label
            seen.add((x, y))
            net = it.nets.get(p["num"])
            if net is None:
                if p["type"] != "no_connect":
                    ncs.append(["no_connect", ["at", x, y], ["uuid", Str(uid("nc", it.ref, p["num"]))]])
                continue
            labels.append(label_node(net, x, y, (p["a"] + it.rot + 180) % 360))

    syms = []
    for it in placed:
        if it.part is not None:
            pt = it.part
            fields = [("Footprint", pt.footprint), ("Datasheet", ""), ("Description", pt.desc),
                      ("MPN", pt.mpn), ("Manufacturer", pt.mfr)]
            syms.append(symbol_node(it, root_uuid, pt.value, fields))
        else:
            syms.append(symbol_node(it, root_uuid, "PWR_FLAG", [("Footprint", ""), ("Datasheet", ""),
                                                                 ("Description", "")]))

    lib_ids = sorted({it.lib_id for it in placed})
    today = datetime.date.today().isoformat()
    tree = ["kicad_sch", ["version", 20260306], ["generator", Str("eeschema")],
            ["generator_version", Str("10.0")], ["uuid", Str(root_uuid)],
            ["paper", Str("User"), page_w, page_h],
            ["title_block", ["title", Str(d.title)], ["date", Str(today)], ["rev", Str(d.rev)],
             ["comment", 1, Str("Generated from board.toml by tools/gen_schematic.py - edit the model, not this file")],
             ["comment", 2, Str("Readable sheets: docs/img/schematic_*.svg")]],
            ["lib_symbols", *[lib.get(i)[0] for i in lib_ids]],
            *texts, *syms, *labels, *ncs,
            ["sheet_instances", ["path", Str("/"), ["page", Str("1")]]],
            ["embedded_fonts", "no"]]
    SCH.write_text(S.dump(tree) + "\n")
    print(f"wrote {SCH.name}: {len(syms)} symbols ({len(flag_items)} PWR_FLAG), {len(labels)} labels, "
          f"{len(ncs)} no-connects, page {page_w} x {page_h} mm")


# ----------------------------------------------------------------------------- checks
def kicad(*args):
    r = subprocess.run(["kicad-cli", *map(str, args)], capture_output=True, text=True)
    if r.returncode not in (0, 5):        # erc exits 5 when it finds violations
        sys.exit(f"kicad-cli {' '.join(map(str, args))} failed:\n{r.stdout}\n{r.stderr}")
    return r


def netlist_pins(sch=SCH):
    """{(ref, pin): net} from KiCad's own netlist export."""
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "n.net"
        kicad("sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, sch)
        tree = S.parse(out.read_text())[0]
    pins = {}
    for net in S.find_all(S.find(tree, "nets"), "net"):
        name = S.find(net, "name")[1]
        for node in S.find_all(net, "node"):
            pins[(S.find(node, "ref")[1], S.find(node, "pin")[1])] = name
    return pins


def check_netlist(d):
    got = netlist_pins()
    bad = []
    for p in d.parts:
        for pin, net in p.pins.items():
            have = got.get((p.ref, pin))
            want = "/" + net if net is not None else None
            if net is None:
                if have is not None and not have.startswith("unconnected-("):
                    bad.append(f"{p.ref}.{pin}: expected no connection, KiCad has {have}")
            elif have != want:
                bad.append(f"{p.ref}.{pin}: model {want}, KiCad {have}")
    refs = {p.ref for p in d.parts}
    extra = sorted({r for r, _ in got if r not in refs and not r.startswith("#")})
    if extra:
        bad.append(f"parts in KiCad's netlist but not in the model: {extra}")
    n_pins = sum(len(p.pins) for p in d.parts)
    if bad:
        print("NETLIST MISMATCH:")
        for b in bad[:40]:
            print("  ", b)
        sys.exit(f"{len(bad)} netlist problems")
    print(f"netlist: all {n_pins} model pins match KiCad's netlist ({len(set(got.values()))} nets)")


def run_erc():
    rpt = ROOT / "fab" / "io_board_erc.rpt"
    rpt.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        js = pathlib.Path(td) / "erc.json"
        kicad("sch", "erc", "--format", "json", "--severity-all", "-o", js, SCH)
        data = json.loads(js.read_text())
    kicad("sch", "erc", "--format", "report", "--severity-all", "-o", rpt, SCH)
    counts = {}
    for sheet in data.get("sheets", []):
        for v in sheet.get("violations", []):
            key = (v["severity"], v["type"])
            counts[key] = counts.get(key, 0) + 1
            if counts[key] <= 3:
                items = "; ".join(i.get("description", "") for i in v.get("items", []))
                print(f"   {v['severity']:8s} {v['type']}: {v['description']} [{items[:150]}]")
    print("ERC:", {f"{s}/{t}": n for (s, t), n in sorted(counts.items())} or "clean")
    return counts


if __name__ == "__main__":
    design = D.build()
    generate(design)
    check_netlist(design)
    run_erc()
