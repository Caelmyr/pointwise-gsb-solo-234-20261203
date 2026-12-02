#!/usr/bin/env python3
"""Step 5: assemble the curated handover route record, paste-ready PulseFlow
params and a portable Exchange ZIP; print the final fact sheet for the report."""
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/route_work")

from pfcommon import OUT_DIR, evidence_pairs  # noqa: E402
from route_core import CHOSEN, CORE_ONLY  # noqa: E402
from step2_route import official_run  # noqa: E402

BASE = "http://127.0.0.1:20637"
DELIVER = Path("/workspace/data/vortex-route-output")

decision = json.loads((OUT_DIR / "step2-decision.json").read_text(encoding="utf-8"))
manifest = json.loads((OUT_DIR / "api-manifest.json").read_text(encoding="utf-8"))
decode = json.loads((OUT_DIR / "decode.json").read_text(encoding="utf-8"))
fits = json.loads((OUT_DIR / "coefficient-fit.json").read_text(encoding="utf-8"))

# ---- extra check: the core-only alternative on the gapped pair
pairs = evidence_pairs()
rc_loss = official_run("thinloss3-gap", pairs["thinloss3-gap"], CORE_ONLY)
rc_loss_stats = rc_loss["statistics"]
print("CORE_ONLY on thinloss:", rc_loss_stats["supported_segments"], "/",
      rc_loss_stats["defined_segments"], "Gamma=", rc_loss_stats["complete_loop_circulation_mm2_per_s"],
      "turn=", rc_loss["audit"]["total_signed_turn_deg"],
      "missing=", len(rc_loss["audit"]["flags"]["missing_evidence"]))
(OUT_DIR / "rc-coreonly-thinloss.json").write_text(
    json.dumps({"statistics": rc_loss_stats,
                "audit_summary": {"turn": rc_loss["audit"]["total_signed_turn_deg"],
                                  "flags": rc_loss["audit"]["flags"]},
                "edge_table": rc_loss["edge_table"]}, ensure_ascii=False, indent=2), encoding="utf-8")

# ---- per-run compact facts
result_by_key = {r["key"]: r for r in manifest["results"]}
decode_by_stem = {c.get("stem") or c.get("builtin_name"): c for c in decode["captures"]}
provenance = {
    "vortex3-builtin": {
        "captures": [
            {"role": "first A", "file": "route_work/out/builtin-vortex-A.png (byte copy of app built-in Clocked vortex · A)",
             "sha256_photo": "6aeb389c1180ae583249176c85067f07085e1224c38e845589e74cf5ed68bcc8",
             "sha256_mask": "7b7d3da9c8888aaa159d9bd15bc45eb1c166b789b857d517314c69175e84d268",
             "pulse": {"photographed_pair": 3, "ticks": 100, "interval_s": 0.025, "exposure_order": 1},
             "mm_per_px_measured_from_rulers": 0.125, "ruler_spans_px": {"horizontal": [190, 190], "vertical": [118, 118]},
             "api_capture_id": manifest["captures"]["vortex3-A"]},
            {"role": "second B", "file": "route_work/out/builtin-vortex-B.png (= data/vortex-route-inputs/vortex-thin-loss-B.png bytes)",
             "sha256_photo": "aa9d0c6d48dd9045bc2b6ade27b88e7e3336f9364b16a803ac3e352fa11eb14d",
             "sha256_mask_full": "7b7d3da9c8888aaa159d9bd15bc45eb1c166b789b857d517314c69175e84d268",
             "pulse": {"photographed_pair": 3, "ticks": 100, "interval_s": 0.025, "exposure_order": 2},
             "mm_per_px_measured_from_rulers": 0.125, "api_capture_id": manifest["captures"]["vortex3-B"]},
        ]},
    "repeat7-return": {
        "captures": [
            {"role": "first A", "file": "data/vortex-route-inputs/repeat-A.png",
             "sha256_photo": "d7e17a48785661ea9992fe15e4ac10fbd03a68d4f696cdc2b1b4b6cf3d0af249",
             "sha256_mask": "7b7d3da9c8888aaa159d9bd15bc45eb1c166b789b857d517314c69175e84d268",
             "pulse": {"photographed_pair": 7, "ticks": 75, "interval_s": 0.01875, "exposure_order": 1},
             "mm_per_px_measured_from_rulers": 0.125, "api_capture_id": manifest["captures"]["repeat-A"]},
            {"role": "second B", "file": "data/vortex-route-inputs/repeat-B.png",
             "sha256_photo": "4ff350da781b872354368ea50a35a54582ca71cc88a282569c412a81a7d6745a",
             "sha256_mask": "7b7d3da9c8888aaa159d9bd15bc45eb1c166b789b857d517314c69175e84d268",
             "pulse": {"photographed_pair": 7, "ticks": 75, "interval_s": 0.01875, "exposure_order": 2},
             "mm_per_px_measured_from_rulers": 0.125, "api_capture_id": manifest["captures"]["repeat-B"]},
        ]},
    "shear8-control": {
        "captures": [
            {"role": "first A", "file": "data/vortex-route-inputs/shear-A.png",
             "sha256_photo": "d5eb6750bbd478247c221532ec2e199da5acb611e355721317e0c9007d30c255",
             "sha256_mask": "7b7d3da9c8888aaa159d9bd15bc45eb1c166b789b857d517314c69175e84d268",
             "pulse": {"photographed_pair": 8, "ticks": 100, "interval_s": 0.025, "exposure_order": 1},
             "mm_per_px_measured_from_rulers": 0.125, "api_capture_id": manifest["captures"]["shear-A"]},
            {"role": "second B", "file": "data/vortex-route-inputs/shear-B.png",
             "sha256_photo": "cf73241e464e6f8977b967b4b087854b75722f9545be24ad2b8f6bd8d6f4e04b",
             "sha256_mask": "7b7d3da9c8888aaa159d9bd15bc45eb1c166b789b857d517314c69175e84d268",
             "pulse": {"photographed_pair": 8, "ticks": 100, "interval_s": 0.025, "exposure_order": 2},
             "mm_per_px_measured_from_rulers": 0.125, "api_capture_id": manifest["captures"]["shear-B"]},
        ]},
    "thinloss3-gap": {
        "captures": [
            {"role": "first A (app built-in Clocked vortex · A)", "file": "route_work/out/builtin-vortex-A.png",
             "sha256_photo": "6aeb389c1180ae583249176c85067f07085e1224c38e845589e74cf5ed68bcc8",
             "pulse": {"photographed_pair": 3, "ticks": 100, "interval_s": 0.025, "exposure_order": 1},
             "mm_per_px_measured_from_rulers": 0.125, "api_capture_id": manifest["captures"]["vortex3-A"]},
            {"role": "second B with gapped support mask", "file": "data/vortex-route-inputs/vortex-thin-loss-B.png",
             "sha256_photo": "aa9d0c6d48dd9045bc2b6ade27b88e7e3336f9364b16a803ac3e352fa11eb14d",
             "sha256_mask": "eb3756d0f522c7ba0100e4668871cf670ba601e5626fec28cd6cbe5da98a5a13",
             "mask_gap": {"column_x": 130, "rows_y": [35, 119], "pixels": 85,
                          "note": "single native column x=130 unsupported for y=35..119 inclusive"},
             "pulse": {"photographed_pair": 3, "ticks": 100, "interval_s": 0.025, "exposure_order": 2},
             "mm_per_px_measured_from_rulers": 0.125, "api_capture_id": manifest["captures"]["thinloss-B"]},
        ]},
}

run_records = {}
for key, run in decision["pair_runs"].items():
    st = run["statistics"]
    audit = run["audit"]
    speeds = [r["velocity"]["speed"] for r in run["probe_rows"] if r.get("velocity")]
    max_link = max((abs(l["delta_deg"]) for l in audit["links"] if l.get("delta_deg") is not None), default=None)
    tol = None
    if key in ("vortex3-builtin", "repeat7-return"):
        measured = st["complete_loop_circulation_mm2_per_s"]
        nominal = 92.12096  # analytic Clocked-vortex physical Gamma on R-CO @0.125 mm/px, field coeff 0.047
        tol = {"nominal_gamma_mm2_per_s": round(nominal, 3), "measured_gamma_mm2_per_s": round(measured, 3),
               "abs_error": round(abs(measured - nominal), 3), "card_tolerance": 10,
               "within": abs(measured - nominal) <= 10,
               "note": "repeat7 uses 75 ticks/18.75 ms but its measured pixel field is 0.75x "
                       "(fit coeff 0.0352 vs 0.047), preserving the same physical vortex; the tool converts "
                       "with each return's own interval and ruler scale, so the physical nominal 92.12 applies."}
    if key == "vortex3-builtin":
        verdict = "CERTIFIED — adopted route selected on this evidence; circulation tolerance and +360 deg winding both pass"
    elif key == "repeat7-return":
        verdict = "CERTIFIED INDEPENDENT RETURN — same fixed line reproduces the vortex circulation and winding with its own pulses/scale"
    elif key == "shear8-control":
        verdict = "REJECTED/RETURNED — evidence complete but directions only shear+drift, net winding 0 turns; not a vortex loop"
    else:
        verdict = "HOLD FOR VERIFICATION — two probes/unit edges cross the x=130 original-cover gap; complete loop integral unknown until cover is supplemented"
    run_records[key] = {
        "pulse_and_scale": provenance[key],
        "pulseflow_result_id": result_by_key[key]["result_id"],
        "saved_review": result_by_key[key]["review_status"],
        "reproduce_match": result_by_key[key]["reproduce_match"],
        "tool_statistics": {k: st[k] for k in (
            "photographed_pair", "measured_interval_s", "mm_per_native_pixel",
            "defined_segments", "supported_segments", "observed_partial_circulation_mm2_per_s",
            "complete_loop_circulation_mm2_per_s")},
        "per_edge_circulation_mm2_per_s": [
            {"edge": e["edge_index"], "from": e["from"], "to": e["to"],
             "probes": e["probes"], "supported_probes": e["supported_probes"],
             "circulation": e["circulation_mm2_per_s"],
             "min_speed_mm_per_s": e["min_speed_mm_per_s"],
             "failing_probes": e["failing_probes"]} for e in run["edge_table"]],
        "tolerance_check": tol,
        "winding_audit": {
            "convention": audit["convention"],
            "probe_count": audit["probe_count"],
            "total_signed_turn_deg": audit["total_signed_turn_deg"],
            "winding_turns": audit["winding_turns"],
            "composes_one_positive_rotation": audit["composes_one_positive_rotation"],
            "max_adjacent_change_deg": round(max_link, 2),
            "min_probe_speed_mm_per_s": round(min(speeds), 3),
            "link_flags_ge_90": audit["flags"]["turn_at_or_over_90"],
            "speed_flags_below_1": audit["flags"]["speed_below_1"],
            "missing_evidence_flags": audit["flags"]["missing_evidence"],
        },
        "verdict": verdict,
        "pulseflow_plate": result_by_key[key]["plate"],
    }

route_record = {
    "schema": "pulseflow-vortex-route-handover/v1",
    "generated_at": "2026-12-02",
    "task": "Select one signed closed patrol line in PulseFlow 'Read circulation along an outlined route' "
            "on the fixed Clocked vortex station map; save edges, original scale and measured circulation.",
    "route_id": "R-CO",
    "adopted_single_sign_line": True,
    "direction": "clockwise in native image coordinates (x right, y down); shoelace sign positive",
    "pulseflow_operation": "loop-circulation",
    "pulseflow_params_paste_ready": manifest["route_params"],
    "geometry": decision["routes"]["chosen_R_CO"],
    "marks": {
        "core_must_enclose": {"point_native_px": [108, 77], "strictly_inside": True, "on_line": False,
                              "role": "mandatory vortex core origin"},
        "outside_check_hoped_inside": {"point_native_px": [144, 77], "strictly_inside": True, "on_line": False,
                                       "role": "clicked outer-edge check station"},
    },
    "constraint_compliance": {
        "simple_closed": True,
        "self_intersects": False,
        "all_vertices_are_existing_grid_stations": True,
        "edges_are_original_grid_edges_between_stations": True,
        "corner_count": 4,
        "max_corners_allowed": 16,
        "core_not_on_line": True,
        "every_probe_joint_vector_support_on_clean_vortex_pairs": True,
        "continuous_original_cover_on_selection_pair": True,
    },
    "selection_search": {
        "grid": decision["grid"],
        "rectangles_enumerated": decision["rectangle_search"]["total_rectangles"],
        "rectangles_core_and_outside_evidenced": len(decision["rectangle_search"]["all_both_candidates"]),
        "shortest_core_only_rectangle": decision["rectangle_search"]["shortest_core_only"],
        "shortest_core_and_outside_rectangle": decision["rectangle_search"]["shortest_core_and_outside"],
        "simple_cycles_up_to_12_unit_edges_enumerated": decision["short_cycle_proof"]["cycles_found"],
        "cycles_containing_core": len(decision["short_cycle_proof"]["core_containing"]),
        "cycles_containing_both_marks": len(decision["short_cycle_proof"]["both_containing"]),
        "proof_note": "R-CO is the unique shortest simple grid cycle (<=12 unit edges) enclosing both marks; "
                      "the exhaustive bounded cycle search and all 945 rectangles agree.",
    },
    "objective_conflict_resolution": {
        "shortest_core_only_alternative": {
            "route": CORE_ONLY, "perimeter_px": 112, "perimeter_mm": 14.0, "unit_edges": 8, "probes": 24,
            "encloses_outside_144_77": False,
            "gamma_vortex3_mm2_per_s": decision["alternative_runs"]["core_only_R_C"]["statistics"]["complete_loop_circulation_mm2_per_s"],
            "winding_turns": decision["alternative_runs"]["core_only_R_C"]["audit_summary"]["winding_turns"],
            "on_thinloss_gap_pair": {"complete": rc_loss_stats["complete_loop_circulation_mm2_per_s"] is not None,
                                     "gamma": rc_loss_stats["complete_loop_circulation_mm2_per_s"],
                                     "missing_probes": len(rc_loss["audit"]["flags"]["missing_evidence"])},
            "not_adopted_reason": "absolute shortest line leaves the clicked outer check (144,77) outside; "
                                  "the task asks to document missed points and the duty crew wants the outer check on the sheet.",
        },
        "adopted_tradeoff": "R-CO is 56 px (4 unit edges, +50%) longer than R_C but is the shortest line that also "
                            "takes in the clicked outer check; it remains only 4 corners / 21 mm / 36 probes and is fully "
                            "evidenced on both clean vortex returns. Per instruction only ONE line is printed; no second route is issued.",
        "max_coverage_alternative_not_adopted": {
            "route": [[52, 35], [178, 35], [178, 119], [52, 119]], "perimeter_px": 420, "probes": 86,
            "gamma_vortex3": decision["alternative_runs"]["map_ring_ROUT"]["statistics"]["complete_loop_circulation_mm2_per_s"],
            "reason": "full station-map ring maximises outer stations but costs 2.5x per-station reading and crosses the x=130 gap at y=35/119."},
    },
    "unenclosed_inventory": {
        "clicked_marks_missed": [],
        "fixed_grid_stations_on_route_boundary": 12,
        "fixed_grid_stations_strictly_inside_route": [[108, 77], [122, 77], [136, 77]],
        "fixed_grid_stations_outside_route": 55,
        "outer_rim_not_served_by_R_CO": "the 30 outer-ring stations (x=52 or x=178 columns; y=35 or y=119 rows) all lie outside R-CO; "
                                        "the line stays on inner grid lines x=94/150 and y=63/91. The clicked outer check (144,77) is enclosed.",
        "note": "No mandatory or clicked point is missed by the adopted line; the broader map outer ring is deliberately not on the sign route."},
    "evidence_runs": run_records,
    "thinloss_gap_and_supplementary_edges": {
        "mask_defect": decision["pair_runs"]["thinloss3-gap"]["pair_key"] and {
            "source": "data/vortex-route-inputs/vortex-thin-loss-B-support.png",
            "unsupported_column_x": 130, "rows_y_inclusive": [35, 119], "unsupported_pixels": 85},
        "blocked_grid_unit_edges_in_whole_map": decision["thinloss_blocked_unit_edges"],
        "blocked_edges_on_adopted_R_CO": [
            {"unit_edge": [[122, 63], [136, 63]], "crosses_gap_pixel": [130, 63],
             "refused_probe": "E1#8", "probe_center": [129.0, 63.0], "polygon_edge": "E1 V1(94,63)->V2(150,63)"},
            {"unit_edge": [[122, 91], [136, 91]], "crosses_gap_pixel": [130, 91],
             "refused_probe": "E3#5", "probe_center": [129.0, 91.0], "polygon_edge": "E3 V3(150,91)->V4(94,91)"}],
        "supplementary_edges_to_obtain_certified_line": [
            "Re-cover/re-shoot the B original so native column x=130 (y=35..119) has continuous support; this restores all seven crossing unit edges "
            "(rows y=35,49,63,77,91,105,119 between columns 122 and 136), including the two on R-CO.",
            "Until then the R-CO circulation on the thin-loss return is partial (34/36 probes; partial sum 91.19 mm2/s) and the two named segments stay 留待核."],
        "graph_cut_note": "The strip separates the grid graph into columns <=122 and >=136 for every row in range; no fully evidenced closed grid cycle can enclose both (108,77) and (144,77) on that mask alone."},
    "pulseflow_persistence": {
        "base_url": BASE,
        "workspace_id": manifest["workspace_id"],
        "workspace_title": manifest["workspace_title"],
        "data_root": "/workspace/data (SQLite survey.sqlite3 + blobs)",
        "saved_result_ids": {r["key"]: r["result_id"] for r in manifest["results"]},
        "all_reproduce_match": all(r["reproduce_match"] for r in manifest["results"]),
        "exchange_zip": None,
    },
    "artifacts": {
        "this_record": "data/vortex-route-output/chosen-route.json",
        "paste_params": "data/vortex-route-output/pulseflow-loop-params.json",
        "per_segment_csv": "data/vortex-route-output/per-segment-measurements.csv",
        "sign_plate": "data/vortex-route-output/sign-route-plate.png",
        "winding_audit_plate": "data/vortex-route-output/winding-audit-plate.png",
        "full_analysis": "data/vortex-route-output/route-decision.json",
        "pulseflow_plates": [r["plate"] for r in manifest["results"]],
        "scripts": "/workspace/route_work/ (pfcommon.py, route_core.py, step1..step5)",
    },
    "reopen_recheck_protocol": [
        "Open PulseFlow (native: PULSEFLOW_BIND=127.0.0.1 PULSEFLOW_PORT=20637 PULSEFLOW_DATA=/workspace/data python3 -m pulseflow.web from /workspace; or ./start.sh with its Docker volume).",
        "Open the workspace titled '涡核巡线交接 R-CO · Clocked vortex 固定站图 (gsb_solo_234_1)' and the four saved 'Read circulation along an outlined route' findings (reproduce button confirms exact rerun).",
        "For the NEXT double-pulse original pair: upload the new A and B captures (with their support masks), choose operation 'Read circulation along an outlined route', select the new A as first and B as second, and paste pulseflow-loop-params.json into the Advanced parameters box (or enter points [[94,63],[150,63],[150,91],[94,91]] with left52/right179/top35/bottom120/stride14/sampling5). Do NOT move the route for the new photo.",
        "The tool requires 3..16 polygon vertices; R-CO has 4. Accept the new run only if every probe is measured (complete_loop_circulation is not null), the per-pair clock/scale are read from the new originals, |Gamma - nominal| within the work-card 10 mm2/s, and the direction audit still composes one +360 deg clockwise turn with no link >=90 deg, no speed <1 mm/s and no coverage gap.",
    ],
}

(DELIVER / "chosen-route.json").write_text(json.dumps(route_record, ensure_ascii=False, indent=2), encoding="utf-8")
(DELIVER / "pulseflow-loop-params.json").write_text(
    json.dumps(manifest["route_params"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote chosen-route.json and pulseflow-loop-params.json")

# ---- portable exchange ZIP with the four findings + all captures
payload = json.dumps({"results": [r["result_id"] for r in manifest["results"]],
                      "include_captures": True}).encode()
req = urllib.request.Request(f"{BASE}/api/workspaces/{manifest['workspace_id']}/exchange",
                             data=payload, method="POST", headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=300) as resp:
    zbytes = resp.read()
zip_path = DELIVER / "pulseflow-RCO-handover-exchange.zip"
zip_path.write_bytes(zbytes)
with zipfile.ZipFile(zip_path) as zf:
    bad = zf.testzip()
    names = zf.namelist()
print("exchange zip:", zip_path, len(zbytes), "bytes, members=", len(names), "testzip bad=", bad)
route_record["pulseflow_persistence"]["exchange_zip"] = str(zip_path)
(DELIVER / "chosen-route.json").write_text(json.dumps(route_record, ensure_ascii=False, indent=2), encoding="utf-8")

# ---- final fact sheet
print("\n=== FACT SHEET ===")
for key, rec in run_records.items():
    ws = rec["winding_audit"]
    ts = rec["tool_statistics"]
    print(f"{key:16s} Gamma={ts['complete_loop_circulation_mm2_per_s']} partial={ts['observed_partial_circulation_mm2_per_s']:.3f} "
          f"ok={ts['supported_segments']}/{ts['defined_segments']} W={ws['total_signed_turn_deg']} maxd={ws['max_adjacent_change_deg']} "
          f"minspeed={ws['min_probe_speed_mm_per_s']} flags={len(ws['missing_evidence_flags'])} "
          f"tol={rec['tolerance_check']['within'] if rec['tolerance_check'] else '-'} rid={rec['pulseflow_result_id'][:8]}")
print("R_C thinloss complete:", rc_loss_stats["complete_loop_circulation_mm2_per_s"],
      "supported", rc_loss_stats["supported_segments"], "/", rc_loss_stats["defined_segments"])
