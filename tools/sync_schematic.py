"""Bring the finished board into step with io_board.kicad_sch.

Run:  /usr/bin/python3 tools/sync_schematic.py [src] [dst]
      defaults: routing/io_board_post.kicad_pcb -> io_board.kicad_pcb

The board was generated with bare net names (GND, +24V, CH1_ADC, ...) and bare footprint
names. The schematic is a single sheet wired with local labels, so KiCad names its nets
/GND, /+24V, ... and gives each symbol a Library:Name footprint. Left alone, KiCad's DRC
reports every pad as a schematic-parity conflict, and "Update PCB from Schematic" would rename
every net (dropping the net-class assignments) and swap every footprint for a library copy.

Nothing is changed unless the board's pin-to-net partition is exactly the schematic's (every
pin on the same net as in the schematic, one board net per schematic net). Then the script:
  - renames each board net to its schematic name
  - puts each no-connect pad on its schematic net, e.g. unconnected-(D101-NC-Pad3)
  - sets each footprint's library ID to the one its symbol names (the footprint name must
    already match; the copper is not touched)
  - marks footprints with no symbol (mounting holes, fiducials) as board-only
  - copies the title, date and revision from the schematic's title block
"""
import collections
import pathlib
import re
import subprocess
import sys
import tempfile

import pcbnew

import kicad_util as ku

ROOT = ku.PROJECT_DIR
SCH = ROOT / "io_board.kicad_sch"


def sexpr(text):
    stack = [[]]
    for t in re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+', text):
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def kids(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def schematic_netlist():
    """{(ref, pin): net name}, {ref: 'Lib:Footprint'} from the schematic's netlist."""
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / "sch.net"
        r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                            "-o", str(out), str(SCH)], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"netlist export failed:\n{r.stdout}\n{r.stderr}")
        root = sexpr(out.read_text())
    pins = {}
    for n in kids(kids(root, "nets")[0], "net"):
        name = kids(n, "name")[0][1]
        for nd in kids(n, "node"):
            pins[(kids(nd, "ref")[0][1], kids(nd, "pin")[0][1])] = name
    fps = {}
    for c in kids(kids(root, "components")[0], "comp"):
        f = kids(c, "footprint")
        fps[kids(c, "ref")[0][1]] = f[0][1] if f else ""
    return pins, fps


def schematic_title_block():
    """(title, date, rev) from the schematic's title block."""
    text = SCH.read_text()
    start = text.index("(title_block")
    depth = 0
    for i in range(start, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            break
    tb = sexpr(text[start:i + 1])
    get = lambda key: (kids(tb, key) or [[key, ""]])[0][1]
    return get("title"), get("date"), get("rev")


def net_map(b, pins):
    """Board net name -> schematic net name; stops unless the two netlists are the same."""
    pads = collections.defaultdict(list)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNumber():
                pads[(fp.GetReference(), p.GetNumber())].append(p)
    diff = set(pads) ^ set(pins)
    if diff:
        sys.exit(f"pins on only one side: {sorted(diff)[:10]}")
    rename, nc = {}, []
    for key, plist in pads.items():
        sname = pins[key]
        for p in plist:
            bname = p.GetNetname()
            if sname.startswith("unconnected-"):
                if bname:
                    sys.exit(f"{key} is on {bname} but has no connection in the schematic")
                nc.append((p, sname))
            elif not bname:
                sys.exit(f"{key} has no net on the board but is on {sname} in the schematic")
            elif rename.setdefault(bname, sname) != sname:
                sys.exit(f"board net {bname} spans schematic nets {rename[bname]} and {sname}")
    if len(set(rename.values())) != len(rename):
        sys.exit("two board nets map to one schematic net")
    return rename, nc


def main(src=ROOT / "routing" / "io_board_post.kicad_pcb", dst=ROOT / "io_board.kicad_pcb"):
    pins, sch_fps = schematic_netlist()
    b = ku.load(src)
    rename, nc = net_map(b, pins)

    renamed = 0
    for old, new in rename.items():
        if old != new:
            b.FindNet(old).SetNetname(new)
            renamed += 1
    for p, name in nc:
        ni = pcbnew.NETINFO_ITEM(b, name)
        b.Add(ni)
        p.SetNet(ni)

    relinked, board_only = 0, []
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        want = sch_fps.get(ref)
        if want is None:
            fp.SetBoardOnly(True)
            board_only.append(ref)
            continue
        lib, _, name = want.partition(":")
        have = str(fp.GetFPID().GetLibItemName())
        if name != have:
            sys.exit(f"{ref}: symbol names footprint {want}, board has {have}")
        if fp.GetFPID().GetUniStringLibId() != want:
            fp.SetFPID(pcbnew.LIB_ID(lib, name))
            relinked += 1

    title, date, rev = schematic_title_block()
    tb = b.GetTitleBlock()
    tb.SetTitle(title)
    tb.SetDate(date)
    tb.SetRevision(rev)
    b.SetTitleBlock(tb)

    ku.fill_zones(b)
    ku.save(b, dst)
    print(f"netlists match: {len(rename)} nets, {len(pins)} pins; renamed {renamed} nets, "
          f"{len(nc)} no-connect pads given their schematic nets, {relinked} footprint IDs "
          f"set to Library:Name, board-only: {sorted(board_only)}")
    print("saved", dst)


if __name__ == "__main__":
    main(*map(pathlib.Path, sys.argv[1:3]))
