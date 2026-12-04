import json
from pathlib import Path
tickets = json.loads(Path("/workspace/work/section_flux/tickets/all-tickets.json").read_text())
order = ["W13","E14","W16","E17","W18","E19","W21"]
lines = []
lines.append("# Aperture forensic dossier — one ticket per independent trigger")
lines.append("")
lines.append("Each line is a separate trigger. One 57-native-column window is adopted per trigger; ports/strips")
lines.append("from different triggers are never combined. Net and return-flow are intervals over the common")
lines.append("feasible per-band values. Direction signs only when the net interval is strictly one side of zero.")
lines.append("Return signs only when its upper bound is <= 62 mm^2/s. Hidden target strips keep -22..22 mm/s.")
lines.append("")
for cid in order:
    t = tickets[cid]; f = t["findings"]; lay = t["layout"]; oe = t["original_evidence"]
    bal = t["ports"]["balance"]
    lines.append(f"## {cid}  (photographed pair {oe['photographed_pair']}, {oe['measured_interval_s']*1000:g} ms)")
    lines.append(f"- Adopted window: native cols {lay['aperture_left_px']}..{lay['aperture_right_exclusive_px']-1} "
                 f"({lay['aperture_width_px']} wide), rows {lay['first_row_px']}..{lay['last_row_exclusive_px']-1}.")
    lines.append(f"- Original evidence: {oe['first_original_name']} sha256 {oe['first_original_sha256'][:16]}…; "
                 f"support {oe['first_support_name']} sha256 {oe['first_support_sha256'][:16]}…; "
                 f"second {oe['second_original_name']} sha256 {oe['second_original_sha256'][:16]}…")
    ranged = [s["band"] for s in t["target_section"]["strips"] if not s["qualified"]]
    measured = [s["band"] for s in t["target_section"]["strips"] if s["qualified"]]
    lines.append(f"- Target x=135 measured bands {measured}; ranged (-22..22 mm/s) bands {ranged}.")
    if bal["all_ports_complete"]:
        lines.append(f"- Box balance {bal['box_balance_mm2_per_s']:.3f} mm^2/s (left {bal['left_rightward_flux_mm2_per_s']:.3f} "
                     f"+ top {bal['top_downward_flux_mm2_per_s']:.3f} - bottom {bal['bottom_downward_flux_mm2_per_s']:.3f}); "
                     f"all left/top/bottom strips read on this same pair.")
    else:
        miss = ", ".join(f"{m['port']}#{m['band']}" for m in bal["missing_port_bands"])
        lines.append(f"- Balance NOT usable: missing {miss}. Constraint cannot be applied to this trigger.")
    lines.append(f"- Net interval {f['net_target_interval_mm2_per_s']} mm^2/s -> direction **{f['direction']}**.")
    lines.append(f"- Return-flow interval {f['return_flow_interval_mm2_per_s']} mm^2/s (limit 62).")
    lines.append(f"- SIGNED purposes: {', '.join(f['signed_purposes']) if f['signed_purposes'] else 'none'}.")
    if f["actual_side_flow_bands"]:
        lines.append(f"- Actual side flow (recomputed top/bottom): " +
                     ", ".join(f"{s['port']}#{s['band']}={s['normal_flux_mm2_per_s']:.3f}" for s in f["actual_side_flow_bands"]))
    for d in f["deficits_for_next_shift"]:
        lines.append(f"- Next-shift deficit: {d}")
    lines.append("")
Path("/workspace/work/section_flux/tickets/APERTURE_DOSSIER.md").write_text("\n".join(lines))
print("\n".join(lines))
