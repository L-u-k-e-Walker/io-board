"""to_kicad8.py SRC_DIR DST_DIR: write a KiCad 8.0 copy of the io-board KiCad 10 project.

Board (.kicad_pcb, 20260206 -> 20240108), schematic (.kicad_sch, 20260306 -> 20231120) and
symbol library (.kicad_sym -> 20231120) are rewritten; every rule below comes from comparing
the files with KiCad 8.0.9's own demos/libraries and its parser source.
"""
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sexp  # noqa: E402
from sexp import head  # noqa: E402

# ---------------------------------------------------------------------------------- helpers


def children(node, name):
    return [c for c in node[1:] if head(c) == name]


def drop(node, names):
    node[1:] = [c for c in node[1:] if head(c) not in names]


def walk(node, fn, parent=None):
    """Call fn(node, parent) on every list node, depth first (children first)."""
    if not isinstance(node, list):
        return
    for c in list(node[1:]):
        walk(c, fn, node)
    fn(node, parent)


def set_header(t, version, gen_version):
    for c in t[1:]:
        if head(c) == "version":
            c[1] = str(version)
        elif head(c) == "generator_version":
            c[1] = f'"{gen_version}"'


def drop_everywhere(t, names):
    walk(t, lambda n, p: drop(n, names))


# ---------------------------------------------------------------------------------- board

K8_LAYERS = {"F.Cu": 0, **{f"In{i}.Cu": i for i in range(1, 31)}, "B.Cu": 31,
             "B.Adhes": 32, "F.Adhes": 33, "B.Paste": 34, "F.Paste": 35, "B.SilkS": 36,
             "F.SilkS": 37, "B.Mask": 38, "F.Mask": 39, "Dwgs.User": 40, "Cmts.User": 41,
             "Eco1.User": 42, "Eco2.User": 43, "Edge.Cuts": 44, "Margin": 45, "B.CrtYd": 46,
             "F.CrtYd": 47, "B.Fab": 48, "F.Fab": 49, **{f"User.{i}": 49 + i for i in range(1, 10)}}
K8_PLOT_KEYWORDS = set(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         "pcb_plot_params.keywords")).read().split())


def fmt_hex60(bits):
    """KiCad 8 LSET::FmtHex for its 60-layer set: 0x + 7 nibbles + _ + 8 nibbles."""
    s = f"{bits:015x}"
    return f"0x{s[:7]}_{s[7:]}"


def remap_mask(hexstr, old_names):
    val = int(hexstr[2:].replace("_", ""), 16)
    out = 0
    for bit, name in old_names.items():
        if val >> bit & 1:
            out |= 1 << K8_LAYERS[name]
    return fmt_hex60(out)


def convert_board(t):
    assert head(t) == "kicad_pcb"
    set_header(t, 20240108, "8.0")

    # layer table: KiCad 9+ renumbered layers; KiCad 8 maps names through these numbers
    layers = children(t, "layers")[0]
    old_names = {}
    for entry in layers[1:]:
        old_names[int(entry[0])] = entry[1].strip('"')
        entry[0] = str(K8_LAYERS[entry[1].strip('"')])
    layers[1:] = sorted(layers[1:], key=lambda e: int(e[0]))

    # setup: KiCad 9+ via protection (IPC-4761) settings don't exist in KiCad 8; vias stay tented
    setup = children(t, "setup")[0]
    tented = all(c[1] == "yes" for c in sum((children(x, n) for x in children(setup, "tenting")
                                             for n in ("front", "back")), []))
    drop(setup, {"tenting", "covering", "plugging", "capping", "filling"})
    for pp in children(setup, "pcbplotparams"):
        pp[1:] = [c for c in pp[1:] if head(c) in K8_PLOT_KEYWORDS]
        for c in pp[1:]:
            if head(c) in ("layerselection", "plot_on_all_layers_selection"):
                c[1] = remap_mask(c[1], old_names)
        if not children(pp, "viasonmask"):
            at = next(i for i, c in enumerate(pp) if head(c) == "plotframeref") + 1
            pp.insert(at, ["viasonmask", "no" if tented else "yes"])

    # nets: KiCad 10 names nets inline; KiCad 8 needs the numbered net table
    names = []

    def collect(n, p):
        if head(n) == "net" and len(n) == 2 and n[1].startswith('"') and n[1] not in names:
            names.append(n[1])
    walk(t, collect)
    names = ['""'] + sorted(set(names) - {'""'}, key=lambda s: s.strip('"'))
    code = {nm: i for i, nm in enumerate(names)}

    def renet(n, p):
        hp = head(p) if p is not None else None
        if head(n) != "net" or len(n) != 2 or not n[1].startswith('"'):
            return
        name = n[1]
        if hp == "pad":
            n[1:] = [str(code[name]), name]
        elif hp in ("segment", "arc", "via"):
            n[1:] = [str(code[name])]
        elif hp == "zone":
            n[1:] = [str(code[name])]
            i = p.index(n)
            p.insert(i + 1, ["net_name", name])
        else:
            raise ValueError(f"net inside {hp}")
    walk(t, renet)
    for z in children(t, "zone"):           # rule areas carry no net in KiCad 10
        if not children(z, "net"):
            z.insert(1, ["net", "0"])
            z.insert(2, ["net_name", '""'])
        # Without this flag KiCad 8 takes the fill for a KiCad 5 stroked fill and grows every
        # filled polygon by min_thickness / 2 on load. KiCad 10 no longer writes it.
        if not children(z, "filled_areas_thickness"):
            at = next((i + 1 for i, c in enumerate(z) if head(c) == "min_thickness"), len(z))
            z.insert(at, ["filled_areas_thickness", "no"])
    at = next(i for i, c in enumerate(t) if head(c) == "setup") + 1
    t[at:at] = [["net", str(i), nm] for i, nm in enumerate(names)]

    # tokens KiCad 8 doesn't know
    drop_everywhere(t, {"embedded_fonts", "duplicate_pad_numbers_are_jumpers", "placement"})

    # shape fills: KiCad 9+ yes/no -> KiCad 8 solid/none
    def fills(n, p):
        if head(n) == "fill" and head(p) and head(p).startswith(("fp_", "gr_")) and len(n) == 2:
            n[1] = {"yes": "solid", "no": "none"}.get(n[1], n[1])
    walk(t, fills)

    # 3D models: KiCad 8 resolves its own variable
    def models(n, p):
        if head(n) == "model":
            n[1] = n[1].replace("${KICAD10_3DMODEL_DIR}", "${KICAD8_3DMODEL_DIR}")
    walk(t, models)
    return t


# ---------------------------------------------------------------------------------- schematic


def convert_schematic(t, version=20231120):
    set_header(t, version, "8.0")
    drop_everywhere(t, {"embedded_fonts", "duplicate_pin_numbers_are_jumpers", "in_pos_files"})

    def fix(n, p):
        h = head(n)
        if h == "symbol" and p is not None and head(p) in ("kicad_sch",):
            for b in children(n, "body_style"):
                if b[1] != "1":
                    raise ValueError("alternate body style needs (convert n)")
            drop(n, {"body_style"})
        if h == "power" and len(n) == 2:              # KiCad 10 global power symbol
            if n[1] != "global":
                raise ValueError(f"(power {n[1]}) has no KiCad 8 equivalent")
            del n[1]
        if h == "property":
            hides = children(n, "hide")
            hidden = any(c[1] == "yes" for c in hides)
            drop(n, {"hide"})
            for flag in ("show_name", "do_not_autoplace"):
                for c in children(n, flag):
                    if c[1:] == ["no"]:
                        n.remove(c)
            if hidden:
                eff = children(n, "effects")
                if not eff:
                    eff = [["effects"]]
                    n.append(eff[0])
                if not children(eff[0], "hide"):
                    eff[0].append(["hide", "yes"])
        if h == "pin" and p is not None and head(p) == "symbol":
            hides = children(n, "hide")
            if hides:
                drop(n, {"hide"})
                if hides[0][1] == "yes":
                    n.insert(3, "hide")                # after electrical type and shape
        if h == "pin_names":
            hides = children(n, "hide")
            if hides:
                drop(n, {"hide"})
                if hides[0][1] == "yes":
                    n.append("hide")
        if h == "pin_numbers":
            hides = children(n, "hide")
            if hides:
                if hides[0][1] == "yes":
                    n[1:] = ["hide"]
                else:
                    p.remove(n)
    walk(t, fix)
    return t


# ---------------------------------------------------------------------------------- project


def convert(src, dst):
    os.makedirs(dst, exist_ok=True)
    jobs = [("io_board.kicad_pcb", convert_board),
            ("io_board.kicad_sch", convert_schematic),
            ("IOB.kicad_sym", convert_schematic)]
    for name, fn in jobs:
        t = sexp.parse(open(os.path.join(src, name), encoding="utf-8").read())
        fn(t)
        with open(os.path.join(dst, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(sexp.dump(t) + "\n")
    # unchanged: project settings (same schema versions as KiCad 8), rules, library tables
    for name in ("io_board.kicad_pro", "io_board.kicad_dru", "sym-lib-table", "fp-lib-table"):
        shutil.copyfile(os.path.join(src, name), os.path.join(dst, name))
    json.load(open(os.path.join(dst, "io_board.kicad_pro")))
    os.makedirs(os.path.join(dst, "IOB.pretty"), exist_ok=True)
    for f in os.listdir(os.path.join(src, "IOB.pretty")):
        if f.endswith(".kicad_mod"):
            shutil.copyfile(os.path.join(src, "IOB.pretty", f), os.path.join(dst, "IOB.pretty", f))


if __name__ == "__main__":
    convert(sys.argv[1], sys.argv[2])
