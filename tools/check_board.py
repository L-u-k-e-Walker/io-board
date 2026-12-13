"""Assembly-oriented checks that KiCad's DRC does not make.

Run:  /usr/bin/python3 tools/check_board.py BOARD.kicad_pcb

  * vias inside or touching SMD pads (solder wicking / tombstoning at reflow)
  * tracks narrower than their net class (Freerouting can neck traces down)
  * tracks below the 0.127 mm (5 mil) MacroFab standard minimum
"""
import sys

import pcbnew

import kicad_util as ku


def main(path):
    b = ku.load(path)
    ds = b.GetDesignSettings()
    smd = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                smd.append(p)
    bad_vias = []
    for v in b.GetTracks():
        if v.GetClass() != "PCB_VIA":
            continue
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            vs = v.GetEffectiveShape(layer)
            for p in smd:
                if not p.IsOnLayer(layer):
                    continue
                if p.GetEffectiveShape(layer).Collide(vs, 0):
                    bad_vias.append((v, p))
    for v, p in bad_vias:
        x, y = ku.xy(v.GetPosition())
        print(f"VIA-IN/TOUCHING-PAD  via {v.GetNetname()} at ({x:.2f},{y:.2f}) "
              f"-> {p.GetParentFootprint().GetReference()}.{p.GetNumber()}")
    narrow = []
    for t in b.GetTracks():
        if t.GetClass() != "PCB_TRACK":
            continue
        nc = ds.m_NetSettings.GetEffectiveNetClass(t.GetNetname())
        w = t.GetWidth()
        if w < pcbnew.FromMM(0.127) or w < nc.GetTrackWidth():
            narrow.append(t)
            sx, sy = ku.xy(t.GetStart())
            ex, ey = ku.xy(t.GetEnd())
            print(f"NARROW  {t.GetNetname():10s} {pcbnew.ToMM(w):.3f} mm (class "
                  f"{pcbnew.ToMM(nc.GetTrackWidth()):.2f}) len {pcbnew.ToMM(t.GetLength()):.2f} mm "
                  f"{t.GetLayerName()} ({sx:.2f},{sy:.2f})-({ex:.2f},{ey:.2f})")
    print(f"summary: {len(bad_vias)} via/pad contacts, {len(narrow)} narrow track segments")
    return len(bad_vias), narrow


if __name__ == "__main__":
    main(sys.argv[1])
