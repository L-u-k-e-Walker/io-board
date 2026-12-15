"""Finishing pass after autorouting (rev B): thermal copper, ground pours, stitching, silkscreen.

Run:  /usr/bin/python3 tools/postroute.py routing/io_board_routed.kicad_pcb io_board.kicad_pcb

1. CCR tab copper. In a shorted or miswired loop one NSI45030AZ drops ~20 V at 30 mA
   (~0.6 W). onsemi gives RthJA 131 C/W with 100 mm^2 of 1 oz copper on the cathode tab,
   so each tab (In_P on D10n, In_SH on D12n) gets a solid-connected F.Cu zone of about that
   size (~110 mm^2 loop side, ~75 mm^2 shunt side, plus the tab itself).
2. Ground pours on F.Cu and B.Cu, one per ground domain: /GND over the main area and
   /GND_ISO over the isolated thermocouple island (thermal-relief pads, islands removed). The
   isolation-barrier keepout keeps both out of the 4.5 mm strip between them. Each domain is
   stitched to its In1 plane with vias wherever both of its pours have room.
3. Silkscreen: 0.15 mm text strokes, back-side text mirrored, and every reference designator
   re-placed clear of pads, vias, other silk and the board edge (hidden where none fits; the
   assembly drawing on F.Fab always shows all of them).
"""
import json
import math
import pathlib
import re
import subprocess
import sys
import tempfile

import pcbnew
from pcbnew import FromMM as mm

import design as D
import kicad_util as ku
import layout as LY

SILK_TEXT_W = 0.15


# ---------------------------------------------------------------- copper
def ccr_copper(b, d):
    for n in range(1, d.n_cur + 1):
        for ref, ylo, yhi in ((D.ref("D", 100, 0, n), 7.0, 18.4), (D.ref("D", 100, 1, n), 27.2, 34.8)):
            tab = ku.pad(b, ref, 2, biggest=True)
            tx, _ = ku.xy(tab.GetPosition())
            # 10 mm of the 11 mm channel pitch; neighbouring tab zones stay 1 mm apart
            pts = [(tx - 4.8, ylo), (tx + 5.2, ylo), (tx + 5.2, yhi), (tx - 4.8, yhi)]
            ku.copper_zone(b, tab.GetNetname(), pcbnew.F_Cu, pts, priority=10, clearance=0.3,
                           connection=pcbnew.ZONE_CONNECTION_FULL, name=f"{ref}_tab")


def ground_pours(b, L):
    """F.Cu and B.Cu pours: /GND over the main area, /GND_ISO over the island."""
    domains = [("/GND", L.main_poly())]
    if L.has_iso:
        domains.append(("/GND_ISO", L.iso_rect()))
    for netname, poly in domains:
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            ku.copper_zone(b, netname, layer, poly, priority=0, clearance=0.3, min_width=0.25,
                           connection=pcbnew.ZONE_CONNECTION_THERMAL, spoke=0.5, gap=0.3,
                           name=f"{netname.strip('/')}_{b.GetLayerName(layer).split('.')[0]}")
    return [n for n, _ in domains]


def stitch(b, netnames, pitch=7.0, via_d=0.6, drill=0.3, pad_clear=0.3):
    """Vias on a grid wherever the F.Cu and B.Cu pours of one ground net both cover via + margin."""
    ku.fill_zones(b)
    pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    bb = b.GetBoardEdgesBoundingBox()
    r_need = via_d / 2 + 0.25
    added = {}
    for netname in netnames:
        pours = [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetNetname() == netname
                 and z.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu)]
        added[netname] = 0
        y = pcbnew.ToMM(bb.GetY()) + pitch / 2
        while y < pcbnew.ToMM(bb.GetBottom()):
            x = pcbnew.ToMM(bb.GetX()) + pitch / 2
            while x < pcbnew.ToMM(bb.GetRight()):
                ring = [(x, y)] + [(x + r_need * math.cos(a), y + r_need * math.sin(a))
                                   for a in [i * math.pi / 4 for i in range(8)]]
                ok = all(any(z.HitTestFilledArea(z.GetLayer(), ku.P(px, py)) for z in pours
                             if z.GetLayer() == layer)
                         for layer in (pcbnew.F_Cu, pcbnew.B_Cu) for px, py in ring)
                if ok:
                    circ = pcbnew.SHAPE_CIRCLE(ku.P(x, y), mm(via_d / 2))
                    for p in pads:
                        px, py = ku.xy(p.GetPosition())
                        if math.hypot(px - x, py - y) > 8:
                            continue
                        if p.GetEffectiveShape(pcbnew.F_Cu).Collide(circ, mm(pad_clear)) or \
                                p.GetEffectiveShape(pcbnew.B_Cu).Collide(circ, mm(pad_clear)):
                            ok = False
                            break
                if ok:
                    for v in vias:
                        vx, vy = ku.xy(v.GetPosition())
                        if math.hypot(vx - x, vy - y) < via_d + 0.5:
                            ok = False
                            break
                if ok:
                    vias.append(ku.via(b, netname, x, y, d=via_d, drill=drill, locked=False))
                    added[netname] += 1
                x += pitch
            y += pitch
    print("stitching vias added:", ", ".join(f"{n} {k}" for n, k in added.items()))


# ---------------------------------------------------------------- silkscreen
def silk_text(b):
    for d in b.GetDrawings():
        if d.GetClass() != "PCB_TEXT":
            continue
        if d.GetLayer() == pcbnew.B_SilkS and not d.IsMirrored():
            d.SetMirrored(True)
        if d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            d.SetTextThickness(max(d.GetTextThickness(), mm(SILK_TEXT_W)))


class Obstacles:
    """Silkscreen collision model on a coarse grid (exact test uses KiCad shapes)."""
    CELL = mm(4)

    def __init__(self):
        self.grid = {}

    def _cells(self, box):
        for ix in range(box.GetX() // self.CELL, box.GetRight() // self.CELL + 1):
            for iy in range(box.GetY() // self.CELL, box.GetBottom() // self.CELL + 1):
                yield ix, iy

    def add(self, box, shape, clearance):
        item = (box, shape, clearance)
        for c in self._cells(box):
            self.grid.setdefault(c, []).append(item)

    def hits(self, box, shape):
        seen = set()
        for c in self._cells(box):
            for item in self.grid.get(c, ()):
                if id(item) in seen:
                    continue
                seen.add(id(item))
                obox, oshape, clr = item
                grown = pcbnew.BOX2I(obox.GetPosition(), obox.GetSize())
                grown.Inflate(clr)
                if not grown.Intersects(box):
                    continue
                if oshape is None or shape.Collide(oshape, clr):
                    return True
        return False


def build_obstacles(b):
    obs = Obstacles()
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.F_Mask):
                obs.add(p.GetBoundingBox(), p.GetEffectiveShape(pcbnew.F_Cu), mm(0.2))
            elif p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                obs.add(p.GetBoundingBox(), None, mm(0.3))
        for g in fp.GraphicalItems():
            if g.GetLayer() != pcbnew.F_SilkS:
                continue
            if g.GetClass() == "PCB_SHAPE":
                obs.add(g.GetBoundingBox(), g.GetEffectiveShape(), mm(0.12))
            elif g.GetClass() == "PCB_TEXT" and g.IsVisible():
                obs.add(g.GetBoundingBox(), g.GetEffectiveShape(pcbnew.F_SilkS), mm(0.15))
        f = fp.Value()
        if f.IsVisible() and f.GetLayer() == pcbnew.F_SilkS:
            obs.add(f.GetBoundingBox(), f.GetEffectiveShape(pcbnew.F_SilkS), mm(0.15))
    for d in b.GetDrawings():
        if d.GetLayer() == pcbnew.F_SilkS:
            shp = d.GetEffectiveShape(pcbnew.F_SilkS) if d.GetClass() == "PCB_TEXT" else d.GetEffectiveShape()
            obs.add(d.GetBoundingBox(), shp, mm(0.15))
        elif d.GetLayer() == pcbnew.Edge_Cuts:
            obs.add(d.GetBoundingBox(), d.GetEffectiveShape(), mm(0.5))
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            obs.add(t.GetBoundingBox(), t.GetEffectiveShape(pcbnew.F_Cu), mm(0.1))
    return obs


def place_refs(b):
    edge = b.GetBoardEdgesBoundingBox()
    fps = [fp for fp in b.GetFootprints() if fp.Reference().IsVisible()
           and fp.Reference().GetLayer() == pcbnew.F_SilkS]
    obs = build_obstacles(b)
    unplaced = []

    def area(f):                               # mm^2, rounded so that identical parts tie exactly
        c = f.GetCourtyard(pcbnew.F_CrtYd)
        return round(c.Area() / 1e12, 2) if c.OutlineCount() else 0

    def refkey(f):
        ref = f.GetReference()
        head = ref.rstrip("0123456789")
        return head, int(ref[len(head):] or 0)
    # Big parts first: they have fewer good spots. Ties go by reference, not by the board file's
    # item order, which follows KiCad's random item IDs and so changes on every rebuild.
    fps.sort(key=lambda f: (-area(f), refkey(f)))
    for fp in fps:
        r = fp.Reference()
        r.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        r.SetTextThickness(mm(SILK_TEXT_W))
        r.SetKeepUpright(True)
        crt = fp.GetCourtyard(pcbnew.F_CrtYd)
        body = crt.BBox() if crt.OutlineCount() else fp.GetBoundingBox(False)
        cx, cy = body.GetCenter().x, body.GetCenter().y
        L, T, R, B = body.GetX(), body.GetY(), body.GetRight(), body.GetBottom()
        prefer = 90 if int(round(fp.GetOrientationDegrees())) % 180 == 90 else 0
        cands = []
        for gap in (0.1, 0.5, 1.0, 1.6, 2.4):
            g = mm(gap)
            for ang in (prefer, 90 - prefer):
                r.SetTextAngleDegrees(ang)
                w, h = r.GetBoundingBox().GetWidth(), r.GetBoundingBox().GetHeight()
                hw, hh = w // 2, h // 2
                for sx in (0, -1, 1):
                    cands.append((ang, cx + sx * (R - L) // 3, T - g - hh))      # above
                    cands.append((ang, cx + sx * (R - L) // 3, B + g + hh))      # below
                for sy in (0, -1, 1):
                    cands.append((ang, L - g - hw, cy + sy * (B - T) // 3))      # left
                    cands.append((ang, R + g + hw, cy + sy * (B - T) // 3))      # right
        # inside the body outline (terminal blocks, modules, big diodes)
        if (R - L) > mm(6) and (B - T) > mm(6):
            for fy in (0.15, 0.85, 0.3, 0.7, 0.5):
                for fx in (0.5, 0.3, 0.7):
                    cands.append((0, L + int((R - L) * fx), T + int((B - T) * fy)))
        placed = False
        for ang, x, y in cands:
            r.SetTextAngleDegrees(ang)
            r.SetPosition(pcbnew.VECTOR2I(int(x), int(y)))
            box = r.GetBoundingBox()
            if box.GetX() < edge.GetX() + mm(0.5) or box.GetRight() > edge.GetRight() - mm(0.5) \
                    or box.GetY() < edge.GetY() + mm(0.5) or box.GetBottom() > edge.GetBottom() - mm(0.5):
                continue
            shp = r.GetEffectiveShape(pcbnew.F_SilkS)
            if not obs.hits(box, shp):
                obs.add(box, shp, mm(0.15))
                placed = True
                break
        if not placed:
            r.SetVisible(False)
            unplaced.append(fp.GetReference())
    print(f"references placed: {len(fps) - len(unplaced)}, hidden (no clean spot): {len(unplaced)}"
          + (f" {unplaced}" if unplaced else ""))


def drc_errors(path):
    """DRC (zones refilled): the set of errors as (type, item descriptions), and the unconnected count."""
    with tempfile.TemporaryDirectory() as td:
        rpt = pathlib.Path(td) / "drc.json"
        subprocess.run(["kicad-cli", "pcb", "drc", "--refill-zones", "--format", "json", "-o", str(rpt),
                        str(path)], check=True, capture_output=True)
        d = json.loads(rpt.read_text())
    errs = {(v["type"], tuple(sorted(i["description"] for i in v["items"])))
            for v in d["violations"] if v["severity"] == "error"}
    return errs, len(d["unconnected_items"])


SMD_PAD = re.compile(r"^Pad (\S+) \[(.+?)\] of (\S+) on ([FB]\.Cu)$")


def thermal_stubs(b, dst, w=0.4, reach=0.8):
    """Give SMD pads whose thermal relief is starved (tracks pass on both sides, so the pour
    reaches them with one spoke) a short same-net stub into the pour; KiCad counts a connected
    track as a spoke. Each stub is kept only if DRC gets no new error and no unconnected item."""
    ku.fill_zones(b)
    ku.save(b, dst)
    errs, unc = drc_errors(dst)
    for err in sorted(e for e in errs if e[0] == "starved_thermal"):
        m = next((SMD_PAD.match(i) for i in err[1] if SMD_PAD.match(i)), None)
        if m is None:
            continue
        num, netname, ref, layer = m.groups()
        pad = ku.pad(b, ref, num)
        px, py = ku.xy(pad.GetPosition())
        bb = pad.GetBoundingBox()
        hx, hy = pcbnew.ToMM(bb.GetWidth()) / 2, pcbnew.ToMM(bb.GetHeight()) / 2
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            end = (px + dx * (hx + reach), py + dy * (hy + reach))
            new = ku.track(b, netname, [(px, py), end], w, layer=b.GetLayerID(layer), locked=True)
            ku.save(b, dst)
            e2, u2 = drc_errors(dst)
            if err not in e2 and e2 < errs and u2 == unc:
                errs = e2
                print(f"thermal stub: {ref}.{num} ({netname}) toward ({dx:+d}, {dy:+d})")
                break
            for t in new:
                ku.remove(b, t)
        else:
            print(f"thermal stub: no clean stub for {ref}.{num} ({netname})")


def main(src, dst):
    d = D.build()
    L = LY.Layout(d)
    b = ku.load(src)
    # remove anything a previous postroute run added (outer-layer zones, unlocked stitching vias)
    for z in list(b.Zones()):
        if not z.GetIsRuleArea() and z.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
            ku.remove(b, z)
    ccr_copper(b, d)
    nets = ground_pours(b, L)
    stitch(b, nets)
    silk_text(b)
    place_refs(b)
    thermal_stubs(b, dst)
    ku.fill_zones(b)
    ku.save(b, dst)
    print("saved", dst)


if __name__ == "__main__":
    main(*sys.argv[1:3])
