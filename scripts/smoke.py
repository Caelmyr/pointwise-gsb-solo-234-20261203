#!/usr/bin/env python3
"""Exercise real PulseFlow routes, original data and stored flow findings."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib import error, request
from zipfile import ZipFile


def http_client(base):
    def call(method, route, payload=None):
        contents=None if payload is None else json.dumps(payload).encode()
        entry=request.Request(base+route,data=contents,method=method,headers={"Content-Type":"application/json"})
        try:
            with request.urlopen(entry,timeout=70) as response:
                return response.status,response.read()
        except error.HTTPError as response:
            return response.code,response.read()
    return call


def upload_client(base):
    def call(route, fields):
        boundary="----pulseflow-smoke"
        chunks=[]
        for name,value in fields.items():
            if isinstance(value,tuple):
                filename,data=value
                chunks.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
                               f'filename="{filename}"\r\nContent-Type: application/zip\r\n\r\n').encode()+data+b"\r\n")
            else:
                chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        body=b"".join(chunks)+f"--{boundary}--\r\n".encode()
        entry=request.Request(base+route,data=body,method="POST",
                              headers={"Content-Type":f"multipart/form-data; boundary={boundary}"})
        try:
            with request.urlopen(entry,timeout=70) as response:
                return response.status,response.read()
        except error.HTTPError as response:
            return response.code,response.read()
    return call


SLIP_INPUTS=Path(__file__).resolve().parent.parent/"data"/"slip-interface-inputs"


def verify_slip(call,upload):
    """Sign one interface slip ticket from S22, then recheck it with the independent returns."""
    def data(method,route,payload=None,expected=200):
        state,body=call(method,route,payload)
        result=json.loads(body)
        assert state==expected,(route,state,result)
        return result

    workspace=data("POST","/api/workspaces",{"title":"Fluorescent interface slip bench","location":"teaching"},201)["id"]
    scope="/api/workspaces/"+workspace
    captures={}
    for name in ("S22","S23","S24","S25","S26","S27","S28"):
        blob=(SLIP_INPUTS/f"{name}.zip").read_bytes()
        preview=json.loads(upload(scope+"/intake/preview",{"bundle":(name+".zip",blob)})[1])
        state,body=upload(scope+"/intake/commit",{"bundle":(name+".zip",blob),"checksum":preview["checksum"]})
        committed=json.loads(body)
        assert state==200,(name,committed)
        for capture in committed["captures"]:
            captures[capture["measurement"]["name"]]=capture["id"]
    def pair(name,suffix):
        return [captures[f"Shear synthesis {name} {suffix} A"],captures[f"Shear synthesis {name} {suffix} B"]]

    ticket=data("POST",scope+"/measure",{"operation":"interface-slip","captures":pair("22","horizontal shear"),
                                         "params":{},"save":True},201)
    report=ticket["report"]
    stats=report["statistics"]
    assert stats["outcome"]=="certified" and stats["adopted_standoff_px"]==6.5,stats
    assert stats["guide_columns_before"]==44 and stats["guide_columns_after"]==44
    promises=report["promises"]
    assert abs(promises["minimum_common_support"]-106/121)<1e-4
    assert abs(promises["maximum_observed_distance_mm"]-1.4375)<1e-9
    assert stats["upper_normal_margin_mm_per_s"]<=2.5 and stats["lower_normal_margin_mm_per_s"]<=2.5
    assert stats["upper_edge_tangent_lo_mm_per_s"]>0 and stats["lower_edge_tangent_hi_mm_per_s"]<0
    assert len(report["standoff_candidates"])==13 and len(report["side_windows"])==2
    ticket_id=ticket["id"]
    assert data("POST",f"/api/results/{ticket_id}/reproduce",{})["match"]

    returns={"23":("normal confirmation","reused"),"24":("slanted drain junction","confirmed change"),
             "25":("guide missing","missing evidence"),"26":("physically translating guide","reused"),
             "27":("stronger direct evidence near the slow edge","reused"),
             "28":("occluded near edge with full guide","missing evidence")}
    outcomes={}
    for name,(suffix,expected) in returns.items():
        recheck=data("POST",scope+"/measure",{"operation":"interface-slip-recheck","captures":pair(name,suffix),
                                              "params":{"renew_result_id":ticket_id},"save":True},201)
        outcome=recheck["report"]["statistics"]["return_outcome"]
        assert outcome==expected,(name,outcome,expected)
        assert data("POST",f"/api/results/{recheck['id']}/reproduce",{})["match"]
        outcomes[name]=outcome
    moving=data("POST",scope+"/measure",{"operation":"interface-slip-recheck","captures":pair("26","physically translating guide"),
                                         "params":{"renew_result_id":ticket_id},"save":False})
    assert moving["report"]["statistics"]["guide_normal_shift_px"]==1.0
    occluded=data("POST",scope+"/measure",{"operation":"interface-slip-recheck","captures":pair("28","occluded near edge with full guide"),
                                           "params":{"renew_result_id":ticket_id},"save":False})
    evidence=occluded["report"]["new_usable_evidence"]
    assert evidence and evidence[0]["standoff_px"]==15.5 and occluded["report"]["ticket_promises"]==promises
    unavailable=data("POST",scope+"/measure",{"operation":"interface-slip","captures":pair("25","guide missing"),
                                              "params":{},"save":False})
    assert unavailable["report"]["statistics"]["outcome"]=="unavailable"
    no_ticket=data("POST",scope+"/measure",{"operation":"interface-slip-recheck","captures":pair("23","normal confirmation"),
                                            "params":{},"save":False},400)
    assert "slip ticket" in no_ticket["error"]
    return {"workspace":workspace,"ticket_id":ticket_id,"ticket_promises":promises,"return_outcomes":outcomes,
            "moving_guide_shift_px":moving["report"]["statistics"]["guide_normal_shift_px"],
            "occluded_new_evidence":evidence}


def verify(call):
    def data(method,route,payload=None,expected=200):
        state,body=call(method,route,payload)
        result=json.loads(body)
        assert state==expected,(route,state,result)
        return result

    assert data("GET","/health")=={"status":"ready","service":"pulseflow"}
    workspace=data("POST","/api/workspaces/demo",{})["id"]
    scope="/api/workspaces/"+workspace
    raw=data("GET",scope)["captures"]
    assert len(raw)==12
    groups={}
    for row in raw:
        label,role=row["measurement"]["name"].rsplit(" · ",1)
        assert row["measurement"]["synthetic"] and role in ("A","B")
        groups.setdefault(label,{})[role]=row["id"]
    names={key:[entry["A"],entry["B"]] for key,entry in groups.items()}
    main=names["Opposed channel shear"]
    equivalent=names["Earlier close pulse"]
    vortex=names["Clocked vortex"]
    covered=names["Independent covered return"]
    different=names["Independent changed return"]
    repeated=names["Periodic tracer pattern"]
    checks={}
    links={}

    def run(operation,sources,options=None,save=False,status=None):
        code=status if status is not None else 201 if save else 200
        result=data("POST",scope+"/measure",{"operation":operation,"captures":sources,
                                            "params":options or {},"save":save},code)
        return result

    def stats(operation,frames,opts=None,store=False):
        outcome=run(operation,frames,opts,store)
        record=outcome["report"]
        checks[operation]=record["statistics"]
        if store:
            links[operation]=outcome["id"]
            route="/api/results/"+outcome["id"]
            assert data("GET",route)["report"]==record
            assert data("POST",route+"/reproduce",{})["match"]
        return record

    clock=stats("timing-card",main[:1],store=True)["statistics"]
    assert clock["photographed_pair"]==1 and abs(clock["time_between_pulses_s"]-.025)<1e-9
    gauge=stats("camera-gauge",main[:1])["statistics"]
    assert abs(gauge["mm_per_native_pixel"]-.125)<1e-8
    both=stats("pair-support",covered)["statistics"]
    assert both["first_only"]==756 and both["second_only"]==0
    upper=stats("native-vector",main,{"x":69,"y":43},True)["vectors"][0]
    lower=run("native-vector",main,{"x":69,"y":108})["report"]["vectors"][0]
    assert upper["integer_dx_px"]==4 and abs(upper["u_mm_per_s"]-20)<.50
    assert lower["integer_dx_px"]==-3 and abs(lower["u_mm_per_s"]+15)<.50
    grid=stats("velocity-field",main,store=True)["statistics"]
    assert grid["observed_vectors"]>=64
    profile=stats("channel-profile",main)["statistics"]
    assert profile["minimum_forward_mm_per_s"]<-14 and profile["maximum_forward_mm_per_s"]>19
    flux=stats("section-flux",main,store=True)["statistics"]
    assert flux["sampled_forward_mm2_per_s"]>80 and flux["sampled_reverse_mm2_per_s"]<-55
    assert flux["section_net_mm2_per_s"] is not None
    reverse=stats("reverse-regions",main)["statistics"]
    assert reverse["accepted_reverse_stations"]>=20
    rotation=stats("local-rotation",vortex)["statistics"]
    assert rotation["qualified_gradients"]>=30 and rotation["maximum_rate_per_s"]>3
    replay_options={"left_px":40,"right_px":178,"top_px":31,"bottom_px":62}
    same=stats("field-repeat",main+equivalent,replay_options,True)["statistics"]
    assert same["outcome"]=="agrees",same
    other=run("field-repeat",main+different,replay_options)["report"]["statistics"]
    assert other["outcome"]=="changed" and other["changed_stations"]>=10
    bad=run("native-vector",[main[0],equivalent[1]],status=400)
    assert "same filmed timing" in bad["error"]
    no_evidence=run("native-vector",covered,{"x":135,"y":40})["report"]["vectors"][0]
    alias=run("native-vector",repeated,{"x":104,"y":66})["report"]["vectors"][0]
    assert not no_evidence["qualified"] and no_evidence["status"]=="missing original support"
    assert not alias["qualified"] and alias["status"]=="ambiguous alternate"
    lost_flux=run("section-flux",covered,{"section_x_px":135})["report"]["statistics"]
    assert lost_flux["unmeasured_width_mm"]>0 and lost_flux["section_net_mm2_per_s"] is None
    path=run("measured-streamline",main)["report"]["statistics"]
    loop=run("loop-circulation",vortex)["report"]["statistics"]
    balance=run("section-balance",main)["report"]["statistics"]
    assert path["recorded_stations"]>=15 and loop["complete_loop_circulation_mm2_per_s"]>30
    assert balance["conclusion"]=="consistent",balance
    images={}
    for operation in ("velocity-field","section-flux"):
        route="/api/results/"+links[operation]+"/velocity-plate.png"
        code,body=call("GET",route)
        assert code==200 and body.startswith(b"\x89PNG\r\n\x1a\n")
        images[operation]=sha256(body).hexdigest()
    status,archive=call("POST",scope+"/exchange",{"results":list(links.values()),"include_captures":True})
    assert status==200
    with ZipFile(BytesIO(archive)) as bundle:
        assert bundle.testzip() is None
        file_count=len(bundle.namelist())
    refs={}
    for kind,name in (("photo",""),("mask","?kind=mask")):
        state,contents=call("GET","/api/captures/"+main[0]+"/original"+name)
        assert state==200 and contents.startswith(b"\x89PNG")
        refs[kind]=sha256(contents).hexdigest()
    return {"workspace":workspace,"result_ids":links,"measurements":checks,"sample_captures":names,"negatives":
            {"changed_repeat":other,"wrong_timing_pair":bad,"mask_gap":no_evidence,"ambiguous_periodic":alias,"unresolved_flux":lost_flux},
            "transport_extras":{"supported_path":path,"closed_outline":loop,"two_sections":balance},
            "download_sha256":images,"source_bytes_sha256":refs,"exchange_sha256":sha256(archive).hexdigest(),
            "archive_members":file_count}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base",default="http://127.0.0.1:20637")
    parser.add_argument("--output",type=Path)
    opts=parser.parse_args()
    result=verify(http_client(opts.base))
    if SLIP_INPUTS.is_dir():
        result["interface_slip"]=verify_slip(http_client(opts.base),upload_client(opts.base))
    else:
        result["interface_slip"]="skipped: data/slip-interface-inputs is not present"
    text=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if opts.output:
        opts.output.write_text(text)
    else:
        print(text,end="")


if __name__=="__main__":
    main()
