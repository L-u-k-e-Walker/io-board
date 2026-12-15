"""3D renders of the board for the README (docs/img/board_*.png).

Run:  /usr/bin/python3 tools/render_3d.py

The board's footprints point at ${KICAD6_3DMODEL_DIR}/....wrl, while KiCad 10 ships .step
models, and the Pico footprint (IOB library) has no model. Rather than touch the design, this
renders a scratch copy with the model paths resolved and the stock Pico model added. The
model is centred on the pad field, which is the IOB footprint's origin, so no offset is needed.
"""
import pathlib
import re
import subprocess
import tempfile

import pcbnew

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "img"
MODELS = pathlib.Path("/usr/share/kicad/3dmodels")
PICO = MODELS / "Module.3dshapes" / "RaspberryPi_Pico.step"

VIEWS = {
    "board_top.png": ["--side", "top", "-w", "2400", "-h", "1640", "--zoom", "1.12"],
    "board_iso.png": ["--side", "top", "--rotate", "-40,0,-25", "--perspective", "--floor",
                      "-w", "2400", "-h", "1500", "--zoom", "0.95"],
}


def resolve(path):
    path = re.sub(r"\$\{KICAD\d*_3DMODEL_DIR\}", str(MODELS), path)
    return re.sub(r"\.wrl$", ".step", path)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    b = pcbnew.LoadBoard(str(ROOT / "io_board.kicad_pcb"))
    for fp in b.GetFootprints():
        for m in fp.Models():
            m.m_Filename = resolve(m.m_Filename)
        if str(fp.GetFPID().GetLibItemName()).startswith("RPi_Pico") and len(fp.Models()) == 0:
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = str(PICO)
            fp.Models().push_back(m)
    with tempfile.TemporaryDirectory() as td:
        board = pathlib.Path(td) / "io_board.kicad_pcb"
        pcbnew.SaveBoard(str(board), b, True)
        for name, args in VIEWS.items():
            subprocess.run(["kicad-cli", "pcb", "render", "-o", str(OUT / name), "--quality", "high",
                            "--background", "opaque", *args, str(board)],
                           check=True, capture_output=True)
            print("wrote", OUT / name)


if __name__ == "__main__":
    main()
