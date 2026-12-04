import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/work/section_flux")
import json
from pathlib import Path

from pulseflow.field import Pair, Analysis, detector_arrays, vector_at
from load_cases import load_case, CARD

SETTINGS = Analysis.read({"window_radius_px": 5, "maximum_shift_px": 6, "minimum_support": 0.83,
                          "grid_stride_px": 14})

# station definitions
TARGET_X = 135
LEFT_X = 86
TARGET_ROWS = [42, 56, 70, 84, 98, 112]          # 14px band centers, rows 36..119
PORT_COLS = [89, 96, 103, 110, 117, 124, 131]    # 7px band centers, cols 86..134
TOP_Y, BOTTOM_Y = 36, 120

def run_case(cid):
    frames = load_case(cid)
    pair = Pair.read(frames["A"], frames["B"], {"ruler_width_mm": 23.75, "ruler_height_mm": 14.75})
    arrays = detector_arrays(pair)
    out = {"pair": pair.pair_id, "interval": pair.interval, "rate": pair.rate,
           "target": [], "left": [], "top": [], "bottom": []}
    for y in TARGET_ROWS:
        out["target"].append(vector_at(pair, arrays, TARGET_X, y, SETTINGS))
    for y in TARGET_ROWS:
        out["left"].append(vector_at(pair, arrays, LEFT_X, y, SETTINGS))
    for x in PORT_COLS:
        out["top"].append(vector_at(pair, arrays, x, TOP_Y, SETTINGS))
    for x in PORT_COLS:
        out["bottom"].append(vector_at(pair, arrays, x, BOTTOM_Y, SETTINGS))
    return out

def brief(rows):
    items = []
    for r in rows:
        if r["qualified"]:
            items.append(f"y{r['native_y'] if 'native_y' in r else r['native_x']}: u={r['u_mm_per_s']:.3f} v={r['v_mm_per_s']:.3f} q")
        else:
            items.append(f"{r['native_x']},{r['native_y']}: {r['status']} d={r.get('best_common_support')}")
    return items

if __name__ == "__main__":
    summary = {}
    for case in CARD["cases"]:
        cid = case["id"]
        res = run_case(cid)
        summary[cid] = {"left_px": case["left_px"], "pair": res["pair"], "interval": res["interval"]}
        print("="*100)
        print(cid, "window left", case["left_px"], "pair", res["pair"], "interval ms", res["interval"]*1000)
        print(" TARGET x=135:")
        for r in res["target"]:
            if r["qualified"]:
                print(f"   y={r['native_y']:3d} QUAL u={r['u_mm_per_s']:8.3f} v={r['v_mm_per_s']:8.3f} dx={r['dx_px']:.3f} dy={r['dy_px']:.3f} corr={r['correlation']:.3f}")
            else:
                print(f"   y={r['native_y']:3d} FAIL {r['status']} support={r.get('best_common_support')}")
        print(" LEFT x=86:")
        for r in res["left"]:
            if r["qualified"]:
                print(f"   y={r['native_y']:3d} QUAL u={r['u_mm_per_s']:8.3f} v={r['v_mm_per_s']:8.3f}")
            else:
                print(f"   y={r['native_y']:3d} FAIL {r['status']} support={r.get('best_common_support')}")
        print(" TOP y=36 (v normal):")
        for r in res["top"]:
            if r["qualified"]:
                print(f"   x={r['native_x']:3d} QUAL u={r['u_mm_per_s']:8.3f} v={r['v_mm_per_s']:8.3f}")
            else:
                print(f"   x={r['native_x']:3d} FAIL {r['status']} support={r.get('best_common_support')}")
        print(" BOTTOM y=120 (v normal):")
        for r in res["bottom"]:
            if r["qualified"]:
                print(f"   x={r['native_x']:3d} QUAL u={r['u_mm_per_s']:8.3f} v={r['v_mm_per_s']:8.3f}")
            else:
                print(f"   x={r['native_x']:3d} FAIL {r['status']} support={r.get('best_common_support')}")
