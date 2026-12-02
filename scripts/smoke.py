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
    text=json.dumps(verify(http_client(opts.base)),ensure_ascii=False,indent=2)+"\n"
    if opts.output:
        opts.output.write_text(text)
    else:
        print(text,end="")


if __name__=="__main__":
    main()
