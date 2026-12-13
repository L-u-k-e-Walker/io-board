"""Finishing pass after autorouting: thermal copper, ground pours, stitching, silkscreen.

Run:  /usr/bin/python3 tools/postroute.py routing/io_board_routed.kicad_pcb io_board.kicad_pcb

1. CCR tab copper. In a shorted or miswired loop one NSI45030AZ drops ~20 V at 30 mA
   (~0.6 W). onsemi gives RthJA 131 C/W with 100 mm^2 of 1 oz copper on the cathode tab,
   so each tab (LOOPn on D101-116, SHn on D121-136) gets a solid-connected F.Cu zone of
   about that size (~110 mm^2 LOOP side, ~75 mm^2 SH side, plus the tab itself).
2. GND pours on F.Cu and B.Cu (thermal-relief pads, islands removed), stitched to the
   In1 plane with vias wherever both pours have room.
3. Silkscreen: mirror the back-side "- +" loop polarity text (it was unmirrored, which
   put "-" next to LOOP+), add front "+"/"-" at every input terminal, drop a duplicate
   "USB" label, hide mounting-hole refs, 0.15 mm text strokes, and re-place every
   reference designator clear of pads, vias, other silk and the board edge.
"""
import math
import sys

import pcbnew
from pcbnew import FromMM as mm

import kicad_util as ku

SILK_TEXT_W = 0.15


# ---------------------------------------------------------------- copper
def ccr_copper(b):
    for k in range(16):
        for ref, ylo, yhi in ((f"D{101 + k}", 7.0, 18.4), (f"D{121 + k}", 27.2, 34.8)):
            tab = ku.pad(b, ref, 2, biggest=True)
            tx, _ = ku.xy(tab.GetPosition())
            # 10 mm of the 11 mm channel pitch; neighbouring tab zones stay 1 mm apart
            pts = [(tx - 4.8, ylo), (tx + 5.2, ylo), (tx + 5.2, yhi), (tx - 4.8, yhi)]
            ku.copper_zone(b, tab.GetNetname(), pcbnew.F_Cu, pts, priority=10, clearance=0.3,
                           connection=pcbnew.ZONE_CONNECTION_FULL, name=f"{ref}_tab")


def ground_pours(b):
    bb = b.GetBoardEdgesBoundingBox()
    x0, y0 = pcbnew.ToMM(bb.GetX()) + 0.45, pcbnew.ToMM(bb.GetY()) + 0.45
    x1, y1 = pcbnew.ToMM(bb.GetRight()) - 0.45, pcbnew.ToMM(bb.GetBottom()) - 0.45
    rect = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        ku.copper_zone(b, "GND", layer, rect, priority=0, clearance=0.3, min_width=0.25,
                       connection=pcbnew.ZONE_CONNECTION_THERMAL, spoke=0.5, gap=0.3,
                       name=f"GND_{b.GetLayerName(layer).split('.')[0]}")


def stitch(b, pitch=7.0, via_d=0.6, drill=0.3, pad_clear=0.3):
    """GND vias on a grid wherever F.Cu and B.Cu GND fill both cover the via + margin."""
    ku.fill_zones(b)
    pours = [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetNetname() == "GND"
             and z.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu)]
    pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    bb = b.GetBoardEdgesBoundingBox()
    r_need = via_d / 2 + 0.25
    added = 0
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
                c = ku.P(x, y)
                circ = pcbnew.SHAPE_CIRCLE(c, mm(via_d / 2))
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
                vias.append(ku.via(b, "GND", x, y, d=via_d, drill=drill, locked=False))
                added += 1
            x += pitch
        y += pitch
    print(f"stitching vias added: {added}")


# ---------------------------------------------------------------- silkscreen
def silk_labels(b):
    for d in list(b.GetDrawings()):
        if d.GetClass() != "PCB_TEXT":
            continue
        if d.GetLayer() == pcbnew.B_SilkS and not d.IsMirrored():
            d.SetMirrored(True)               # reads "- +" from the back, "-" at IN, "+" at LOOP
        if d.GetLayer() == pcbnew.F_SilkS and d.GetText() == "USB":
            b.Remove(d)                       # the Pico footprint already prints "USB"
            continue
        if d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            d.SetTextThickness(max(d.GetTextThickness(), mm(SILK_TEXT_W)))
    # front polarity at each 4-20 mA terminal: LOOPn (pin 2) is +, INn (pin 1) is -
    for n in range(16):
        j = f"J{2 + n}"
        lx, _ = ku.xy(ku.pad(b, j, 2).GetPosition())
        ix, _ = ku.xy(ku.pad(b, j, 1).GetPosition())
        for txt, x in (("+", lx), ("-", ix)):
            t = pcbnew.PCB_TEXT(b)
            t.SetText(txt)
            t.SetLayer(pcbnew.F_SilkS)
            t.SetPosition(ku.P(x, 12.3))
            t.SetTextSize(pcbnew.VECTOR2I(mm(1.2), mm(1.2)))
            t.SetTextThickness(mm(0.2))
            b.Add(t)
    for ref in ("H1", "H2", "H3", "H4"):
        b.FindFootprintByReference(ref).Reference().SetVisible(False)


class Obstacles:
    """Silkscreen collision model on a coarse grid (exact test uses KiCad shapes)."""
    CELL = mm(4)

    def __init__(self):
        self.grid = {}

    def _cells(self, box):
        for ix in range(box.GetX() // self.CELL, box.GetRight() // self.CELL + 1):
            for iy in range(box.GetY() // self.CELL, box.GetBottom() // self.CELL + 1):
                yield ix, iy

    def add(self, box, shape, clearance, tag=None):
        item = (box, shape, clearance, tag)
        for c in self._cells(box):
            self.grid.setdefault(c, []).append(item)

    def hits(self, box, shape, ignore=None):
        seen = set()
        for c in self._cells(box):
            for item in self.grid.get(c, ()):
                if id(item) in seen:
                    continue
                seen.add(id(item))
                obox, oshape, clr, tag = item
                if ignore is not None and tag is ignore:
                    continue
                grown = pcbnew.BOX2I(obox.GetPosition(), obox.GetSize())
                grown.Inflate(clr)
                if not grown.Intersects(box):
                    continue
                if oshape is None or shape.Collide(oshape, clr):
                    return True
        return False


def build_obstacles(b, skip_refs):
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
        for f in (fp.Value(),):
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
    obs = build_obstacles(b, set())
    unplaced = []
    # big parts first: they have fewer good spots
    fps.sort(key=lambda f: -f.GetCourtyard(pcbnew.F_CrtYd).Area() if f.GetCourtyard(pcbnew.F_CrtYd).OutlineCount() else 0)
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
    print(f"references placed: {len(fps) - len(unplaced)}, hidden (no clean spot): {unplaced}")


def main(src, dst):
    b = ku.load(src)
    # remove anything a previous postroute run added (zones other than planes/keepouts, stitching)
    for z in list(b.Zones()):
        if not z.GetIsRuleArea() and z.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
            b.Remove(z)
    ccr_copper(b)
    ground_pours(b)
    stitch(b)
    silk_labels(b)
    place_refs(b)
    ku.fill_zones(b)
    ku.save(b, dst)
    print("saved", dst)


if __name__ == "__main__":
    main(*sys.argv[1:3])
