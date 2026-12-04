import sys, json, urllib.request, urllib.error
from pathlib import Path
BASE = "http://127.0.0.1:20637"
ROOT = Path("/workspace/data/section-flux-inputs")
CARD = json.loads((ROOT/"section-card.json").read_text())

def req(method, route, payload=None, raw=False):
    data = None if payload is None else (payload if raw else json.dumps(payload).encode())
    headers = {} if raw or payload is None else {"Content-Type":"application/json"}
    r = urllib.request.Request(BASE+route, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()

def multipart(fields, files):
    boundary = "----pfboundary7q"
    body = bytearray()
    for name, value in fields.items():
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
    for name, (filename, content, ctype) in files.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\n"
                 f"Content-Type: {ctype}\r\n\r\n").encode()
        body += content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return bytes(body), f"multipart/form-data; boundary={boundary}"

st, body = req("POST", "/api/workspaces", {"title":"Section flux aperture tickets"})
ws = json.loads(body)["id"]; print("workspace", ws)
ids = {}
for case in CARD["cases"]:
    cid = case["id"]
    ids[cid] = {}
    for exp, part in (("A","first"),("B","second")):
        cap = next(c for c in case["captures"] if c["exposure"]==("first" if exp=="A" else "second"))
        photo = (ROOT/cap["photo"]).read_bytes(); support = (ROOT/cap["support"]).read_bytes()
        fields = {"name":f"{cid}-{exp}","captured_at":"2026-01-14T15:30:00+00:00","instrument":"Teaching station camera",
                  "orientation":"upright","light_mode":"transmitted","specimen_kind":"flow-channel",
                  "specimen_part":part,"mm_per_pixel":"0.125","notes":"aperture exercise"}
        body, ctype = multipart(fields, {"photo":(cap["photo"],photo,"image/png"),
                                         "support":(cap["support"],support,"image/png")})
        st, resp = req("POST", f"/api/workspaces/{ws}/captures", body, raw=True)
        # urllib cannot set content-type on the request object above; redo with proper header
        r = urllib.request.Request(BASE+f"/api/workspaces/{ws}/captures", data=body, method="POST",
                                   headers={"Content-Type":ctype})
        with urllib.request.urlopen(r, timeout=60) as response:
            ids[cid][exp] = json.loads(response.read())["id"]
print("uploaded", sum(len(v) for v in ids.values()), "captures")

saved = []
for case in CARD["cases"]:
    cid = case["id"]
    params = {"ruler_width_mm":23.75,"ruler_height_mm":14.75,"window_radius_px":5,"maximum_shift_px":6,
              "minimum_support":0.83,"aperture_left_px":case["left_px"],"aperture_width_px":57}
    payload = {"operation":"section-flux","captures":[ids[cid]["A"],ids[cid]["B"]],"params":params,"save":True}
    st, body = req("POST", f"/api/workspaces/{ws}/measure", payload)
    assert st == 201, (cid, st, body[:200])
    result = json.loads(body)
    t = result["report"]["aperture_ticket"]
    saved.append(result["id"])
    print(cid, "saved", result["id"][:8], "signed", t["findings"]["signed_purposes"],
          "dir", t["findings"]["direction"], "net", t["findings"]["net_target_interval_mm2_per_s"],
          "retUp", t["findings"]["return_flow_interval_mm2_per_s"][1])
    # reproduce
    st, body = req("POST", f"/api/results/{result['id']}/reproduce", {})
    rep = json.loads(body)
    assert rep["match"], (cid, rep)
print("all", len(saved), "aperture findings saved and reproduced")

# Reopen one finding with a prior commitment
params = {"ruler_width_mm":23.75,"ruler_height_mm":14.75,"window_radius_px":5,"maximum_shift_px":6,
          "minimum_support":0.83,"aperture_left_px":81,"aperture_width_px":57,
          "prior_commitment_direction":"positive"}
st, body = req("POST", f"/api/workspaces/{ws}/measure",
               {"operation":"section-flux","captures":[ids["W13"]["A"],ids["W13"]["B"]],"params":params})
print("W13 reopen verdict:", json.loads(body)["report"]["aperture_ticket"]["findings"]["reopen_receipt"]["verdict"])

# invalid window width must be rejected
bad = dict(params); bad["aperture_width_px"]=58
st, body = req("POST", f"/api/workspaces/{ws}/measure",
               {"operation":"section-flux","captures":[ids["W13"]["A"],ids["W13"]["B"]],"params":bad})
print("width 58 rejected:", st==400, json.loads(body).get("error"))
