#!/usr/bin/env python3
"""Step 3: export per-segment CSV, annotated sign plate and winding audit plate,
and extract the built-in Clocked vortex originals for workspace upload."""
import csv
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/route_work")

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from pfcommon import CARD, OUT_DIR  # noqa: E402
from pfcommon import evidence_pairs, builtin_vortex_frames  # noqa: E402

DELIVER = Path("/workspace/data/vortex-route-output")
DECISION = json.loads((OUT_DIR / "step2-decision.json").read_text(encoding="utf-8"))
GRID = json.loads((OUT_DIR / "grid-fields.json").read_text(encoding="utf-8"))
XS, YS = GRID["xs"], GRID["ys"]

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT_R, size)


def wrap_lines(draw, text, fnt, max_width):
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if draw.textlength(trial, font=fnt) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def header_band(width, blocks):
    """blocks: list of (text, size, bold, color). Returns band RGB image."""
    tmp = Image.new("RGB", (width, 10))
    td = ImageDraw.Draw(tmp)
    rendered = []
    total = 14
    for text, size, bold, color in blocks:
        fnt = font(size, bold)
        for line in wrap_lines(td, text, fnt, width - 24):
            rendered.append((line, fnt, color))
            total += size + 7
    total += 8
    band = Image.new("RGB", (width, total), (12, 18, 24))
    bd = ImageDraw.Draw(band)
    y = 8
    for line, fnt, color in rendered:
        bd.text((12, y), line, font=fnt, fill=color)
        y += fnt.size + 7
    return band


def compose_with_header(photo_img, band):
    out = Image.new("RGB", (photo_img.width, photo_img.height + band.height), (12, 18, 24))
    out.paste(band, (0, 0))
    out.paste(photo_img, (0, band.height))
    return out


def draw_arrow(draw, p0, p1, color, width=3, head=9):
    draw.line([p0, p1], fill=color, width=width)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    for da in (math.radians(155), -math.radians(155)):
        draw.line([p1, (p1[0] + head * math.cos(ang + da), p1[1] + head * math.sin(ang + da))],
                  fill=color, width=width)


def extract_builtin_media():
    va, vb = builtin_vortex_frames()
    for frame, tag in ((va, "builtin-vortex-A"), (vb, "builtin-vortex-B")):
        (OUT_DIR / f"{tag}.png").write_bytes(frame.original)
        (OUT_DIR / f"{tag}-support.png").write_bytes(frame.support_original)
        print("extracted", tag, len(frame.original), len(frame.support_original))


def write_csv():
    path = DELIVER / "per-segment-measurements.csv"
    role = {
        "vortex3-builtin": ("canonical Clocked vortex A+B (visit 3, 100 ticks)", "selection evidence"),
        "repeat7-return": ("repeat-A/B (visit 7, 75 ticks)", "actual return"),
        "shear8-control": ("shear-A/B (visit 8, 100 ticks)", "shear negative control"),
        "thinloss3-gap": ("builtin Clocked vortex A + vortex-thin-loss-B", "cover-gap exercise"),
    }
    ticks = {"vortex3-builtin": 100, "repeat7-return": 75, "shear8-control": 100, "thinloss3-gap": 100}
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["pair_key", "evidence_role", "capture_kind", "photographed_pair",
                    "pulse_ticks", "interval_s", "mm_per_pixel", "velocity_rate_mm_s_per_px",
                    "edge", "edge_from_x", "edge_from_y", "edge_to_x", "edge_to_y",
                    "probe_in_edge", "probe_x_native", "probe_y_native",
                    "u_mm_per_s", "v_mm_per_s", "speed_mm_per_s", "direction_deg_native_xy_down",
                    "next_link_smallarc_delta_deg", "closing_link",
                    "measured", "coverage_ok", "vector_corners_ok", "failure",
                    "physical_step_mm", "segment_circulation_mm2_per_s"])
        for key, run in DECISION["pair_runs"].items():
            st = run["statistics"]
            link_delta = {l["from"]: (l.get("delta_deg"), l["closing"]) for l in run["audit"]["links"]}
            et = {e["edge_index"]: e for e in run["edge_table"]}
            for r in run["probe_rows"]:
                v = r.get("velocity")
                label = f"E{r['edge']}#{r['probe_in_edge']}"
                delta, closing = link_delta.get(label, (None, False))
                e = et[r["edge"]]
                ang = (math.degrees(math.atan2(v["v"], v["u"])) % 360) if v else None
                w.writerow([key, role[key][1], role[key][0], st["photographed_pair"], ticks[key],
                            round(st["measured_interval_s"], 6), st["mm_per_native_pixel"],
                            round(st["mm_per_native_pixel"] / st["measured_interval_s"], 5),
                            r["edge"], e["from"][0], e["from"][1], e["to"][0], e["to"][1],
                            r["probe_in_edge"], r["source_x"], r["source_y"],
                            round(v["u"], 4) if v else None, round(v["v"], 4) if v else None,
                            round(v["speed"], 4) if v else None, round(ang, 2) if ang is not None else None,
                            delta, closing, r["measured"], r["coverage_ok"], r["velocity_ok"],
                            r["failure"] or "", round(r["physical_step_mm"], 5),
                            round(r["circulation_mm2_per_s"], 5) if r["circulation_mm2_per_s"] is not None else ""])
    print("wrote", path, path.stat().st_size, "bytes")


def make_sign_plate():
    pairs = evidence_pairs()
    rgb = pairs["vortex3-builtin"]["first"].rgb
    S = 4
    img = Image.fromarray(rgb).convert("RGB").resize(
        (rgb.shape[1] * S, rgb.shape[0] * S), Image.NEAREST)
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    d = ImageDraw.Draw(img)

    def P(x, y):
        return (x * S, y * S)

    for x in XS:
        od.line([P(x, YS[0]), P(x, YS[-1])], fill=(120, 200, 220, 40), width=1)
    for y in YS:
        od.line([P(XS[0], y), P(XS[-1], y)], fill=(120, 200, 220, 40), width=1)
    for y in YS:
        for x in XS:
            px, py = P(x, y)
            d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(150, 220, 235))

    gx = P(130, 0)[0]
    od.rectangle([gx - 3, P(0, 35)[1], gx + 3, P(0, 119)[1]], fill=(255, 60, 220, 95))
    d.line([P(130, 35), P(130, 119)], fill=(255, 80, 220), width=2)
    d.text((gx, P(0, 35)[1] - 12), "GAP x=130", font=font(13, True), fill=(255, 110, 230), anchor="mm")

    route = DECISION["routes"]["chosen_R_CO"]["vertices_native_px"]
    rcol = (236, 244, 194)
    pts = [P(x, y) for x, y in route]
    d.line(pts + [pts[0]], fill=(18, 18, 18), width=10)
    d.line(pts + [pts[0]], fill=rcol, width=5)
    for k, a in enumerate(route):
        b = route[(k + 1) % len(route)]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        draw_arrow(d, P(mx - ux * 10, my - uy * 10), P(mx + ux * 10, my + uy * 10),
                   (255, 255, 255), width=4, head=12)
    for k, (x, y) in enumerate(route, 1):
        px, py = P(x, y)
        d.ellipse([px - 8, py - 8, px + 8, py + 8], fill=(18, 18, 18), outline=rcol, width=3)
        d.text((px, py), f"V{k}", font=font(15, True), fill=rcol, anchor="mm")

    cx, cy = CARD["core"]
    px, py = P(cx, cy)
    d.ellipse([px - 13, py - 13, px + 13, py + 13], outline=(255, 70, 70), width=4)
    d.line([px - 20, py, px + 20, py], fill=(255, 70, 70), width=3)
    d.line([px, py - 20, px, py + 20], fill=(255, 70, 70), width=3)
    d.text((px, py - 26), "CORE", font=font(15, True), fill=(255, 90, 90), anchor="mm")

    ox, oy = CARD["outside"]
    px, py = P(ox, oy)
    d.regular_polygon((px, py, 12), 4, rotation=45, outline=(80, 230, 255), width=4)
    d.text((px - 18, py + 34), "OUTER", font=font(15, True), fill=(120, 240, 255), anchor="ra")

    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    band = header_band(img.width, [
        ("PulseFlow handover sign route R-CO — the single closed patrol line to print (clockwise)", 21, True, (236, 244, 194)),
        ("Vertices on existing fixed stations (native px): V1 (94,63) → V2 (150,63) → V3 (150,91) → V4 (94,91) → V1", 15, False, (210, 230, 235)),
        ("4 turning points (limit 16) · 12 unit grid edges of 14 px · perimeter 168 px = 21.00 mm at the measured 0.125 mm/px", 15, False, (210, 230, 235)),
        ("Red cross CORE (108,77): mandatory enclosed, not on the line. Cyan diamond OUTER (144,77): clicked outer check, enclosed.", 15, False, (255, 170, 170)),
        ("Magenta column x=130, y=35–119: missing original cover in vortex-thin-loss-B support mask; any grid edge crossing it is unusable.", 15, False, (255, 150, 235)),
        ("Measured circulation on this fixed line: +95.42 mm²/s (Clocked vortex visit 3 A+B, 25 ms) and +88.43 mm²/s (repeat visit 7 A+B, 18.75 ms); direction winding +360° on both.", 15, True, (170, 235, 190)),
    ])
    out = compose_with_header(img, band)
    path = DELIVER / "sign-route-plate.png"
    out.save(path)
    print("wrote", path, out.size)


def make_winding_plate():
    run = DECISION["pair_runs"]["vortex3-builtin"]
    pairs = evidence_pairs()
    rgb = pairs["vortex3-builtin"]["first"].rgb
    S = 4
    img = Image.fromarray(rgb).convert("RGB").resize((rgb.shape[1] * S, rgb.shape[0] * S), Image.NEAREST)
    d = ImageDraw.Draw(img)

    def P(x, y):
        return (x * S, y * S)

    route = DECISION["routes"]["chosen_R_CO"]["vertices_native_px"]
    d.line([P(x, y) for x, y in route] + [P(*route[0])], fill=(236, 244, 194), width=3)
    for r in run["probe_rows"]:
        v = r.get("velocity")
        if not v:
            continue
        x, y = r["source_x"], r["source_y"]
        u, vv, sp = v["u"], v["v"], v["speed"]
        if sp < 1e-9:
            continue
        Ln = min(20.0, 4.0 + sp * 0.9)
        ux, uy = u / sp, vv / sp
        p0 = P(x, y)
        p1 = (p0[0] + ux * Ln * S, p0[1] + uy * Ln * S)
        ang = (math.degrees(math.atan2(vv, u)) % 360) / 360.0
        col = (int(70 + 185 * abs(math.sin(math.radians(ang * 360)))),
               int(170 + 70 * math.cos(math.radians(ang * 360))), 255)
        draw_arrow(d, p0, p1, col, width=2, head=7)
    cx, cy = CARD["core"]
    d.ellipse([P(cx, cy)[0] - 9, P(cx, cy)[1] - 9, P(cx, cy)[0] + 9, P(cx, cy)[1] + 9],
              outline=(255, 70, 70), width=3)
    ox, oy = CARD["outside"]
    d.regular_polygon((P(ox, oy)[0], P(ox, oy)[1], 9), 4, rotation=45, outline=(80, 230, 255), width=3)

    band = header_band(img.width, [
        ("Direction winding audit along fixed line R-CO — Clocked vortex visit 3 A+B (36 probes, last→first closure included)", 19, True, (236, 244, 194)),
        ("Directions joined by the smaller-angle change between neighbours. Net signed turn +360.0° = one positive rotation matching the clockwise walk.", 15, False, (210, 230, 235)),
        ("All 36 adjacent links share the same sense; largest neighbour change 25.6° (< 90° flag); slowest probe speed ≈ 3.3 mm/s (> 1 mm/s); every probe has joint vector support and continuous cover.", 15, False, (170, 235, 190)),
        ("Arrows are PulseFlow bilinear interpolations of the qualified 10×7 fixed-station vectors at the 5 px integration probes; red ring = core (108,77); cyan diamond = outer check (144,77).", 14, False, (210, 230, 235)),
    ])
    out = compose_with_header(img, band)
    path = DELIVER / "winding-audit-plate.png"
    out.save(path)
    print("wrote", path, out.size)


def coefficient_fit():
    fits = {}
    for key, p in GRID["pairs"].items():
        S = p["stations"]
        arr = np.array([(x, y, S[f"{j},{i}"]["u_mm_per_s"], S[f"{j},{i}"]["v_mm_per_s"])
                       for j, y in enumerate(YS) for i, x in enumerate(XS) if S[f"{j},{i}"]["qualified"]])
        x, y, u, v = arr.T
        alpha, bu = np.linalg.lstsq(np.vstack([y - 77, np.ones_like(y)]).T, u, rcond=None)[0]
        gamma, bv = np.linalg.lstsq(np.vstack([x - 108, np.ones_like(x)]).T, v, rcond=None)[0]
        T, scl = p["interval_s"], p["mm_per_px"]
        fits[key] = {"u_slope_mm_s_per_px_y": round(float(alpha), 5), "u_intercept": round(float(bu), 4),
                     "v_slope_mm_s_per_px_x": round(float(gamma), 5), "v_intercept": round(float(bv), 4),
                     "pixel_coeff_u": round(float(-alpha * T / scl), 5),
                     "pixel_coeff_v": round(float(gamma * T / scl), 5),
                     "interval_s": T, "mm_per_px": scl}
    (OUT_DIR / "coefficient-fit.json").write_text(json.dumps(fits, indent=2), encoding="utf-8")
    print("coefficient fits written")


if __name__ == "__main__":
    extract_builtin_media()
    write_csv()
    make_sign_plate()
    make_winding_plate()
    coefficient_fit()
