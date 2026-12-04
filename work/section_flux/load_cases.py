import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
import json
from io import BytesIO
from pathlib import Path

from pulseflow.frame import from_upload
from pulseflow.timing import read_clock, gauge

ROOT = Path("/workspace/data/section-flux-inputs")
CARD = json.loads((ROOT / "section-card.json").read_text())

META = {
    "captured_at": "2026-01-14T15:30:00+00:00",
    "instrument": "Teaching station camera",
    "orientation": "upright",
    "light_mode": "transmitted",
    "specimen_kind": "flow-channel",
    "notes": "Synthetic teaching flume aperture card image.",
}

def load_case(cid):
    frames = {}
    for exp in ("A", "B"):
        photo = (ROOT / f"{cid}-{exp}.png").read_bytes()
        support = (ROOT / f"{cid}-{exp}-support.png").read_bytes()
        meta = dict(META)
        meta["name"] = f"{cid}-{exp}"
        meta["mm_per_pixel"] = CARD["native_mm_per_px"]
        meta["specimen_part"] = "first" if exp == "A" else "second"
        frame = from_upload(BytesIO(photo), meta, support_upload=BytesIO(support),
                            source_name=f"{cid}-{exp}.png", support_name=f"{cid}-{exp}-support.png",
                            synthetic=True)
        frames[exp] = frame
    return frames

if __name__ == "__main__":
    for case in CARD["cases"]:
        cid = case["id"]
        f = load_case(cid)
        ca, cb = read_clock(f["A"]), read_clock(f["B"])
        ga = gauge(f["A"], {"ruler_width_mm": 23.75, "ruler_height_mm": 14.75})
        print(cid, "clock A:", ca.public(), "| clock B:", cb.public(),
              "| mm/px:", round(ga.mm_per_px, 6), "| valid A:", int(f["A"].valid.sum()),
              "| valid B:", int(f["B"].valid.sum()))
