import sys, json
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/work/section_flux")
from pathlib import Path
from pulseflow.field import Pair, Analysis, detector_arrays, vector_at
from load_cases import load_case, CARD

SETTINGS = Analysis.read({"window_radius_px": 5, "maximum_shift_px": 6, "minimum_support": 0.83,
                          "grid_stride_px": 14})
MM = 0.125
T_W = 14 * MM          # 1.75 target/left band width
P_W = 7 * MM           # 0.875 port band width
HIDDEN = 22.0          # mm/s
HIDDEN_FLUX = HIDDEN * T_W   # 38.5
BAL = 4.0
RET_LIMIT = 62.0
TARGET_X, LEFT_X = 135, 86
T_ROWS = [42, 56, 70, 84, 98, 112]
P_COLS = [89, 96, 103, 110, 117, 124, 131]

def measure_all(cid):
    frames = load_case(cid)
    pair = Pair.read(frames["A"], frames["B"], {"ruler_width_mm": 23.75, "ruler_height_mm": 14.75})
    arr = detector_arrays(pair)
    t = [vector_at(pair, arr, TARGET_X, y, SETTINGS) for y in T_ROWS]
    l = [vector_at(pair, arr, LEFT_X, y, SETTINGS) for y in T_ROWS]
    top = [vector_at(pair, arr, x, 36, SETTINGS) for x in P_COLS]
    bot = [vector_at(pair, arr, x, 120, SETTINGS) for x in P_COLS]
    return pair, {"target": t, "left": l, "top": top, "bottom": bot}

def val(rows, component):
    out = []
    for r in rows:
        if r["qualified"]:
            out.append(round(r[component], 4))
        else:
            out.append(None)
    return out

def band_summary(rows, component, width):
    """return list of dicts per band"""
    res = []
    for r in rows:
        if r["qualified"]:
            v = r[component]
            res.append({"q": True, "v": v, "flux": v*width, "status": "measured"})
        else:
            res.append({"q": False, "v": None, "flux": None,
                        "status": r["status"], "support": r.get("best_common_support")})
    return res

def target_ranges(bands, port_balance):
    """bands: target band summary. port_balance: (lo,hi) from full ports, or None.
       returns net (lo,hi), return_upper, measured info."""
    fixed_net = sum(b["flux"] for b in bands if b["q"])
    hidden_idx = [i for i,b in enumerate(bands) if not b["q"]]
    n_hidden = len(hidden_idx)
    # hidden strip sum range
    h_lo = -HIDDEN_FLUX * n_hidden
    h_hi = HIDDEN_FLUX * n_hidden
    net_lo, net_hi = fixed_net + h_lo, fixed_net + h_hi
    if port_balance is not None:
        pb_lo, pb_hi = port_balance
        # net must lie within [pb_lo-BAL, pb_hi+BAL]
        net_lo = max(net_lo, pb_lo - BAL)
        net_hi = min(net_hi, pb_hi + BAL)
    # return: sum of abs of negative contributions. Measured negatives fixed.
    measured_return = sum(-b["flux"] for b in bands if b["q"] and b["flux"] < 0)
    # hidden strips each can be as negative as -HIDDEN_FLUX independently
    return_upper = measured_return + HIDDEN_FLUX * n_hidden
    return (net_lo, net_hi), return_upper, n_hidden, fixed_net, hidden_idx

def port_balance(meas):
    """compute left(rightward)+top(down)-bottom(down) if ALL ports fully measured, else None + missing list"""
    lv = val(meas["left"], "u_mm_per_s")
    tv = val(meas["top"], "v_mm_per_s")
    bv = val(meas["bottom"], "v_mm_per_s")
    missing = []
    if any(v is None for v in lv): missing.append("left bands " + ",".join(str(i+1) for i,v in enumerate(lv) if v is None))
    if any(v is None for v in tv): missing.append("top bands " + ",".join(str(i+1) for i,v in enumerate(tv) if v is None))
    if any(v is None for v in bv): missing.append("bottom bands " + ",".join(str(i+1) for i,v in enumerate(bv) if v is None))
    if missing:
        return None, missing, lv, tv, bv
    left_flux = sum(v*T_W for v in lv)
    top_flux = sum(v*P_W for v in tv)
    bot_flux = sum(v*P_W for v in bv)
    balance = left_flux + top_flux - bot_flux
    return (balance, balance), [], lv, tv, bv

results = {}
for case in CARD["cases"]:
    cid = case["id"]
    pair, meas = measure_all(cid)
    tb = band_summary(meas["target"], "u_mm_per_s", T_W)
    pb, missing, lv, tv, bv = port_balance(meas)
    (nlo, nhi), ret_up, n_hid, fixed_net, hid_idx = target_ranges(tb, pb)
    results[cid] = {
        "window_left": case["left_px"], "pair": pair.pair_id, "interval_ms": pair.interval*1000,
        "target_bands": [{"band": i+1, "rows": f"{36+i*14}-{36+(i+1)*14-1}", **{k:(round(v,3) if isinstance(v,float) else v) for k,v in b.items()}} for i,b in enumerate(tb)],
        "port_balance": None if pb is None else round(pb[0],4),
        "port_missing": missing,
        "left_u": lv, "top_v": tv, "bottom_v": bv,
        "hidden_bands": [i+1 for i in hid_idx],
        "fixed_target_net": round(fixed_net,4),
        "net_range": [round(nlo,4), round(nhi,4)],
        "return_upper": round(ret_up,4),
        "direction_signable": "positive" if nlo>0 else "negative" if nhi<0 else "none",
        "return_signable": ret_up <= RET_LIMIT,
    }
print(json.dumps(results, indent=1, ensure_ascii=False))
Path("/workspace/work/section_flux/results_card_windows.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
