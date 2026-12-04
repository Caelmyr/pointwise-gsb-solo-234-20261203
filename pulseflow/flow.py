"""Physical channel reports from qualified native tracer displacements."""

from collections import Counter
from math import hypot

import numpy as np
from scipy.ndimage import label

from .aperture import aperture_ticket
from .field import Analysis, Pair, detector_arrays, measure_grid, placed_plane, sample_region, vector_at
from .values import InputError, integer, value_range


def section_stations(pair, options, settings):
    _, y0, _, y1 = sample_region(pair.shape, options)
    x = integer(options.get("section_x_px", 101), "Physical section detector column", 0, pair.shape[1]-1)
    imagery=detector_arrays(pair)
    output=[]
    for start in range(y0,y1,settings.stride):
        stop=min(y1,start+settings.stride)
        middle=(start+stop-1)//2
        sample=vector_at(pair,imagery,x,middle,settings)
        width=(stop-start)*pair.fixture.mm_per_px
        output.append(sample|{"integration_first_row":start,"integration_stop_row":stop,
                              "strip_width_mm":width,"distance_from_section_top_mm":(middle-y0)*pair.fixture.mm_per_px})
    return x,output


def channel_profile(first,second,options):
    pair=Pair.read(first,second,options)
    settings=Analysis.read(options)
    x,rows=section_stations(pair,options,settings)
    speeds=[row["u_mm_per_s"] for row in rows if row["qualified"]]
    return {"statistics":pair.observations()|{"section_column_px":x,"actual_sites":len(rows),"qualified_sites":len(speeds),
             "minimum_forward_mm_per_s":min(speeds,default=None),"maximum_forward_mm_per_s":max(speeds,default=None)},
            "section_profile":rows,"eligibility":{"eligible":bool(speeds)},
            "legend":"These are the measured rightward velocities across one physical channel section. Missing strips are holes in the profile."}, \
            placed_plane(pair.shape,rows,"u_mm_per_s")


def section_flux(first,second,options):
    if options.get("aperture_left_px") is not None or options.get("aperture_width_px") is not None:
        ticket, arrays = aperture_ticket(first, second, options)
        findings = ticket["findings"]
        flat_strips = []
        for role, key in (("target", "target_section"), ("left", "ports"), ("top", "ports"), ("bottom", "ports")):
            group = ticket[key]
            rows = group["strips"] if key == "target_section" else group[f"{role}_strips"]
            for row in rows:
                flat_strips.append({**row, "port": role})
        report = {
            "aperture_ticket": ticket,
            "aperture_strips": flat_strips,
            "statistics": {
                "photographed_pair": ticket["original_evidence"]["photographed_pair"],
                "aperture_left_px": ticket["layout"]["aperture_left_px"],
                "aperture_width_px": ticket["layout"]["aperture_width_px"],
                "net_target_lower_mm2_per_s": findings["net_target_interval_mm2_per_s"][0],
                "net_target_upper_mm2_per_s": findings["net_target_interval_mm2_per_s"][1],
                "return_flow_upper_mm2_per_s": findings["return_flow_interval_mm2_per_s"][1],
                "direction": findings["direction"],
                "signed_purposes": ",".join(findings["signed_purposes"]) or "none",
            },
            "eligibility": {"eligible": bool(findings["signed_purposes"])},
            "legend": "Forensic aperture ticket built only from the original cover of one trigger. "
                      "Unsupported target strips retain their certified speed interval; ports are never "
                      "combined across triggers and conflicting evidence is listed separately.",
        }
        return report, arrays
    pair=Pair.read(first,second,options)
    settings=Analysis.read(options)
    x,rows=section_stations(pair,options,settings)
    positive, negative, missing_width=0.,0.,0.
    for mark in rows:
        if mark["qualified"]:
            signed=mark["u_mm_per_s"]*mark["strip_width_mm"]
            positive+=max(0,signed)
            negative+=min(0,signed)
            mark["observed_contribution_mm2_per_s"]=signed
        else:
            missing_width+=mark["strip_width_mm"]
            mark["observed_contribution_mm2_per_s"]=None
    width=sum(row["strip_width_mm"] for row in rows)
    all_measured=missing_width==0.
    data={"section_column_px":x,"section_width_mm":width,
          "observed_width_mm":width-missing_width,"unmeasured_width_mm":missing_width,
          "sampled_forward_mm2_per_s":positive,"sampled_reverse_mm2_per_s":negative,
          "section_net_mm2_per_s":positive+negative if all_measured else None,
          "rows":[rows[0]["integration_first_row"],rows[-1]["integration_stop_row"]]}
    return {"statistics":pair.observations()|data,"section_contributions":rows,
            "eligibility":{"eligible":all_measured},
            "legend":"Signed plane flux is horizontal velocity times native strip width. It does not assume a depth profile and does not estimate across missing strips."}, \
            placed_plane(pair.shape,rows,"observed_contribution_mm2_per_s")


def reverse_regions(first,second,options):
    pair=Pair.read(first,second,options)
    settings=Analysis.read(options)
    _,xs,ys,rows=measure_grid(pair,options,settings)
    threshold=value_range(options.get("reverse_speed_floor_mm_per_s",1.),"Reversal magnitude floor",.10,4000.)
    min_cells=integer(options.get("minimum_reverse_stations",2),"Minimum distinct observed reverse sites",1,180)
    mask=np.asarray([site.get("u_mm_per_s",0.) <= -threshold and site["qualified"] for site in rows]).reshape(len(ys),len(xs))
    components,total=label(mask)
    groups=[]
    marked=set()
    for region in range(1,total+1):
        observed=np.argwhere(components==region)
        if len(observed)<min_cells:
            continue
        chosen=[rows[int(j)*len(xs)+int(i)] for j,i in observed]
        marked.update((sample["native_x"],sample["native_y"]) for sample in chosen)
        near_gap=False
        for j,i in observed:
            for row,col in ((j-1,i),(j+1,i),(j,i-1),(j,i+1)):
                if not (0<=row<len(ys) and 0<=col<len(xs)) or not rows[int(row)*len(xs)+int(col)]["qualified"]:
                    near_gap=True
        strongest=min(chosen,key=lambda sample:sample["u_mm_per_s"])
        groups.append({"region":region,"observed_stations":len(chosen),"edge_contains_unknown":near_gap,
                       "left_px":min(site["native_x"] for site in chosen),"right_px":max(site["native_x"] for site in chosen),
                       "top_px":min(site["native_y"] for site in chosen),"bottom_px":max(site["native_y"] for site in chosen),
                       "native_x":strongest["native_x"],"native_y":strongest["native_y"],
                       "largest_negative_mm_per_s":strongest["u_mm_per_s"]})
    return {"statistics":pair.observations()|{"observed_reverse_clusters":len(groups),"accepted_reverse_stations":len(marked),
             "unqualified_measurements":sum(not site["qualified"] for site in rows)},
            "reverse_clusters":groups,"vectors":rows,
            "legend":"Reverse regions are connected on the measured station lattice. The reported cluster boundary is open wherever it touches missing support."}, \
            placed_plane(pair.shape,rows,"u_mm_per_s",chosen=lambda sample:(sample["native_x"],sample["native_y"]) in marked)


def local_rotation(first,second,options):
    pair=Pair.read(first,second,options)
    settings=Analysis.read(options)
    _,xs,ys,rows=measure_grid(pair,options,settings)
    distance=pair.fixture.mm_per_px*settings.stride
    cols=len(xs)
    derivatives=[]
    for j,y in enumerate(ys):
        for i,x in enumerate(xs):
            item={"native_x":x,"native_y":y,"angular_rate_per_s":None}
            if j in (0,len(ys)-1) or i in (0,cols-1):
                derivatives.append(item | {"status":"outside complete neighbourhood"})
                continue
            centre=j*cols+i
            neighbours=[rows[k] for k in (centre,centre-1,centre+1,centre-cols,centre+cols)]
            if not all(point["qualified"] for point in neighbours):
                derivatives.append(item | {"status":"missing underlying vector"})
                continue
            _, left,right,upper,lower=neighbours
            dvy_dx=(right["v_mm_per_s"]-left["v_mm_per_s"])/(2*distance)
            dux_dy=(lower["u_mm_per_s"]-upper["u_mm_per_s"])/(2*distance)
            derivatives.append(item|{"status":"measured", "dv_dx_per_s":dvy_dx,"du_dy_per_s":dux_dy,
                                    "angular_rate_per_s":dvy_dx-dux_dy})
    rates=[row["angular_rate_per_s"] for row in derivatives if row["angular_rate_per_s"] is not None]
    return {"statistics":pair.observations()|{"qualified_gradients":len(rates),"unavailable_gradients":len(derivatives)-len(rates),
            "minimum_rate_per_s":min(rates,default=None),"maximum_rate_per_s":max(rates,default=None)},
            "rotation_stations":derivatives,"eligibility":{"eligible":bool(rates)},
            "legend":"Signed planar curl uses native x right and native y down. Each value needs a measured centre and all four neighbouring measured vectors."}, \
            placed_plane(pair.shape,derivatives,"angular_rate_per_s")


def pair_sets(frames, options):
    pairs=[]
    for first,last in (frames[:2],frames[2:]):
        pairs.append(Pair.read(first,last,options))
    a,b=pairs
    if a.pair_id==b.pair_id:
        raise InputError("Choose an independent photographed visit with a different timing tag for the return.")
    if a.shape!=b.shape or np.max(np.linalg.norm(np.array(a.fixture.points)-np.array(b.fixture.points),axis=1))>.65:
        raise InputError("The return does not image the same registered channel plane.")
    return a,b


def compare_fields(frames,options):
    prior,returning=pair_sets(frames,options)
    settings=Analysis.read(options)
    _,_,_,expected=measure_grid(prior,options,settings)
    _,_,_,received=measure_grid(returning,options,settings)
    limit=value_range(options.get("repeat_tolerance_mm_per_s",2.),"Allowed measured vector difference",.10,4000.)
    minimum=value_range(options.get("required_common_grid_fraction",.65),"Required common measured stations",.25,1)
    comparisons=[]
    for first,last in zip(expected,received,strict=True):
        one={"native_x":first["native_x"],"native_y":first["native_y"],"reference_has_measurement":first["qualified"],
             "return_has_measurement":last["qualified"]}
        if first["qualified"] and last["qualified"]:
            du=last["u_mm_per_s"]-first["u_mm_per_s"]
            dv=last["v_mm_per_s"]-first["v_mm_per_s"]
            delta=hypot(du,dv)
            comparisons.append(one|{"delta_mm_per_s":delta,"du_mm_per_s":du,"dv_mm_per_s":dv,
                                    "status":"changed" if delta>limit else "agrees"})
        else:
            comparisons.append(one|{"status":"missing measured witness"})
    statuses=Counter(row["status"] for row in comparisons)
    coverage=(statuses["agrees"]+statuses["changed"])/len(comparisons)
    accepted=statuses["changed"]==0 and coverage>=minimum
    decision="changed" if statuses["changed"] else "agrees" if accepted else "insufficient common evidence"
    return {"statistics":{"reference_pair":prior.pair_id,"independent_return_pair":returning.pair_id,
                         "original_pulse_seconds":prior.interval,"return_pulse_seconds":returning.interval,
                         "common_vector_fraction":coverage,"agreed_stations":statuses["agrees"],
                         "changed_stations":statuses["changed"],"missing_stations":statuses["missing measured witness"],
                         "outcome":decision}, "matched_stations":comparisons,"eligibility":{"eligible":accepted},
            "legend":"Each visit uses its own timing, then the signed vectors are compared at the same imaged physical stations."}, \
            placed_plane(prior.shape,comparisons,"delta_mm_per_s",chosen=lambda row:row["status"]=="changed")


def section_balance(first,second,options):
    pair=Pair.read(first,second,options)
    settings=Analysis.read(options)
    upstream=integer(options.get("upstream_column_px",70),"Upstream detector column",0,pair.shape[1]-2)
    downstream=integer(options.get("downstream_column_px",152),"Downstream detector column",upstream+1,pair.shape[1]-1)
    floor=value_range(options.get("maximum_net_difference_mm2_per_s",6.),"Permitted section imbalance",.01,50000)
    scale=pair.fixture.mm_per_px
    _, entrance=section_stations(pair,options|{"section_x_px":upstream},settings)
    _, exit=section_stations(pair,options|{"section_x_px":downstream},settings)
    matched=[]
    unsupported_width=0.
    observed_in,observed_out=0.,0.
    for a,b in zip(entrance,exit,strict=True):
        width=a["strip_width_mm"]
        assert width==b["strip_width_mm"]
        measured=a["qualified"] and b["qualified"]
        if measured:
            sample_in=a["u_mm_per_s"]*width
            sample_out=b["u_mm_per_s"]*width
            observed_in+=sample_in
            observed_out+=sample_out
            difference=sample_out-sample_in
        else:
            unsupported_width+=width
            sample_in=sample_out=difference=None
        matched.append({"native_x":a["native_x"],"native_y":a["native_y"],
                        "second_native_x":b["native_x"],"strip_width_mm":width,
                        "upstream_qualified":a["qualified"],"downstream_qualified":b["qualified"],
                        "measured_upstream_mm2_per_s":sample_in,"measured_downstream_mm2_per_s":sample_out,
                        "strip_net_change_mm2_per_s":difference})
    complete=unsupported_width==0.
    total_change=(observed_out-observed_in) if complete else None
    passed=complete and abs(total_change)<=floor
    return {"statistics":pair.observations()|{"detector_separation_mm":(downstream-upstream)*scale,
             "unsupported_strip_width_mm":unsupported_width,"common_strip_upstream_mm2_per_s":observed_in,
             "common_strip_downstream_mm2_per_s":observed_out,"total_net_change_mm2_per_s":total_change,
             "allowed_measured_difference_mm2_per_s":floor,
             "conclusion":"consistent" if passed else "observed imbalance" if complete else "missing original evidence"},
            "balanced_strips":matched,"eligibility":{"eligible":passed},
            "legend":"Compares the observed signed plane flux through two fixed sections. Interpret as a balance only if no side or out-of-plane flow is assumed."}, \
            placed_plane(pair.shape,matched,"strip_net_change_mm2_per_s")
