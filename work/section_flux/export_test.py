import sys, json, urllib.request, urllib.error
BASE="http://127.0.0.1:20637"
def get(route):
    r=urllib.request.Request(BASE+route)
    try:
        with urllib.request.urlopen(r,timeout=60) as resp: return resp.status,resp.read(),resp.headers.get("Content-Type")
    except urllib.error.HTTPError as e: return e.code,e.read(),e.headers.get("Content-Type")
def post(route,payload):
    r=urllib.request.Request(BASE+route,data=json.dumps(payload).encode(),method="POST",
                             headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(r,timeout=60) as resp: return resp.status,resp.read()
    except urllib.error.HTTPError as e: return e.code,e.read()

st,body,_=get("/api/workspaces"); ws=next(w["id"] for w in json.loads(body)["workspaces"] if w["title"]=="Section flux aperture tickets")
st,body,_=get(f"/api/workspaces/{ws}/results"); rid=json.loads(body)["results"][0]["id"]
for table in ("statistics",):
    st,data,ct=get(f"/api/results/{rid}/table.csv?name={table}")
    print(table, st, ct)
# strip list tables exist (target strips live under nested aperture_ticket, not top-level; check which top-level tables exist)
st,body,_=get(f"/api/results/{rid}"); rep=json.loads(body)
print("top-level list tables available:", [k for k,v in rep["report"].items() if isinstance(v,list) and v and isinstance(v[0],dict)])
# grid csv
st,data,ct=get(f"/api/results/{rid}/grid.csv")
print("grid.csv", st, ct, "bytes", len(data))
# layers
st,body,_=get(f"/api/results/{rid}/layers"); print("layers:", json.loads(body))
# field sheet PDF
st,data=post(f"/api/workspaces/{ws}/field-sheet.pdf",{"results":[rid]})
print("field-sheet.pdf", st, "bytes", len(data), "head", data[:5])
# evidence view selection layer
st,data,ct=get(f"/api/results/{rid}/view.png?layer=selection"); print("selection view", st, data[:8])
st,data,ct=get(f"/api/results/{rid}/view.png?layer=uncertain"); print("uncertain view", st, data[:8])
