"""Small helpers around KiCad 10's pcbnew SWIG API (run under /usr/bin/python3)."""
import pathlib
import shutil

import pcbnew
from pcbnew import FromMM as mm

PROJECT_DIR = pathlib.Path(__file__).resolve().parent.parent
PROJECT_PRO = PROJECT_DIR / "io_board.kicad_pro"
PROJECT_DRU = PROJECT_DIR / "io_board.kicad_dru"


def load(path):
    """Load a board, giving it the project's net classes/rules.

    pcbnew finds design rules in <stem>.kicad_pro next to the board, so intermediate
    boards in routing/ get a copy of io_board.kicad_pro under their own stem.
    """
    path = pathlib.Path(path).resolve()
    _sidecars(path)
    return pcbnew.LoadBoard(str(path))


def _sidecars(path):
    """Give a board outside the project root a copy of the project's rules files."""
    for src, ext in ((PROJECT_PRO, ".kicad_pro"), (PROJECT_DRU, ".kicad_dru")):
        dst = path.with_suffix(ext)
        if dst != src and src.exists():
            shutil.copyfile(src, dst)


def save(board, path):
    path = pathlib.Path(path).resolve()
    _sidecars(path)
    # aSkipSettings=True: never let a script rewrite the project file implicitly.
    pcbnew.SaveBoard(str(path), board, True)


def remove(board, item):
    """Take an item off the board without freeing it. Python owns an item after Remove(), and
    freeing it can leave pcbnew with dangling internal pointers (crashes later on)."""
    board.Remove(item)
    item.thisown = False


def P(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def xy(v):
    return pcbnew.ToMM(v.x), pcbnew.ToMM(v.y)


def net(board, name):
    n = board.FindNet(name)
    if n is None:
        raise KeyError(name)
    return n


def pad(board, ref, number, biggest=False):
    fp = board.FindFootprintByReference(ref)
    pads = [p for p in fp.Pads() if p.GetNumber() == str(number)]
    if not pads:
        raise KeyError(f"{ref}.{number}")
    if biggest:
        pads.sort(key=lambda p: p.GetSize(pcbnew.F_Cu).x * p.GetSize(pcbnew.F_Cu).y)
        return pads[-1]
    return pads[0]


def track(board, netname, pts, w, layer=pcbnew.F_Cu, locked=True):
    n = net(board, netname)
    out = []
    for a, b in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(P(*a))
        t.SetEnd(P(*b))
        t.SetWidth(mm(w))
        t.SetLayer(layer)
        t.SetNet(n)
        t.SetLocked(locked)
        board.Add(t)
        out.append(t)
    return out


def via(board, netname, x, y, d=0.8, drill=0.4, locked=True):
    v = pcbnew.PCB_VIA(board)
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetPosition(P(x, y))
    v.SetWidth(mm(d))
    v.SetDrill(mm(drill))
    v.SetNet(net(board, netname))
    v.SetLocked(locked)
    board.Add(v)
    return v


def set_outline(zone, points):
    """Fill a zone's own outline in place.

    ZONE::SetOutline() takes ownership of a raw SHAPE_POLY_SET pointer, which Python would
    later free a second time (segfault), so append to the zone's internal polygon instead.
    """
    o = zone.Outline()
    o.RemoveAllContours()
    o.NewOutline()
    for x, y in points:
        o.Append(mm(x), mm(y))


def circle_pts(cx, cy, r, n=32):
    import math
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def rule_area(board, name, points, layers, tracks=True, vias=True, pours=True, pads=False, footprints=False):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    ls = pcbnew.LSET()
    for l in layers:
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    set_outline(z, points)
    z.SetDoNotAllowTracks(tracks)
    z.SetDoNotAllowVias(vias)
    z.SetDoNotAllowZoneFills(pours)
    z.SetDoNotAllowPads(pads)
    z.SetDoNotAllowFootprints(footprints)
    z.SetZoneName(name)
    board.Add(z)
    return z


def copper_zone(board, netname, layer, points, priority=0, clearance=0.3, min_width=0.25,
                connection=pcbnew.ZONE_CONNECTION_THERMAL, spoke=0.5, gap=0.4, name="",
                remove_islands=True):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net(board, netname))
    set_outline(z, points)
    z.SetAssignedPriority(priority)
    z.SetLocalClearance(mm(clearance))
    z.SetMinThickness(mm(min_width))
    z.SetPadConnection(connection)
    z.SetThermalReliefSpokeWidth(mm(spoke))
    z.SetThermalReliefGap(mm(gap))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS if remove_islands
                           else pcbnew.ISLAND_REMOVAL_MODE_NEVER)
    if name:
        z.SetZoneName(name)
    board.Add(z)
    return z


def fill_zones(board):
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
