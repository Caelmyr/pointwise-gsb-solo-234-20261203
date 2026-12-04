import sys, json, urllib.request, urllib.error
BASE="http://127.0.0.1:20637"
def req(method, route, payload):
    r=urllib.request.Request(BASE+route,data=json.dumps(payload).encode(),method=method,
                             headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(r,timeout=60) as resp: return resp.status,json.loads(resp.read())
    except urllib.error.HTTPError as e: return e.code,json.loads(e.read())

st,body=req("GET","/api/workspaces",None)
ws=next(w["id"] for w in body["workspaces"] if w["title"]=="Section flux aperture tickets")
st,body=req("GET",f"/api/workspaces/{ws}",None)
caps={c["measurement"]["name"]:c["id"] for c in body["captures"]}
pair=[caps["W13-A"],caps["W13-B"]]
base={"ruler_width_mm":23.75,"ruler_height_mm":14.75,"window_radius_px":5,"maximum_shift_px":6,
      "minimum_support":0.83,"aperture_left_px":81,"aperture_width_px":57}
def measure(params):
    return req("POST",f"/api/workspaces/{ws}/measure",
               {"operation":"section-flux","captures":pair,"params":params})

st,body=measure(base)
print("valid window:", st, body["report"]["aperture_ticket"]["findings"]["signed_purposes"])
bad=dict(base); bad["aperture_width_px"]=58
st,body=measure(bad); print("width 58 ->", st, body.get("error"))
bad=dict(base); del bad["aperture_left_px"]
st,body=measure(bad); print("missing left ->", st, body.get("error"))
bad=dict(base); bad["aperture_left_px"]=200
st,body=measure(bad); print("left 200 (window off detector) ->", st, body.get("error"))
# left edge that clips the target column: left=140 -> target x135 outside window, recorded not guessed
bad=dict(base); bad["aperture_left_px"]=140
st,body=measure(bad)
t=body["report"]["aperture_ticket"]
outside=[s for s in t["target_section"]["strips"] if s["status"]=="outside adopted optical window"]
print("left 140 accepted, target strips marked outside-window:", len(outside),
      "| signed:", t["findings"]["signed_purposes"])
