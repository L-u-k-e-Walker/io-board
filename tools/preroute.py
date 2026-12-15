"""Hand-designed copper for the high-current paths, plus keepouts, before autorouting.

Run:  /usr/bin/python3 tools/preroute.py routing/io_board_placed.kicad_pcb \
          routing/io_board_prerouted.kicad_pcb routing/io_board.dsn

Everything added here is locked so Freerouting treats it as fixed. The output channels and the
power entry keep rev A's proven geometry (same parts, same relative placement).

Current budget: 8 outputs x 2 A, 10 A input fuse; sensor supplies 8 x 0.1 A; loops 8 x 30 mA.
  - VIN_RAW  J1.1 -> F1.1            5.0 mm F.Cu (10 A, ~12 mm long)
  - +24V     F1.2 -> C1+, D1 K       3.0 mm F.Cu, 9 x 0.8/0.4 vias into the In2 plane
  - GND      J1.2 THT into In1 (1.0 mm spokes); C1-, D1 A each 2 x 0.8/0.4 vias
  - OUTn     Qn tab -> Jn.2          2.5 mm F.Cu;  tab -> flyback anode 2.0 mm
  - +24V     flyback cathode         2 x 0.8/0.4 vias to In2
  - GND      Qn source               3 x 0.8/0.4 vias to In1 through a 1.0 mm stub
Layer types: In1 (GND | GND_ISO) and In2 (+24V | +3V3_ISO) are "power" layers, so the router
keeps signals on F.Cu and B.Cu. The isolation-barrier keepout from gen_board.py is kept.
"""
import sys

import pcbnew
from pcbnew import FromMM as mm

import design as D
import kicad_util as ku
import layout as LY

KEEP_RULE_AREAS = {"isolation_barrier"}


def output_channel(b, n):
    q, dfly, j = f"Q{400 + n}", f"D{400 + n}", f"J{400 + n}"
    out = f"/OUT{n}"
    tx, ty = ku.xy(ku.pad(b, q, 2, biggest=True).GetPosition())
    sx, sy = ku.xy(ku.pad(b, q, 3).GetPosition())          # source -> GND
    ax, ay = ku.xy(ku.pad(b, dfly, 2).GetPosition())        # flyback anode -> OUT
    kx, ky = ku.xy(ku.pad(b, dfly, 1).GetPosition())        # flyback cathode -> +24V
    jx, jy = ku.xy(ku.pad(b, j, 2).GetPosition())           # terminal OUT pin

    ku.track(b, out, [(jx, ty), (jx, jy)], 2.5)             # drain tab -> output terminal
    ku.track(b, out, [(tx + 1.0, ay), (ax, ay)], 2.0)       # tab -> flyback anode
    ku.track(b, "/+24V", [(kx, ky), (kx, ky + 2.5)], 1.8)   # flyback cathode -> +24V plane
    for dx in (-0.55, 0.55):
        ku.via(b, "/+24V", kx + dx, ky + 2.5)
    ku.track(b, "/GND", [(sx, sy), (sx, sy - 3.55)], 1.0)   # source -> three vias into GND
    ku.track(b, "/GND", [(sx, sy - 2.35), (sx - 1.15, sy - 2.35)], 0.8)
    for vx, vy in ((sx, sy - 2.35), (sx, sy - 3.55), (sx - 1.15, sy - 2.35)):
        ku.via(b, "/GND", vx, vy)


def power_entry(b):
    """Rev A's power entry, translated: same parts at the same offsets from J1 pin 1."""
    j11 = ku.xy(ku.pad(b, "J1", 1).GetPosition())
    ox, oy = j11[0] - 168.0, j11[1] - 125.5                 # rev A had J1.1 at (168.0, 125.5)
    f11 = ku.xy(ku.pad(b, "F1", 1).GetPosition())
    f12 = ku.xy(ku.pad(b, "F1", 2).GetPosition())
    c11 = ku.xy(ku.pad(b, "C1", 1).GetPosition())
    c12 = ku.xy(ku.pad(b, "C1", 2).GetPosition())
    d11 = ku.xy(ku.pad(b, "D1", 1).GetPosition())
    d12 = ku.xy(ku.pad(b, "D1", 2).GetPosition())

    ku.track(b, "/VIN_RAW", [(j11[0], f11[1]), j11], 5.0)
    xa = c11[0] + 0.45
    ku.track(b, "/+24V", [(xa, f12[1]), (xa, c11[1])], 3.0)
    ku.track(b, "/+24V", [f12, (f12[0] + 2.8, d11[1]), d11], 3.0)
    for y in (104.0, 106.0, 108.0):
        for x in (xa - 0.75, xa + 0.75):
            ku.via(b, "/+24V", x, y + oy)
    for x in (178.5, 180.5, 182.5):
        ku.via(b, "/+24V", x + ox, d11[1])

    ku.track(b, "/GND", [c12, (c12[0], c12[1] + 2.8)], 2.0)
    for dx in (-0.75, 0.75):
        ku.via(b, "/GND", c12[0] + dx, c12[1] + 2.8)
    ku.track(b, "/GND", [d12, (d12[0], d12[1] - 3.2)], 2.0)
    for dx in (-0.75, 0.75):
        ku.via(b, "/GND", d12[0] + dx, d12[1] - 3.2)


def adc_ground(b, d):
    """ADS1115 GND (pin 3, and ADDR pin 1 on the 0x48 part) to a via under the MSOP body.

    Left to itself the router escapes pin 3 outward between the analog inputs and has to neck
    the neighbouring AIN traces to squeeze past; routing it inward keeps that side free.
    The stub is 0.24 mm wide: it runs between the 0.35 mm pads of pins 2 and 4 (0.5 mm pitch),
    and 0.24 mm leaves the 0.2 mm track-to-pad clearance (0.3 mm would leave 0.175 mm).
    """
    for a in d.adcs:
        ref = a["ref"]
        cx, cy = ku.xy(b.FindFootprintByReference(ref).GetPosition())
        p3x, p3y = ku.xy(ku.pad(b, ref, 3).GetPosition())
        ku.track(b, "/GND", [(p3x, p3y), (cx, cy)], 0.24)
        ku.via(b, "/GND", cx, cy, d=0.6, drill=0.3)
        if ku.pad(b, ref, 1).GetNetname() == "/GND":
            p1x, p1y = ku.xy(ku.pad(b, ref, 1).GetPosition())
            ku.track(b, "/GND", [(p1x, p1y), (cx - 0.6, p1y), (cx - 0.6, cy)], 0.24)


def thermal_overrides(b, d):
    """Wider plane spokes on the THT pins that carry amps into a plane."""
    pads = [ku.pad(b, "J1", 2)] + [ku.pad(b, f"J{400 + n}", 1) for n in range(1, d.n_out + 1)]
    for p in pads:
        p.SetLocalThermalSpokeWidthOverride(mm(1.0))


def keepouts(b):
    cu = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
    for ref in ("H1", "H2", "H3", "H4"):            # M3 heads / standoffs: 7 mm copper-free circle
        cx, cy = ku.xy(b.FindFootprintByReference(ref).GetPosition())
        ku.rule_area(b, f"{ref}_keepout", ku.circle_pts(cx, cy, 3.5), cu)
    # The Pico is soldered flat by its castellations: no F.Cu between its pin rows (test pads).
    pico = b.FindFootprintByReference("U1")
    xs, ys = zip(*(ku.xy(p.GetPosition()) for p in pico.Pads()))
    if (max(ys) - min(ys)) > (max(xs) - min(xs)):     # pin rows run vertically
        x0, x1, y0, y1 = min(xs) + 1.4, max(xs) - 1.4, max(0.6, min(ys) - 1.0), max(ys) + 1.0
    else:                                             # rows run horizontally (USB at an edge)
        w = ku.xy(b.GetBoardEdgesBoundingBox().GetEnd())[0]
        x0, x1, y0, y1 = max(0.6, min(xs) - 1.0), min(w - 0.6, max(xs) + 1.0), min(ys) + 1.4, max(ys) - 1.4
    ku.rule_area(b, "pico_underside", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [pcbnew.F_Cu])


def main(src, dst, dsn=None):
    d = D.build()
    b = ku.load(src)
    for t in list(b.GetTracks()):
        b.Remove(t)
    for z in list(b.Zones()):
        if z.GetIsRuleArea() and z.GetZoneName() in KEEP_RULE_AREAS:
            continue
        if z.GetIsRuleArea() or z.GetLayer() not in (pcbnew.In1_Cu, pcbnew.In2_Cu):
            b.Remove(z)
    b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    b.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    for z in b.Zones():
        if not z.GetIsRuleArea():
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)

    for n in range(1, d.n_out + 1):
        output_channel(b, n)
    power_entry(b)
    adc_ground(b, d)
    thermal_overrides(b, d)
    keepouts(b)

    ku.fill_zones(b)
    ku.save(b, dst)
    print("saved", dst, "tracks+vias:", len(b.GetTracks()), "zones:", len(b.Zones()))
    if dsn:
        ok = pcbnew.ExportSpecctraDSN(b, dsn)
        print("exported", dsn, ok)


if __name__ == "__main__":
    main(*sys.argv[1:4])
