import sys, json
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/work/section_flux")
from pathlib import Path
from pulseflow.flow import section_flux
from load_cases import load_case, CARD

OUT = Path("/workspace/work/section_flux/tickets")
OUT.mkdir(exist_ok=True)
all_tickets = {}
for case in CARD["cases"]:
    cid = case["id"]
    frames = load_case(cid)
    options = {"ruler_width_mm": 23.75, "ruler_height_mm": 14.75,
               "window_radius_px": 5, "maximum_shift_px": 6, "minimum_support": 0.83,
               "aperture_left_px": case["left_px"], "aperture_width_px": 57}
    report, arrays = section_flux(frames["A"], frames["B"], options)
    t = report["aperture_ticket"]
    all_tickets[cid] = t
    f = t["findings"]
    print("="*95)
    print(cid, "window", t["layout"]["aperture_left_px"], "pair", t["original_evidence"]["photographed_pair"],
          "interval ms", t["original_evidence"]["measured_interval_s"]*1000)
    print("  target observed/unobserved:", t["target_section"]["observed_strip_count"], "/",
          t["target_section"]["unsupported_strip_count"], "strip-sum interval:", t["target_section"]["strip_sum_interval_mm2_per_s"])
    bal = t["ports"]["balance"]
    if bal["all_ports_complete"]:
        print("  BALANCE complete:", {k: bal[k] for k in ("left_rightward_flux_mm2_per_s","top_downward_flux_mm2_per_s",
              "bottom_downward_flux_mm2_per_s","box_balance_mm2_per_s","net_target_interval_mm2_per_s")})
    else:
        print("  BALANCE unavailable; missing:", [(m["port"], m["band"]) for m in bal["missing_port_bands"]])
    print("  NET:", f["net_target_interval_mm2_per_s"], " RETURN interval:", f["return_flow_interval_mm2_per_s"],
          " dir:", f["direction"], " SIGNED:", f["signed_purposes"])
    if f["actual_side_flow_bands"]:
        print("  SIDE FLOW:", f["actual_side_flow_bands"])
    if f["conflicting_evidence"]:
        print("  CONFLICT:", f["conflicting_evidence"])
    for d in f["deficits_for_next_shift"]:
        print("   DEFICIT:", d)
    print("  array planes:", {k: str(v.dtype) for k, v in arrays.items()})
    (OUT / f"{cid}-ticket.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
Path("/workspace/work/section_flux/tickets/all-tickets.json").write_text(json.dumps(all_tickets, indent=1, ensure_ascii=False))
print("\nsaved to", OUT)
