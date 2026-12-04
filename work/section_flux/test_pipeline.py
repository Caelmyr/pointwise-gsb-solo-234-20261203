import sys, json, tempfile
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/work/section_flux")
from pathlib import Path
from pulseflow.store import WorkspaceStore
from pulseflow.operations import compute, reproduce
from load_cases import load_case, CARD

tmp = tempfile.mkdtemp(prefix="pf-store-")
store = WorkspaceStore(tmp)
ws = store.create_workspace("Aperture exercise", "teaching flume")
print("workspace", ws["id"])

def add(frame):
    return store.add_capture(ws["id"], frame)

# Exercise W13 end to end with the card's exact window placement
case = next(c for c in CARD["cases"] if c["id"] == "W13")
frames = load_case("W13")
h_a = add(frames["A"]); h_b = add(frames["B"])
opts = {"ruler_width_mm": 23.75, "ruler_height_mm": 14.75,
        "window_radius_px": 5, "maximum_shift_px": 6, "minimum_support": 0.83,
        "aperture_left_px": 81, "aperture_width_px": 57}
handles, used_opts, report, arrays = compute(store, ws["id"], "section-flux", [h_a.id, h_b.id], opts)
print("compute ok; planes:", sorted(arrays.keys()), "shapes:", {k: list(v.shape) for k, v in arrays.items()})
result = store.create_result(ws["id"], "section-flux", handles, used_opts, report, arrays)
check = reproduce(store, result)
print("reproduce match:", check["match"], "| planes:", [(p["plane"], p["match"]) for p in check["compared_planes"]])
t = report["aperture_ticket"]
print("signed:", t["findings"]["signed_purposes"], "| net:", t["findings"]["net_target_interval_mm2_per_s"])
print("stored results:", len(store.list_results(ws["id"])))

# Original (non-aperture) section-flux behavior still works on the same pair
plain_opts = {"ruler_width_mm": 23.75, "ruler_height_mm": 14.75, "window_radius_px": 5,
              "maximum_shift_px": 6, "minimum_support": 0.83, "section_x_px": 135,
              "top_px": 36, "bottom_px": 120, "grid_stride_px": 14}
h2, o2, r2, a2 = compute(store, ws["id"], "section-flux", [h_a.id, h_b.id], plain_opts)
st = r2["statistics"]
print("legacy section-flux keys:", "section_net_mm2_per_s" in st, "| unmeasured_width_mm:", st["unmeasured_width_mm"],
      "| net:", st["section_net_mm2_per_s"], "| has aperture_ticket:", "aperture_ticket" in r2)
print("legacy eligibility:", r2["eligibility"])
