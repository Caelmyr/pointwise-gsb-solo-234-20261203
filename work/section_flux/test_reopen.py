import sys, json
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/work/section_flux")
from pulseflow.flow import section_flux
from load_cases import load_case

BASE = {"ruler_width_mm": 23.75, "ruler_height_mm": 14.75,
        "window_radius_px": 5, "maximum_shift_px": 6, "minimum_support": 0.83,
        "aperture_width_px": 57}

def run(cid, left, extra=None):
    frames = load_case(cid)
    opt = dict(BASE, aperture_left_px=left)
    if extra: opt.update(extra)
    report, _ = section_flux(frames["A"], frames["B"], opt)
    return report["aperture_ticket"]["findings"]

# 1) W13 reopens with its signed positive-direction commitment -> holds
w13 = run("W13", 81, {"prior_commitment_direction": "positive"})
print("W13 reopen positive:", json.dumps(w13["reopen_receipt"]))
# 2) Reopening the W18 trigger against a positive commitment -> must fail (its net is negative)
w18 = run("W18", 81, {"prior_commitment_direction": "positive"})
print("W18 reopen positive(wrong):", json.dumps(w18["reopen_receipt"]))
# 3) E14 reopens against its signed 62 return commitment -> holds
e14 = run("E14", 103, {"prior_return_commitment_mm2_per_s": 62})
print("E14 reopen return<=62:", json.dumps(e14["reopen_receipt"]))
# 4) E19 reopens against a 62 return commitment that its range cannot guarantee -> pending
e19 = run("E19", 103, {"prior_return_commitment_mm2_per_s": 62})
print("E19 reopen return<=62:", json.dumps(e19["reopen_receipt"]))
# 5) Both commitments supplied on W13
both = run("W13", 81, {"prior_commitment_direction": "positive", "prior_return_commitment_mm2_per_s": 62})
print("W13 reopen both:", json.dumps(both["reopen_receipt"]))
# 6) No commitment -> informational
plain = run("W13", 81)
print("W13 no commitment:", json.dumps(plain["reopen_receipt"]))
