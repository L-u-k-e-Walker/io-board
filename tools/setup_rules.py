"""Set net classes and design rules in io_board.kicad_pro for routing rev A.

Run with any Python (no pcbnew needed):  python tools/setup_rules.py

Net classes
  Default  0.25 mm / 0.20 mm clearance   all signals and +3V3 (+3V3 must fit the
                                         0.5 mm-pitch ADS1115 VDD pins, and it carries < 50 mA)
  Mid      0.50 mm / 0.20 mm             +5V, VSYS (regulator, Pico supply)
  Plane    0.30 mm / 0.20 mm             GND (In1) and +24V (In2): pads reach the planes
                                         through short fanouts; 0.3 mm still fits the ADS1115
                                         GND pins. High-current pads get hand-placed wide
                                         copper and via arrays in tools/preroute.py.
  Power    0.50 mm / 0.30 mm             OUT1..8, VIN_RAW: the 2 A / 10 A paths are hand
                                         routed (2-6 mm); only LED taps are autorouted.
All vias 0.6/0.3 mm, except power via arrays (0.8/0.4 mm), which are placed by script.
"""
import json
import pathlib

PRO = pathlib.Path(__file__).resolve().parent.parent / "io_board.kicad_pro"


def netclass(name, track, clearance, via_d=0.6, via_drill=0.3):
    return {
        "bus_width": 12,
        "clearance": clearance,
        "diff_pair_gap": 0.25,
        "diff_pair_via_gap": 0.25,
        "diff_pair_width": 0.2,
        "line_style": 0,
        "microvia_diameter": 0.3,
        "microvia_drill": 0.1,
        "name": name,
        "pcb_color": "rgba(0, 0, 0, 0.000)",
        "priority": {"Default": 2147483647}.get(name, 0),
        "schematic_color": "rgba(0, 0, 0, 0.000)",
        "track_width": track,
        "via_diameter": via_d,
        "via_drill": via_drill,
        "wire_width": 6,
    }


def main():
    pro = json.loads(PRO.read_text())
    ns = pro["net_settings"]
    ns["classes"] = [
        netclass("Default", 0.25, 0.2),
        netclass("Mid", 0.5, 0.2),
        netclass("Plane", 0.3, 0.2),
        netclass("Power", 0.5, 0.3),
    ]
    # Explicit patterns (exact net names) keep the assignment obvious in the GUI. Each net is
    # listed bare, as the generated board names it (the boards in routing/), and with the "/"
    # the schematic's local labels give it (the finished board, see tools/sync_schematic.py).
    pats = [("Plane", "GND"), ("Plane", "+24V"), ("Power", "VIN_RAW")]
    pats += [("Power", f"OUT{i}") for i in range(1, 9)]
    pats += [("Mid", "+5V"), ("Mid", "VSYS")]
    pats += [(c, "/" + p) for c, p in pats]
    ns["netclass_patterns"] = [{"netclass": c, "pattern": p} for c, p in pats]
    ns["netclass_assignments"] = None

    ds = pro["board"]["design_settings"]
    r = ds["rules"]
    # MacroFab standard DRC is 5 mil trace/space; these minimums stay well above it.
    r["min_clearance"] = 0.15
    r["min_track_width"] = 0.15
    r["min_via_diameter"] = 0.5
    r["min_through_hole_diameter"] = 0.3
    r["min_via_annular_width"] = 0.1
    r["min_copper_edge_clearance"] = 0.3
    r["min_hole_clearance"] = 0.25
    r["min_hole_to_hole"] = 0.25
    # The board carries its own (rev A, frozen) footprint copies. Their copper was compared with
    # the KiCad 10 library: identical except MKDS pin 1 (square vs rounded), the DPAK paste
    # windows (same openings, described as numbered sub-pads) and the MSOP-10 lands (1.4 x 0.3 at
    # +/-2.2 mm, close to TI's DGS land pattern, vs the library's 1.5 x 0.35 at +/-2.1). The
    # library checks only report those and graphics/3D-model differences, so they are off.
    sev = ds["rule_severities"]
    sev["lib_footprint_issues"] = "ignore"
    sev["lib_footprint_mismatch"] = "ignore"
    # Handy presets for interactive editing in pcbnew.
    ds["track_widths"] = [0.0, 0.25, 0.3, 0.5, 1.0, 1.5, 2.0, 2.5, 4.0]
    ds["via_dimensions"] = [
        {"diameter": 0.0, "drill": 0.0},
        {"diameter": 0.6, "drill": 0.3},
        {"diameter": 0.8, "drill": 0.4},
    ]
    PRO.write_text(json.dumps(pro, indent=2) + "\n")
    print("updated", PRO)


if __name__ == "__main__":
    main()
