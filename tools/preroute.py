"""Hand-designed copper for the high-current paths, plus keepouts, before autorouting.

Run:  /usr/bin/python3 tools/preroute.py routing/io_board_placed.kicad_pcb \
          routing/io_board_prerouted.kicad_pcb routing/io_board.dsn

Everything added here is locked so Freerouting treats it as fixed.

Current budget (README spec): 8 outputs x 2 A, 8 A total, 10 A input fuse.
  - VIN_RAW  J1.1 -> F1.1            5.0 mm F.Cu (10 A, ~12 mm long)
  - +24V     F1.2 -> C1+, D1 K       3.0 mm F.Cu, 9 x 0.8/0.4 vias into the In2 plane
  - GND      J1.2 THT into In1 (1.0 mm spokes); C1-, D1 A each 2 x 0.8/0.4 vias
  - OUTn     Qn tab -> Jn.2          2.5 mm F.Cu;  tab -> flyback anode 2.0 mm
  - +24V     flyback cathode         2 x 0.8/0.4 vias to In2
  - GND      Qn source               3 x 0.8/0.4 vias to In1 through a 1.0 mm stub
Layer types: In1 (GND) and In2 (+24V) are set to "power" so the router keeps signals
off the planes; F.Cu and B.Cu carry all signal routing.
"""
import sys

import pcbnew
from pcbnew import FromMM as mm

import kicad_util as ku


def output_channel(b, n):
    q, dfly, j = f"Q{n}", f"D{210 + n}", f"J{17 + n}"
    out = f"OUT{n}"
    tx, ty = ku.xy(ku.pad(b, q, 2, biggest=True).GetPosition())
    sx, sy = ku.xy(ku.pad(b, q, 3).GetPosition())          # source -> GND
    ax, ay = ku.xy(ku.pad(b, dfly, 2).GetPosition())        # flyback anode -> OUT
    kx, ky = ku.xy(ku.pad(b, dfly, 1).GetPosition())        # flyback cathode -> +24V
    jx, jy = ku.xy(ku.pad(b, j, 2).GetPosition())           # terminal OUT pin

    # drain tab -> output terminal, and tab -> flyback anode
    ku.track(b, out, [(jx, ty), (jx, jy)], 2.5)
    ku.track(b, out, [(tx + 1.0, ay), (ax, ay)], 2.0)
    # flyback cathode -> two vias into the +24V plane
    ku.track(b, "+24V", [(kx, ky), (kx, ky + 2.5)], 1.8)
    for dx in (-0.55, 0.55):
        ku.via(b, "+24V", kx + dx, ky + 2.5)
    # source -> three vias into the GND plane
    ku.track(b, "GND", [(sx, sy), (sx, sy - 3.55)], 1.0)
    ku.track(b, "GND", [(sx, sy - 2.35), (sx - 1.15, sy - 2.35)], 0.8)
    for vx, vy in ((sx, sy - 2.35), (sx, sy - 3.55), (sx - 1.15, sy - 2.35)):
        ku.via(b, "GND", vx, vy)


def power_entry(b):
    j11 = ku.xy(ku.pad(b, "J1", 1).GetPosition())
    f11 = ku.xy(ku.pad(b, "F1", 1).GetPosition())
    f12 = ku.xy(ku.pad(b, "F1", 2).GetPosition())
    c11 = ku.xy(ku.pad(b, "C1", 1).GetPosition())
    c12 = ku.xy(ku.pad(b, "C1", 2).GetPosition())
    d11 = ku.xy(ku.pad(b, "D1", 1).GetPosition())
    d12 = ku.xy(ku.pad(b, "D1", 2).GetPosition())

    # VIN_RAW: terminal -> fuse
    ku.track(b, "VIN_RAW", [(j11[0], f11[1]), j11], 5.0)

    # +24V: fuse -> bulk cap and TVS, stitched to In2
    xa = c11[0] + 0.45  # 173.2: centred on the overlap of C1+ and F1.2
    ku.track(b, "+24V", [(xa, f12[1]), (xa, c11[1])], 3.0)
    ku.track(b, "+24V", [f12, (f12[0] + 2.8, d11[1]), d11], 3.0)
    for y in (104.0, 106.0, 108.0):
        for x in (xa - 0.75, xa + 0.75):
            ku.via(b, "+24V", x, y)
    for x in (178.5, 180.5, 182.5):
        ku.via(b, "+24V", x, d11[1])

    # GND: cap and TVS returns into In1
    ku.track(b, "GND", [c12, (c12[0], c12[1] + 2.8)], 2.0)
    for dx in (-0.75, 0.75):
        ku.via(b, "GND", c12[0] + dx, c12[1] + 2.8)
    ku.track(b, "GND", [d12, (d12[0], d12[1] - 3.2)], 2.0)
    for dx in (-0.75, 0.75):
        ku.via(b, "GND", d12[0] + dx, d12[1] - 3.2)


def adc_ground(b):
    """ADS1115 GND (pin 3, and ADDR pin 1 on U3 = 0x48) to a via under the MSOP body.

    Left to itself the router escapes pin 3 outward between the analog inputs and has to
    neck the neighbouring AIN traces down to squeeze past; routing it inward keeps the
    0.5 mm-pitch side free for AIN0/AIN1/ALERT/ADDR.
    """
    for ref in ("U3", "U4", "U5", "U6"):
        cx, cy = ku.xy(b.FindFootprintByReference(ref).GetPosition())
        p3x, p3y = ku.xy(ku.pad(b, ref, 3).GetPosition())
        ku.track(b, "GND", [(p3x, p3y), (cx, cy)], 0.3)
        ku.via(b, "GND", cx, cy, d=0.6, drill=0.3)
        if ku.pad(b, ref, 1).GetNetname() == "GND":
            p1x, p1y = ku.xy(ku.pad(b, ref, 1).GetPosition())
            ku.track(b, "GND", [(p1x, p1y), (cx - 0.6, p1y), (cx - 0.6, cy)], 0.3)


def thermal_overrides(b):
    """Wider plane spokes on the THT pins that carry amps into a plane."""
    pads = [ku.pad(b, "J1", 2)] + [ku.pad(b, f"J{17 + n}", 1) for n in range(1, 9)]
    for p in pads:
        # (the gap override takes a const std::optional& that SWIG can't build; the
        # planes' own 0.4 mm gap is fine)
        p.SetLocalThermalSpokeWidthOverride(mm(1.0))


def keepouts(b):
    cu = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
    # M3 heads/standoffs: 7 mm copper-free circle on every layer
    for ref in ("H1", "H2", "H3", "H4"):
        fp = b.FindFootprintByReference(ref)
        cx, cy = ku.xy(fp.GetPosition())
        ku.rule_area(b, f"{ref}_keepout", ku.circle_pts(cx, cy, 3.5), cu)
    # Pico is soldered flat by its castellations: keep F.Cu tracks/vias/pour away from
    # its underside test pads (TP1-TP6), i.e. between the two pin rows.
    pico = b.FindFootprintByReference("U2")
    xs, ys = [], []
    for p in pico.Pads():
        x, y = ku.xy(p.GetPosition())
        xs.append(x)
        ys.append(y)
    y_top, y_bot = min(ys) + 1.4, max(ys) - 1.4     # inside the pad rows
    x0 = max(0.6, min(xs) - 1.0)
    x1 = max(xs) + 1.0
    ku.rule_area(b, "pico_underside", [(x0, y_top), (x1, y_top), (x1, y_bot), (x0, y_bot)],
                 [pcbnew.F_Cu])


def fix_placement(b):
    """Placement corrections found while routing."""
    # C2 (1206, 1.6 mm tall) sat 0.3 mm under the R-78C body outline (U1 is 11.6 x 8.5 mm
    # standing SIP); move it clear of the module.
    c2 = b.FindFootprintByReference("C2")
    c2.SetPosition(ku.P(57.0, 57.8))


def main(src, dst, dsn=None):
    b = ku.load(src)
    # start clean: remove any tracks/vias and non-plane zones from earlier runs
    for t in list(b.GetTracks()):
        b.Remove(t)
    for z in list(b.Zones()):
        if z.GetIsRuleArea() or z.GetLayer() not in (pcbnew.In1_Cu, pcbnew.In2_Cu):
            b.Remove(z)

    b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    b.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    for z in b.Zones():
        z.SetZoneName(f"{z.GetNetname()}_plane")
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)

    fix_placement(b)
    for n in range(1, 9):
        output_channel(b, n)
    power_entry(b)
    adc_ground(b)
    thermal_overrides(b)
    keepouts(b)

    ku.fill_zones(b)
    ku.save(b, dst)
    print("saved", dst, "tracks+vias:", len(b.GetTracks()), "zones:", len(b.Zones()))
    if dsn:
        ok = pcbnew.ExportSpecctraDSN(b, dsn)
        print("exported", dsn, ok)


if __name__ == "__main__":
    main(*sys.argv[1:4])
