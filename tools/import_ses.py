"""Import a Freerouting session into the pre-routed board and refill the planes.

Run:  /usr/bin/python3 tools/import_ses.py routing/io_board_prerouted.kicad_pcb \
          routing/io_board.ses routing/io_board_routed.kicad_pcb
"""
import sys

import pcbnew

import kicad_util as ku


def summary(b, tag):
    tr = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    vi = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    locked = sum(1 for t in b.GetTracks() if t.IsLocked())
    conn = b.GetConnectivity()
    conn.RecalculateRatsnest()
    print(f"{tag}: {len(tr)} tracks, {len(vi)} vias, {locked} locked, "
          f"unrouted {conn.GetUnconnectedCount(False)}")


def key(t):
    # PCB_VIA::GetWidth() needs a layer in KiCad 10 (padstacks); vias here are uniform.
    w = t.GetWidth(pcbnew.F_Cu) if t.GetClass() == "PCB_VIA" else t.GetWidth()
    return (t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, w, t.GetLayer())


def main(src, ses, dst):
    b = ku.load(src)
    summary(b, "before")
    locked = {key(t) for t in b.GetTracks() if t.IsLocked()}
    if not pcbnew.ImportSpecctraSES(b, ses):
        raise SystemExit("SES import failed")
    # KiCad rebuilds every track/via from the session; restore the lock on the
    # hand-placed power copper so later interactive edits don't drag it around.
    relocked = 0
    for t in b.GetTracks():
        if key(t) in locked:
            t.SetLocked(True)
            relocked += 1
    print(f"re-locked {relocked} of {len(locked)} pre-routed items")
    ku.fill_zones(b)
    summary(b, "after")
    ku.save(b, dst)


if __name__ == "__main__":
    main(*sys.argv[1:4])
