"""Generate the placed (unrouted) board from the design model and the schematic's netlist.

Run:  /usr/bin/python3 tools/gen_board.py            -> routing/io_board_placed.kicad_pcb

  * footprints from the KiCad 10 libraries (IOB.pretty for the Pico), placed by tools/layout.py
  * every pad gets the net KiCad's own netlist export of io_board.kicad_sch gives its pin, so the
    board matches the schematic by construction (schematic parity)
  * MPN / Manufacturer fields from the model (hidden), board-only mounting holes and fiducials
  * 4-layer stackup: In1 = GND (main) | GND_ISO (island), In2 = +24V (main) | +3V3_ISO (island)
  * the isolation barrier: a copper-free strip on every layer around the thermocouple island
  * outline, silkscreen labels for every terminal, and section titles
"""
import pathlib
import sys

import pcbnew
from pcbnew import FromMM as mm

import design as D
import gen_schematic as GS
import kicad_util as ku
import layout as LY

ROOT = D.ROOT
OUT = ROOT / "routing" / "io_board_placed.kicad_pcb"
SYS_FP = pathlib.Path("/usr/share/kicad/footprints")
CU = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]


def load_fp(fpid):
    lib, name = fpid.split(":")
    path = ROOT / "IOB.pretty" if lib == "IOB" else SYS_FP / f"{lib}.pretty"
    fp = pcbnew.FootprintLoad(str(path), name)
    if fp is None:
        sys.exit(f"footprint not found: {fpid}")
    fp.SetFPIDAsString(fpid)
    return fp


def text(b, s, x, y, size=1.0, layer=pcbnew.F_SilkS, angle=0, thick=None, bold=False, justify=None):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s)
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(thick if thick else max(0.15, size * 0.15)))
    t.SetBold(bold)
    if justify == "left":
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    elif justify == "right":
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
    t.SetPosition(ku.P(x, y))
    t.SetTextAngleDegrees(angle)
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    b.Add(t)
    return t


def keep_on_board(t, W, margin=1.5):
    """Slide a horizontal text along x so it stays `margin` mm inside the board edges."""
    bb = t.GetBoundingBox()
    x0, x1 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetRight())
    shift = max(0.0, margin - x0) - max(0.0, x1 - (W - margin))
    if shift:
        t.Move(ku.P(shift, 0))


def line(b, a, c, w=0.15, layer=pcbnew.F_SilkS):
    s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(ku.P(*a))
    s.SetEnd(ku.P(*c))
    s.SetWidth(mm(w))
    s.SetLayer(layer)
    b.Add(s)
    return s


def arc(b, start, mid, end, w=0.1, layer=pcbnew.Edge_Cuts):
    s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_ARC)
    s.SetArcGeometry(ku.P(*start), ku.P(*mid), ku.P(*end))
    s.SetWidth(mm(w))
    s.SetLayer(layer)
    b.Add(s)


def outline(b, L):
    W, H, r = L.W, L.H, LY.CORNER_R
    k = r * (1 - 2 ** -0.5)
    line(b, (r, 0), (W - r, 0), 0.1, pcbnew.Edge_Cuts)
    line(b, (W, r), (W, H - r), 0.1, pcbnew.Edge_Cuts)
    line(b, (W - r, H), (r, H), 0.1, pcbnew.Edge_Cuts)
    line(b, (0, H - r), (0, r), 0.1, pcbnew.Edge_Cuts)
    arc(b, (W - r, 0), (W - k, k), (W, r))
    arc(b, (W, H - r), (W - k, H - k), (W - r, H))
    arc(b, (r, H), (k, H - k), (0, H - r))
    arc(b, (0, r), (k, k), (r, 0))


def add_parts(b, d, L, pin_net):
    nets = {}

    def net(name):
        if name not in nets:
            n = pcbnew.NETINFO_ITEM(b, name)
            b.Add(n)
            nets[name] = n
        return nets[name]

    for name in sorted(set(pin_net.values())):
        net(name)
    for p in d.parts:
        fp = load_fp(p.footprint)
        fp.SetReference(p.ref)
        fp.SetValue(p.value)
        for k, v in (("MPN", p.mpn), ("Manufacturer", p.mfr), ("Description", p.desc)):
            fp.SetField(k, v)
            f = fp.GetField(k)
            f.SetVisible(False)
            f.SetLayer(pcbnew.F_Fab)
        x, y, rot = L.pos[p.ref]
        fp.SetPosition(ku.P(x, y))
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            num = pad.GetNumber()
            if not num:
                continue                         # paste-only sub-pads (DPAK)
            if (p.ref, num) in pin_net:
                pad.SetNet(net(pin_net[(p.ref, num)]))
            elif num != "MP":
                sys.exit(f"{p.ref} pad {num}: not in the schematic netlist")
        b.Add(fp)
    return nets


def board_only(b, fpid, ref, x, y):
    fp = load_fp(fpid)
    fp.SetReference(ref)
    fp.SetPosition(ku.P(x, y))
    fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM
                     | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    fp.Reference().SetVisible(False)
    b.Add(fp)


def planes(b, L):
    main = L.main_poly()
    ku.copper_zone(b, "/GND", pcbnew.In1_Cu, main, name="GND_plane", clearance=0.3)
    ku.copper_zone(b, "/+24V", pcbnew.In2_Cu, main, name="+24V_plane", clearance=0.3)
    if L.has_iso:
        iso = L.iso_rect()
        ku.copper_zone(b, "/GND_ISO", pcbnew.In1_Cu, iso, name="GND_ISO_plane", clearance=0.3)
        ku.copper_zone(b, "/+3V3_ISO", pcbnew.In2_Cu, iso, name="+3V3_ISO_plane", clearance=0.3)
        ku.rule_area(b, "isolation_barrier", L.barrier_poly(), CU)


def silkscreen(b, d, L):
    yb = L.term_y_bot
    for i, cx in enumerate(L.cur_x, 1):                  # pin 2 = LOOP+ (left), pin 1 = SIG- (right)
        text(b, f"I{i}", cx, 11.88, 0.80)
        text(b, "+", cx - 2.54, 11.88, 0.90, thick=0.16)
        text(b, "-", cx + 2.54, 11.88, 0.90, thick=0.16)
    for i, cx in enumerate(L.volt_x, 1):                 # pins left to right: GND, SIG, +24V
        text(b, "GND", cx - 5.08, 12.2, 0.8)
        text(b, "SIG", cx, 12.2, 0.8)
        text(b, "+24V", cx + 5.08, 12.2, 0.8)
        text(b, f"V{i}", cx - 2.54, 13.9, 1.0)
    for i, cx in enumerate(L.tc_x, 1):                   # pin 1 = TC- (left), pin 2 = TC+ (right)
        text(b, f"TC{i}", cx, yb - 7.1, 1.0)
        text(b, "-", cx - 2.54, yb - 7.1, 1.2, thick=0.2)
        text(b, "+", cx + 2.54, yb - 7.1, 1.2, thick=0.2)
    for i, cx in enumerate(L.out_x, 1):                  # pin 1 = +24V (left), pin 2 = OUT (right)
        text(b, f"OUT{i}", cx, yb - 7.1, 1.0)
        text(b, "+24V  SW", cx, yb - 8.7, 0.8)
    j1 = L.j1_cx
    text(b, "24 VDC IN (10 A FUSE)", j1, yb - 7.1, 1.0)
    text(b, "+24V   GND", j1, yb - 8.7, 0.8)
    # section titles
    titles = []
    # with fewer than four columns the long titles overhang their channels: the pin legends
    # at the terminals already say what each pin is
    if L.cur_x:
        t = "4-20 mA INPUTS  (+ LOOP+ / - SIG-)" if len(L.cur_x) >= 4 else "4-20 mA INPUTS"
        titles.append(text(b, t, (L.cur_x[0] + L.cur_x[-1]) / 2, 50.0, 1.1))
    if L.volt_x:
        t = ("0-10 V INPUTS  (GND / SIG / +24V SENSOR SUPPLY, 100 mA EACH)" if len(L.volt_x) >= 4
             else "0-10 V INPUTS")
        titles.append(text(b, t, (L.volt_x[0] + L.volt_x[-1]) / 2, 33.0, 1.1))
    if L.out_x:
        titles.append(text(b, "24 V OUTPUTS  (LOW-SIDE SWITCH, 2 A EACH)",
                           (L.out_x[0] + L.out_x[-1]) / 2, 113.0 - L.dy, 1.1))
    for t in titles:                          # with only a channel or two, a centred title can overhang
        keep_on_board(t, L.W)
    if L.has_iso:
        bx, by = L.barrier_x, L.barrier_y
        e = LY.BARRIER_W / 2 - 0.3            # silk lines just inside the copper-free strip
        if bx >= 50.0:                        # a narrow island has no room for its title
            text(b, "THERMOCOUPLES (ISOLATED)", bx - 18.0, 117.5 - L.dy, 1.1)
        # the isolators straddle the strip: break the horizontal lines around their bodies
        gaps = sorted((L.pos[r][0] - w, L.pos[r][0] + w) for r in L.pos if r.startswith("U60")
                      for w in [7.0 if r == "U601" else 5.8])
        for s in (-1, 1):                     # s = -1: main side edge, s = +1: island side edge
            corner = (bx - s * e, by + s * e)
            x0 = 1.0
            for g0, g1 in gaps:
                line(b, (x0, by + s * e), (g0, by + s * e), 0.15)
                x0 = g1
            line(b, (x0, by + s * e), corner, 0.15)
            line(b, corner, (bx - s * e, L.H - 1.0), 0.15)
        # label the strip where no isolator straddles it
        free_lo, free_hi = max(L.pos[r][0] for r in L.pos if r.startswith("U60")) + 6.0, bx - 2.0
        if free_hi - free_lo >= 16.0:
            text(b, "ISOLATION BARRIER", min(76.0, (free_lo + free_hi) / 2), by, 0.9)
        text(b, "ISO", L.pos["D601"][0], L.pos["D601"][1] - 1.9, 0.8)
    text(b, "24V", L.pos["D3"][0] - 3.2, L.pos["D3"][1], 0.8)
    if d.qwiic:
        x, y, _ = L.pos["J501"]
        text(b, "QWIIC I2C", x - 5.2, y, 0.8, angle=90)
    # board title: in the compact plan, under the Pico group; otherwise right of the Pico
    tx, ty = (L.W - 34.0, 52.0) if L.compact else (L.W - 40.0, 82.0)
    text(b, f"IO-BOARD  REV {d.rev}", tx, ty, 2.0, bold=True)
    text(b, d.title.replace(" I/O Board (Pico USB)", ""), tx, ty + 4.0, 0.9)
    edge = "right" if L.compact else "left"
    text(b, f"Raspberry Pi Pico  -  USB at the {edge} edge", tx, ty + 6.2, 0.9)


def main():
    d = D.build()
    L = LY.Layout(d)
    pin_net = GS.netlist_pins()
    b = pcbnew.CreateEmptyBoard()
    b.SetCopperLayerCount(4)
    tb = b.GetTitleBlock()
    tb.SetTitle(d.title)
    tb.SetRevision(d.rev)
    tb.SetDate(__import__("datetime").date.today().isoformat())
    tb.SetComment(0, "Generated from board.toml by tools/gen_board.py")
    outline(b, L)
    nets = add_parts(b, d, L, pin_net)
    for i, (x, y) in enumerate(L.holes(), 1):
        board_only(b, "MountingHole:MountingHole_3.2mm_M3", f"H{i}", x, y)
    for i, (x, y) in enumerate(L.fiducials(), 1):
        board_only(b, "Fiducial:Fiducial_1mm_Mask2mm", f"FID{i}", x, y)
    planes(b, L)
    silkscreen(b, d, L)
    OUT.parent.mkdir(exist_ok=True)
    ku.save(b, OUT)
    print(f"placed board {L.W:.0f} x {L.H:.0f} mm: {len(d.parts)} parts, {len(nets)} nets -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
