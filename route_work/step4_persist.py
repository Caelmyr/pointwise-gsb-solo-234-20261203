#!/usr/bin/env python3
"""Step 4: persist the R-CO handover route into the running PulseFlow service
through its real HTTP API: create workspace, upload captures, save the four
loop-circulation findings on the FIXED route, reproduce them, download plates."""
import json
import mimetypes
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = "http://127.0.0.1:20637"
IN = Path("/workspace/data/vortex-route-inputs")
BUILT = Path("/workspace/route_work/out")
DELIVER = Path("/workspace/data/vortex-route-output")
OUT = Path("/workspace/route_work/out")

CHOSEN = [[94, 63], [150, 63], [150, 91], [94, 91]]
ROUTE_PARAMS = {
    "left_px": 52, "right_px": 179, "top_px": 35, "bottom_px": 120,
    "grid_stride_px": 14, "loop_sampling_px": 5,
    "ruler_width_mm": 23.75, "ruler_height_mm": 14.75,
    "window_radius_px": 9, "maximum_shift_px": 6,
    "minimum_support": 0.83, "minimum_correlation": 0.58,
    "minimum_peak_gap": 0.10, "minimum_pattern_contrast": 4.0,
    "points": CHOSEN,
}

UPLOADS = [
    ("repeat-A", IN / "repeat-A.png", IN / "repeat-A-support.png",
     "R-CO-01 repeat-A (visit 7 exposure A, 75 ticks, 18.75 ms)"),
    ("repeat-B", IN / "repeat-B.png", IN / "repeat-B-support.png",
     "R-CO-02 repeat-B (visit 7 exposure B, 75 ticks, 18.75 ms)"),
    ("shear-A", IN / "shear-A.png", IN / "shear-A-support.png",
     "R-CO-03 shear-A (visit 8 exposure A, 100 ticks, 25 ms)"),
    ("shear-B", IN / "shear-B.png", IN / "shear-B-support.png",
     "R-CO-04 shear-B (visit 8 exposure B, 100 ticks, 25 ms)"),
    ("thinloss-B", IN / "vortex-thin-loss-B.png", IN / "vortex-thin-loss-B-support.png",
     "R-CO-05 vortex-thin-loss-B (visit 3 B; support mask has x=130 strip gap y35-119)"),
    ("vortex3-A", BUILT / "builtin-vortex-A.png", BUILT / "builtin-vortex-A-support.png",
     "R-CO-06 Clocked-vortex-A builtin (visit 3 exposure A, 100 ticks, full support)"),
    ("vortex3-B", BUILT / "builtin-vortex-B.png", BUILT / "builtin-vortex-B-support.png",
     "R-CO-07 Clocked-vortex-B builtin (visit 3 exposure B, 100 ticks, full support)"),
]

RUNS = [
    ("vortex3-builtin", ["vortex3-A", "vortex3-B"], "verified",
     "R-CO selection evidence (canonical Clocked vortex 3 A+B, 25 ms): 36/36 probes supported, "
     "complete circulation +95.42 mm2/s (analytic 92.12, err 3.30 <= card tolerance 10); "
     "direction audit +360.0 deg one positive clockwise turn; max link 25.6 deg <90; min speed 3.3 >1."),
    ("repeat7-return", ["repeat-A", "repeat-B"], "verified",
     "R-CO independent actual return repeat 7 A+B (75 ticks -> 18.75 ms; measured rulers 0.125 mm/px; "
     "pixel displacement scaled 0.75 so physical field agrees): 36/36; Gamma +88.43 mm2/s vs nominal 92.12 "
     "(err 3.69 <=10); winding +360.0 deg; max link 28.6 deg; no flags. Route unchanged for this return."),
    ("shear8-control", ["shear-A", "shear-B"], "note",
     "NEGATIVE CONTROL on the same fixed R-CO: evidence complete 36/36, all speeds 10.6-24.2 mm/s and no link "
     ">=90, but velocity directions oscillate ~58-124 deg and net signed turn is 0.0 deg (18 up / 18 down links): "
     "shear + uniform down-drift, NOT one vortex rotation. Per task rule this return is rejected as a vortex confirmation "
     "(scalar Gamma 87.4 is accidentally near the vortex nominal, proving circulation alone is insufficient)."),
    ("thinloss3-gap", ["vortex3-A", "thinloss-B"], "note",
     "COVER-GAP EXERCISE on R-CO with builtin Clocked vortex A + vortex-thin-loss-B (mask gap column x=130, y=35-119): "
     "tool reports 34/36 probes supported and complete_loop_circulation=null. The two refused probe segments are "
     "E1#8 at (129,63) crossing unit grid edge (122,63)-(136,63) at gap pixel (130,63), and E3#5 at (129,91) crossing "
     "(122,91)-(136,91) at (130,91); both corner vector sets are qualified but continuous original cover fails. "
     "Flagged for hold/verification; supplement re-covered grid edges before certifying this return."),
]


def call(method, path, payload=None, timeout=180):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


def multipart_upload(wid, tag, photo, mask, name):
    boundary = "----pfroute" + uuid.uuid4().hex
    chunks = []
    fields = {
        "name": name,
        "captured_at": "2026-12-02T08:00:00+00:00",
        "instrument": "Seeded program return camera for R-CO handover",
        "orientation": "upright",
        "light_mode": "transmitted",
        "specimen_kind": "flow-channel",
        "specimen_part": "second" if tag.endswith("B") else "first",
        "mm_per_pixel": "0.125",
        "notes": "vortex-route-inputs R-CO fixed handover route evidence",
    }
    for key, value in fields.items():
        chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode("utf-8"))
    photo_bytes = photo.read_bytes()
    ctype = mimetypes.guess_type(str(photo))[0] or "image/png"
    chunks.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{photo.name}\"\r\n"
        f"Content-Type: {ctype}\r\n\r\n".encode())
    chunks.append(photo_bytes)
    chunks.append(b"\r\n")
    if mask is not None:
        mask_bytes = mask.read_bytes()
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"support\"; filename=\"{mask.name}\"\r\n"
            f"Content-Type: image/png\r\n\r\n".encode())
        chunks.append(mask_bytes)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    body = b"".join(chunks)
    req = urllib.request.Request(
        f"{BASE}/api/workspaces/{wid}/captures", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"upload {tag} failed {exc.code}: {exc.read().decode('utf-8', 'replace')}")


def main():
    status, body, _ = call("GET", "/health")
    assert status == 200 and json.loads(body)["status"] == "ready", body
    print("health ok")

    status, body, _ = call("POST", "/api/workspaces", {
        "title": "涡核巡线交接 R-CO · Clocked vortex 固定站图 (gsb_solo_234_1)",
        "location": "/workspace/data/vortex-route-inputs"})
    assert status == 201, (status, body[:500])
    ws = json.loads(body)
    wid = ws["id"]
    print("workspace", wid, ws["title"])

    caps = {}
    for tag, photo, mask, name in UPLOADS:
        st, cap = multipart_upload(wid, tag, photo, mask, name)
        assert st == 201, (tag, st)
        caps[tag] = cap["id"]
        print(f"uploaded {tag:11s} -> {cap['id']} valid={cap['valid_fraction']} sha={cap['measurement']['original_sha256'][:12]}")

    status, body, _ = call("GET", f"/api/workspaces/{wid}")
    overview = json.loads(body)
    assert len(overview["captures"]) == len(UPLOADS), len(overview["captures"])
    id_by_name = {c["measurement"]["name"]: c["id"] for c in overview["captures"]}
    for tag, _, _, name in UPLOADS:
        assert id_by_name.get(name) == caps[tag]

    manifest = {"base": BASE, "workspace_id": wid, "workspace_title": ws["title"],
                "workspace_url": f"{BASE}/", "captures": {tag: caps[tag] for tag, *_ in UPLOADS},
                "route_params": ROUTE_PARAMS, "results": []}

    for key, tags, review_status, note in RUNS:
        capture_ids = [caps[t] for t in tags]
        status, body, _ = call("POST", f"/api/workspaces/{wid}/measure",
                               {"operation": "loop-circulation", "captures": capture_ids,
                                "params": ROUTE_PARAMS, "save": True})
        if status != 201:
            raise RuntimeError(f"measure/save {key} failed {status}: {body.decode('utf-8','replace')[:800]}")
        saved = json.loads(body)
        rid = saved["id"]
        report = saved["report"]
        st = report["statistics"]
        (OUT / f"api-saved-{key}.json").write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
        status, rep_body, _ = call("POST", f"/api/results/{rid}/reproduce", {})
        reproduce = json.loads(rep_body)
        (OUT / f"api-reproduce-{key}.json").write_text(json.dumps(reproduce, ensure_ascii=False, indent=2), encoding="utf-8")
        # review annotation
        rev_payload = {"status": review_status, "revision": 0, "reviewer": "route-selection-agent", "note": note}
        status, rev_body, _ = call("POST", f"/api/results/{rid}/review", rev_payload)
        review_ok = status in (200, 201)
        if not review_ok:
            print(f"  review {key} HTTP {status}: {rev_body.decode('utf-8','replace')[:300]}")
        # plate download
        status, plate, headers = call("GET", f"/api/results/{rid}/plate.png?layer=selection")
        plate_path = None
        if status == 200 and plate.startswith(b"\x89PNG"):
            plate_path = DELIVER / f"pulseflow-RCO-{key}-plate.png"
            plate_path.write_bytes(plate)
        entry = {"key": key, "result_id": rid, "capture_ids": capture_ids,
                 "review_status": review_status, "review_record_ok": review_ok,
                 "statistics": st, "eligibility": report.get("eligibility"),
                 "decision": report.get("decision"),
                 "reproduce_match": reproduce.get("match"),
                 "reproduce_report_match": reproduce.get("report_match"),
                 "plate": str(plate_path) if plate_path else None}
        manifest["results"].append(entry)
        print(f"saved {key:16s} rid={rid} Gamma={st['complete_loop_circulation_mm2_per_s']} "
              f"supported={st['supported_segments']}/{st['defined_segments']} reproduce={reproduce.get('match')} "
              f"review={review_status}/{review_ok} plate={'yes' if plate_path else 'no'}")

    (OUT / "api-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT / "api-manifest.json")
    print("OPEN", BASE, "workspace", wid)


if __name__ == "__main__":
    main()
