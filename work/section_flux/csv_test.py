import sys, json, urllib.request
BASE="http://127.0.0.1:20637"
def get(route):
    with urllib.request.urlopen(BASE+route,timeout=60) as r: return r.status,r.read()
st,body=get("/api/workspaces"); ws=next(w["id"] for w in json.loads(body)["workspaces"] if w["title"]=="Section flux aperture tickets")
st,body=get(f"/api/workspaces/{ws}/results"); rid=json.loads(body)["results"][0]["id"]
st,data=get(f"/api/results/{rid}/table.csv?name=aperture_strips")
print("aperture_strips csv", st)
print(data.decode()[:400])
st,data=get(f"/api/results/{rid}/table.csv?name=statistics")
print("---statistics---"); print(data.decode()[:300])
