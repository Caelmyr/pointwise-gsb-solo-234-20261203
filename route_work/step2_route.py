#!/usr/bin/env python3
"""Step 2: search the fixed station graph, certify the adopted route on every
evidence pair with PulseFlow's loop tool, and run the winding audit."""
import json
import sys
from pathlib import Path

sys.path.insert(0, "/workspace/route_work")
from pfcommon import CARD, OUT_DIR, TOOL_OPTIONS, evidence_pairs  # noqa: E402
from route_core import (CHOSEN, CORE_ONLY, MAP_RING, XS, YS, point_in_polygon_strict,
                         perimeter_px, expanded_unit_edges, turn_count_from_units,
                         probe_plan, evaluate_plan, polygon_feasible, direction_audit,
                         all_rectangles, short_cycles, lattice_for, gap_unit_edges,
                         shoelace_sign)  # noqa: E402

from pulseflow.circuit import observed_loop  # noqa: E402

DELIVER = Path("/workspace/data/vortex-route-output")
DELIVER.mkdir(parents=True, exist_ok=True)
CORE = tuple(CARD["core"])
OUTER = tuple(CARD["outside"])


def route_summary(verts, name):
    units = expanded_unit_edges(verts)
    return {
        "name": name,
        "vertices_native_px": verts,
        "vertex_count": len(verts),
        "turn_count": turn_count_from_units(units),
        "unit_grid_edges": len(units),
        "perimeter_px": perimeter_px(verts),
        "perimeter_mm": perimeter_px(verts) * CARD["upload_mm_per_pixel"],
        "ordered_unit_edges": [[list(a), list(b)] for a, b in units],
        "clockwise_screen": shoelace_sign(verts) > 0,
        "core_strict_inside": point_in_polygon_strict(CORE, verts),
        "outside_strict_inside": point_in_polygon_strict(OUTER, verts),
        "core_on_line": not point_in_polygon_strict(CORE, verts) and _on_any(CORE, verts),
    }


def _on_any(p, verts):
    from route_core import on_segment
    return any(on_segment(p, verts[k], verts[(k + 1) % len(verts)]) for k in range(len(verts)))


def official_run(pair_key, spec, verts):
    options = dict(TOOL_OPTIONS)
    options["points"] = verts
    report, arrays = observed_loop(spec["first"], spec["second"], options)
    pair, lattice = lattice_for(spec)
    plan = probe_plan(verts)
    rows = evaluate_plan(lattice, plan, pair.fixture.mm_per_px)
    audit = direction_audit(rows)
    # cross-check our faithful probe replication against the tool report
    tool_rows = report["outline_stations"]
    assert len(tool_rows) == len(rows), (len(tool_rows), len(rows))
    max_circ_diff = 0.0
    for tr, mr in zip(tool_rows, rows):
        assert tr["edge"] == mr["edge"] and abs(tr["source_x"] - mr["source_x"]) < 1e-6
        assert tr["measured"] == mr["measured"]
        if tr["observed_circulation_mm2_per_s"] is not None and mr["circulation_mm2_per_s"] is not None:
            max_circ_diff = max(max_circ_diff, abs(tr["observed_circulation_mm2_per_s"]
                                                   - mr["circulation_mm2_per_s"]))
    edge_table = []
    for e in range(1, len(verts) + 1):
        er = [r for r in rows if r["edge"] == e]
        accepted = [r for r in er if r["measured"] and r["circulation_mm2_per_s"] is not None]
        edge_table.append({
            "edge_index": e,
            "from": verts[e - 1], "to": verts[e % len(verts)],
            "probes": len(er), "supported_probes": len(accepted),
            "circulation_mm2_per_s": round(sum(r["circulation_mm2_per_s"] for r in accepted), 4),
            "min_speed_mm_per_s": round(min((r["velocity"]["speed"] for r in er if r["velocity"]), default=None), 3),
            "max_abs_direction_link_deg": max(
                (abs(l["delta_deg"]) for l in audit["links"]
                 if l.get("delta_deg") is not None and (
                     (l["from"].startswith(f"E{e}#") and not l["closing"]) or
                     (l["to"].startswith(f"E{e}#") and l["closing"]))), default=0.0),
            "failing_probes": [{"probe": f"E{r['edge']}#{r['probe_in_edge']}",
                                "point": [r["source_x"], r["source_y"]], "reason": r["failure"]}
                               for r in er if not r["measured"]],
        })
    return {
        "pair_key": pair_key,
        "kind": spec["kind"],
        "statistics": report["statistics"],
        "tool_replication_max_circ_diff": max_circ_diff,
        "edge_table": edge_table,
        "audit": audit,
        "probe_rows": [{k: v for k, v in r.items() if k != "velocity"} |
                       ({"velocity": r["velocity"]} if r["velocity"] else {}) for r in rows],
        "tool_report_statistics": report["statistics"],
        "tool_eligibility": report["eligibility"],
        "legend": report["legend"],
    }


def analytic_vortex_circulation(interval_s, mm_per_px=0.125, coeff_px=0.047,
                                core=(108, 77), verts=CHOSEN):
    """Green's theorem value for the documented Clocked vortex linear field
    u = -coeff*(y-77)*s/T, v = +coeff*(x-108)*s/T (mm/s), route in native px."""
    area = 0.0
    for k, a in enumerate(verts):
        b = verts[(k + 1) % len(verts)]
        area += a[0] * b[1] - b[0] * a[1]
    area2 = abs(area) / 2.0  # shoelace area in px^2
    k_mm = coeff_px * mm_per_px / interval_s  # (mm/s)/px
    return 2.0 * k_mm * mm_per_px * area2, area2


def main():
    pairs = evidence_pairs()
    decision = {"card": CARD, "grid": {"xs": XS, "ys": YS}, "routes": {}, "pair_runs": {}}

    # ---- graph search evidence lattice = canonical clean vortex pair
    pair3, lat3 = lattice_for(pairs["vortex3-builtin"])
    print(f"selection lattice: pair={pair3.pair_id} interval={pair3.interval}")

    rects = all_rectangles()
    for r in rects:
        r["core_inside"] = point_in_polygon_strict(CORE, r["verts"])
        r["outside_inside"] = point_in_polygon_strict(OUTER, r["verts"])
        feas = polygon_feasible(lat3, r["verts"], pair3.fixture.mm_per_px)
        r["vortex3_complete"] = feas["complete"]
        r["probe_count"] = feas["probes"]
    both = [r for r in rects if r["core_inside"] and r["outside_inside"] and r["vortex3_complete"]]
    core_only = [r for r in rects if r["core_inside"] and r["vortex3_complete"]]
    print(f"rectangles total={len(rects)}; core+outside+evidenced={len(both)}; core+evidenced={len(core_only)}")
    both_sorted = sorted(both, key=lambda r: (r["perimeter_px"], r["unit_edges"], r["verts"]))
    core_sorted = sorted(core_only, key=lambda r: (r["perimeter_px"], r["unit_edges"], r["verts"]))
    print("shortest both:", [(r["verts"], r["perimeter_px"]) for r in both_sorted[:5]])
    print("shortest core:", [(r["verts"], r["perimeter_px"]) for r in core_sorted[:5]])
    decision["rectangle_search"] = {
        "total_rectangles": len(rects),
        "shortest_core_only": core_sorted[0],
        "shortest_core_and_outside": both_sorted[0] if both_sorted else None,
        "shortest_both_top5": [{"verts": r["verts"], "perimeter_px": r["perimeter_px"],
                                "probes": r["probe_count"]} for r in both_sorted[:5]],
        "all_both_candidates": [{"verts": r["verts"], "perimeter_px": r["perimeter_px"],
                                 "span_x": r["span_x"], "span_y": r["span_y"],
                                 "probe_count": r["probe_count"]} for r in both_sorted],
    }

    cyc = short_cycles(12)
    cyc_info = []
    for c in cyc:
        cyc_info.append({
            "verts": c, "perimeter_px": perimeter_px(c),
            "unit_edges": len(expanded_unit_edges(c)),
            "turns": turn_count_from_units(expanded_unit_edges(c)),
            "core_inside": point_in_polygon_strict(CORE, c),
            "outside_inside": point_in_polygon_strict(OUTER, c),
            "vortex3_complete": polygon_feasible(lat3, c, pair3.fixture.mm_per_px)["complete"],
        })
    cyc_both = [c for c in cyc_info if c["core_inside"] and c["outside_inside"]]
    cyc_core = [c for c in cyc_info if c["core_inside"]]
    print(f"cycles<=12 edges: {len(cyc_info)}; core-containing={len(cyc_core)}; both={len(cyc_both)}")
    print("min cycle perimeter core:", min((c["perimeter_px"] for c in cyc_core), default=None))
    print("min cycle perimeter both:", min((c["perimeter_px"] for c in cyc_both), default=None))
    decision["short_cycle_proof"] = {
        "max_unit_edges_enumerated": 12,
        "cycles_found": len(cyc_info),
        "core_containing": sorted([{"verts": c["verts"], "perimeter_px": c["perimeter_px"],
                                    "turns": c["turns"], "outside_inside": c["outside_inside"],
                                    "complete": c["vortex3_complete"]} for c in cyc_core],
                                 key=lambda c: c["perimeter_px"])[:12],
        "both_containing": sorted([{"verts": c["verts"], "perimeter_px": c["perimeter_px"],
                                    "turns": c["turns"], "complete": c["vortex3_complete"]}
                                   for c in cyc_both], key=lambda c: c["perimeter_px"]),
    }

    # ---- route summaries
    for name, verts in (("chosen_R_CO", CHOSEN), ("core_only_R_C", CORE_ONLY), ("map_ring_ROUT", MAP_RING)):
        decision["routes"][name] = route_summary(verts, name)

    # ---- official PulseFlow loop runs + audits for the adopted route on all pairs
    for key, spec in pairs.items():
        run = official_run(key, spec, CHOSEN)
        decision["pair_runs"][key] = run
        st = run["statistics"]
        au = run["audit"]
        print(f"\n=== CHOSEN on {key}: complete={st['complete_loop_circulation_mm2_per_s'] is not None} "
              f"supported={st['supported_segments']}/{st['defined_segments']} "
              f"Gamma={st['complete_loop_circulation_mm2_per_s']} "
              f"partial={st['observed_partial_circulation_mm2_per_s']:.3f} "
              f"turn={au['total_signed_turn_deg']} W={au['winding_turns']} "
              f"positive={au['composes_one_positive_rotation']}")
        print("  edge Γ:", [(e["edge_index"], e["circulation_mm2_per_s"], e["supported_probes"],
                             e["probes"], e["failing_probes"]) for e in run["edge_table"]])
        print("  flags:", {k: (len(v) if isinstance(v, list) else v) for k, v in au["flags"].items()})

    # ---- alternative routes on canonical pair for the conflict record
    decision["alternative_runs"] = {}
    for name, verts in (("core_only_R_C", CORE_ONLY), ("map_ring_ROUT", MAP_RING)):
        run = official_run("vortex3-builtin", pairs["vortex3-builtin"], verts)
        decision["alternative_runs"][name] = {
            "statistics": run["statistics"], "edge_table": run["edge_table"],
            "audit_summary": {"total_signed_turn_deg": run["audit"]["total_signed_turn_deg"],
                              "winding_turns": run["audit"]["winding_turns"],
                              "composes_one_positive_rotation": run["audit"]["composes_one_positive_rotation"],
                              "flags": {k: v for k, v in run["audit"]["flags"].items()}},
        }
        print(f"\n=== ALT {name} vortex3: Gamma={run['statistics']['complete_loop_circulation_mm2_per_s']} "
              f"probes={run['statistics']['defined_segments']} turn={run['audit']['total_signed_turn_deg']}")

    # ---- gap edge map for the thin-loss pair
    pair_loss, lat_loss = lattice_for(pairs["thinloss3-gap"])
    blocked = gap_unit_edges(lat_loss)
    decision["thinloss_blocked_unit_edges"] = blocked
    chosen_units = set(tuple(map(tuple, e)) for e in decision["routes"]["chosen_R_CO"]["ordered_unit_edges"])
    decision["thinloss_blocked_on_chosen"] = [b for b in blocked
                                              if tuple(map(tuple, b["edge"])) in chosen_units]
    print("\nthinloss blocked grid unit edges total:", len(blocked))
    print("blocked on CHOSEN units:", decision["thinloss_blocked_on_chosen"])

    # ---- tolerance reference for the vortex scene on the chosen route
    gamma_ref_3, area = analytic_vortex_circulation(0.025)
    gamma_ref_7, _ = analytic_vortex_circulation(0.01875)
    decision["analytic_reference"] = {
        "field": "u_mm/s=-0.047*(y-77)*0.125/T; v_mm/s=+0.047*(x-108)*0.125/T (Clocked vortex generator)",
        "route_area_px2": area,
        "gamma_reference_vortex3_T25ms_mm2_per_s": round(gamma_ref_3, 3),
        "gamma_reference_repeat7_T18.75ms_same_physical_field_mm2_per_s": round(gamma_ref_7, 3),
        "tolerance_mm2_per_s": CARD["circulation_tolerance_mm2_per_s"],
    }
    for key, ref in (("vortex3-builtin", gamma_ref_3), ("repeat7-return", gamma_ref_7)):
        g = decision["pair_runs"][key]["statistics"]["complete_loop_circulation_mm2_per_s"]
        decision["pair_runs"][key]["tolerance_check"] = {
            "reference_gamma_mm2_per_s": round(ref, 3),
            "measured_gamma_mm2_per_s": g,
            "abs_error_mm2_per_s": round(abs(g - ref), 3) if g is not None else None,
            "within_card_tolerance_10": (g is not None and abs(g - ref) <= CARD["circulation_tolerance_mm2_per_s"]),
        }
        print(f"tolerance {key}: measured={g:.3f} ref={ref:.3f} "
              f"err={abs(g-ref):.3f} pass={abs(g-ref)<=10}")

    (OUT_DIR / "step2-decision.json").write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding="utf-8")
    (DELIVER / "route-decision.json").write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nwrote", OUT_DIR / "step2-decision.json", "and", DELIVER / "route-decision.json")


if __name__ == "__main__":
    main()
