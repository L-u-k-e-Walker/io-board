"""Repair track segments that Freerouting necked down below their net-class width.

Run:  /usr/bin/python3 tools/fix_necks.py IN.kicad_pcb OUT.kicad_pcb

Freerouting 2.6 sometimes necks a trace to 0.125-0.15 mm where it enters a 0.5 mm-pitch
ADS1115 pin slightly off the pad axis. 0.125 mm (4.9 mil) is under MacroFab's 5 mil
standard. For each necked run this script:
  1. follows the run (plus any short full-width pieces) to the pad it feeds,
  2. replaces that stretch with  anchor -> 45 deg jog onto the pad axis -> pad centre,
  3. tries widths (class, 0.20, 0.15 mm) and keeps the first that adds no DRC error.
If nothing passes, the original copper is restored and the run is reported.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

import pcbnew

import kicad_util as ku

FLOOR = 0.15


def drc(board_path):
    with tempfile.TemporaryDirectory() as td:
        rpt = pathlib.Path(td) / "drc.json"
        subprocess.run(["kicad-cli", "pcb", "drc", "--refill-zones", "--format", "json", "-o", str(rpt),
                        str(board_path)], check=True, capture_output=True)
        d = json.loads(rpt.read_text())
    errs = set()
    for v in d["violations"]:
        if v["severity"] == "error" and v["type"] not in ("courtyards_overlap", "track_width"):
            errs.add((v["type"], tuple(sorted(i["description"] for i in v["items"]))))
    return errs, len(d["unconnected_items"])


def remove(b, item):
    """Take an item off the board but never free it: pcbnew can keep internal pointers to a
    removed track, and freeing it (Python owns it after Remove) leads to crashes later on."""
    b.Remove(item)
    item.thisown = False


def key(p):
    return (p.x, p.y)


def uid(item):
    # SWIG hands out a fresh proxy object per GetTracks() call, so id() is useless here.
    return item.m_Uuid.AsString()


def segs_of(b, netname):
    return [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == netname]


def pad_at(b, netname, pt):
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() == netname and p.HitTest(pt):
                return p
    return None


def chains(b):
    ds = b.GetDesignSettings()
    narrow = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and not t.IsLocked()
              and t.GetWidth() < ds.m_NetSettings.GetEffectiveNetClass(t.GetNetname()).GetTrackWidth()]
    out, seen = [], set()
    for t in narrow:
        if uid(t) in seen:
            continue
        group, stack = [], [t]
        while stack:
            s = stack.pop()
            if uid(s) in seen:
                continue
            seen.add(uid(s))
            group.append(s)
            for o in narrow:
                if uid(o) not in seen and o.GetNetname() == s.GetNetname() and o.GetLayer() == s.GetLayer() and (
                        {key(o.GetStart()), key(o.GetEnd())} & {key(s.GetStart()), key(s.GetEnd())}):
                    stack.append(o)
        out.append(group)
    return out


def run_key(group):
    pts = set()
    for s in group:
        pts |= {key(s.GetStart()), key(s.GetEnd())}
    return group[0].GetNetname(), frozenset(pts)


def ends(group):
    cnt = {}
    for s in group:
        for p in (s.GetStart(), s.GetEnd()):
            cnt[key(p)] = cnt.get(key(p), 0) + 1
    return [k for k, c in cnt.items() if c == 1]


def walk_to_pad(b, netname, layer, start, exclude, max_hops=4):
    """From `start`, follow single segments on `layer` until a point lies in a pad of the net."""
    path, cur = [], start
    for _ in range(max_hops + 1):
        p = pad_at(b, netname, pcbnew.VECTOR2I(*cur))
        if p is not None:
            return p, path
        nxt = [s for s in segs_of(b, netname) if s.GetLayer() == layer and uid(s) not in exclude
               and uid(s) not in {uid(q) for q in path}
               and cur in (key(s.GetStart()), key(s.GetEnd()))]
        if len(nxt) != 1:
            return None, path
        s = nxt[0]
        path.append(s)
        cur = key(s.GetEnd()) if key(s.GetStart()) == cur else key(s.GetStart())
    return None, path


def main(src, dst):
    work = pathlib.Path(tempfile.mkdtemp()) / "neck.kicad_pcb"
    shutil.copyfile(src, work)
    b = ku.load(work)
    base_errs, base_unc = drc(work)
    print(f"{len(chains(b))} necked runs; baseline {len(base_errs)} DRC errors, {base_unc} unconnected")
    # Re-scan after every repair: a repair deletes segments, and a list made up front would keep
    # SWIG proxies to deleted tracks (KiCad segfaults on them).
    tried = set()
    while True:
        todo = [g for g in chains(b) if run_key(g) not in tried]
        if not todo:
            break
        g = todo[0]
        tried.add(run_key(g))
        netname = g[0].GetNetname()
        layer = g[0].GetLayer()
        ids = {uid(s) for s in g}
        e = ends(g)
        target = None
        for i, end in enumerate(e):
            pad, extra = walk_to_pad(b, netname, layer, end, ids)
            if pad is not None:
                target, extra_segs, anchor = pad, extra, e[1 - i] if len(e) == 2 else None
                break
        if target is None or anchor is None:
            print(f"  {netname}: could not find pad/anchor, left as is")
            continue
        old = [(s.GetStart(), s.GetEnd(), s.GetWidth(), s.GetLayer()) for s in g + extra_segs]
        for s in g + extra_segs:
            remove(b, s)
        px, py = ku.xy(target.GetPosition())
        ax, ay = pcbnew.ToMM(anchor[0]), pcbnew.ToMM(anchor[1])
        bb = target.GetBoundingBox()
        horizontal = bb.GetWidth() >= bb.GetHeight()
        if horizontal:
            d = abs(py - ay)
            jog = (ax + (d if px > ax else -d), py)
        else:
            d = abs(px - ax)
            jog = (px, ay + (d if py > ay else -d))
        cw = pcbnew.ToMM(b.GetDesignSettings().m_NetSettings.GetEffectiveNetClass(netname).GetTrackWidth())
        done = None
        for w in (cw, 0.20, FLOOR):
            pts = [(ax, ay)]
            for q in (jog, (px, py)):                  # no zero-length pieces when already on axis
                if abs(q[0] - pts[-1][0]) > 1e-4 or abs(q[1] - pts[-1][1]) > 1e-4:
                    pts.append(q)
            new = ku.track(b, netname, pts, w, layer=layer, locked=False)
            ku.save(b, work)
            errs, unc = drc(work)
            if errs <= base_errs and unc == base_unc:
                done = w
                break
            why = sorted(errs - base_errs)[:2] or [f"unconnected {unc}"]
            for s in new:
                remove(b, s)
        if done is None:
            for st, en, w, ly in old:
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(st)
                t.SetEnd(en)
                t.SetWidth(w)
                t.SetLayer(ly)
                t.SetNet(ku.net(b, netname))
                b.Add(t)
            ku.save(b, work)
            print(f"  {netname} -> {target.GetParentFootprint().GetReference()}.{target.GetNumber()}: "
                  f"NO clean repair, restored ({why})")
        else:
            print(f"  {netname} -> {target.GetParentFootprint().GetReference()}.{target.GetNumber()}: "
                  f"re-centred on pad axis at {done:.2f} mm ({len(old)} segments replaced)")
    ku.save(b, dst)
    errs, unc = drc(dst)
    print(f"final: {len(errs)} DRC errors (excl. courtyard/track_width), {unc} unconnected")


if __name__ == "__main__":
    main(*sys.argv[1:3])
