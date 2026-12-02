"""Bounded spatial transport checks on the supported measured velocity lattice."""

from bisect import bisect_right
from dataclasses import dataclass
from math import ceil, hypot

import numpy as np

from .field import Analysis, Pair, measure_grid, native_point
from .values import InputError, integer, sequence, value_range


@dataclass(frozen=True)
class Lattice:
    xs: list
    ys: list
    rows: list
    original_support: np.ndarray

    @classmethod
    def from_pair(cls,pair,options):
        settings=Analysis.read(options)
        _bounds,xs,ys,rows=measure_grid(pair,options,settings)
        if len(xs)<2 or len(ys)<2:
            raise InputError("Use at least two actual measurement columns and rows for a transport path.")
        return cls(xs,ys,rows,pair.before.valid & pair.after.valid)

    def safe_segment(self,start,end):
        sx,sy=start
        ex,ey=end
        count=max(1,ceil(hypot(ex-sx,ey-sy)*2))
        for fraction in np.linspace(0.,1.,count+1):
            x,y=round(sx+(ex-sx)*fraction),round(sy+(ey-sy)*fraction)
            if not (0<=x<self.original_support.shape[1] and 0<=y<self.original_support.shape[0] and self.original_support[y,x]):
                return False
        return True

    def velocity(self,x,y):
        if not (self.xs[0]<=x<=self.xs[-1] and self.ys[0]<=y<=self.ys[-1]):
            return None
        i=min(len(self.xs)-2,bisect_right(self.xs,x)-1)
        j=min(len(self.ys)-2,bisect_right(self.ys,y)-1)
        xf=(x-self.xs[i])/(self.xs[i+1]-self.xs[i])
        yf=(y-self.ys[j])/(self.ys[j+1]-self.ys[j])
        corners=[self.rows[r*len(self.xs)+c] for r,c in ((j,i),(j,i+1),(j+1,i),(j+1,i+1))]
        if not all(row["qualified"] for row in corners):
            return None
        weights=((1-xf)*(1-yf),xf*(1-yf),(1-xf)*yf,xf*yf)
        data=(sum(weight*row["u_mm_per_s"] for weight,row in zip(weights,corners,strict=True)),
              sum(weight*row["v_mm_per_s"] for weight,row in zip(weights,corners,strict=True)))
        return data, tuple([row["native_x"],row["native_y"]] for row in corners)


def set_at(image,point,value):
    x,y=round(point[0]), round(point[1])
    image[max(0,y-1):y+2,max(0,x-1):x+2]=value


def path_round(point):
    return tuple(round(value,5) for value in point)


def follow(bench,start,step,limit,direction,speed_minimum):
    if not bench.safe_segment(start,start):
        return [],"the source station lies in an original support gap"
    location=start
    states=[]
    visited=set()
    for index in range(limit):
        drift=bench.velocity(*location)
        if drift is None:
            return states,"missing four supporting vector stations"
        (u,v),witnesses=drift
        speed=hypot(u,v)
        states.append({"station":index,"source_x":location[0],"source_y":location[1],
                       "u_mm_per_s":u,"v_mm_per_s":v,"speed_mm_per_s":speed,"witness_stations":list(witnesses)})
        if speed<speed_minimum:
            return states,"measured near-stagnation"
        direct=np.array([u,v])/speed
        middle=tuple(np.array(location)+direct*step*direction/2)
        midpoint=bench.velocity(*middle)
        if midpoint is None:
            return states,"missing vector support before the step midpoint"
        movement, _=midpoint
        intermediate_speed=hypot(*movement)
        if intermediate_speed<speed_minimum:
            return states,"intermediate near-stagnation"
        delta=np.array(movement)*step*direction/intermediate_speed
        next_point=path_round(np.array(location)+delta)
        if not bench.safe_segment(location,next_point):
            return states,"path intersects a true detector support gap"
        cell=tuple(round(value/step) for value in next_point)
        if len(visited)>2 and cell in visited:
            return states,"revisited earlier measured location"
        visited.add(tuple(round(value/step) for value in location))
        location=next_point
    return states,"requested measurement length completed"


def streamline(first,second,options):
    pair=Pair.read(first,second,options)
    lattice=Lattice.from_pair(pair,options)
    launch=native_point(pair.shape,options,(68,45))
    step=value_range(options.get("path_step_px",3),"Native path step",1,12)
    limit=integer(options.get("maximum_path_steps",46),"Maximum retained path stations",2,120)
    minimum=value_range(options.get("stagnation_floor_mm_per_s",.5),"Near-stagnation magnitude",.10,80)
    direction=integer(options.get("follow_direction",1),"Path direction sign",-1,1)
    if direction==0:
        raise InputError("Use +1 along flow, or −1 against flow, for a measured path.")
    rows,stop=follow(lattice,launch,step,limit,direction,minimum)
    layer=np.zeros(pair.shape,dtype=float)
    coverage=np.zeros(pair.shape,dtype=bool)
    for row in rows:
        where=(row["source_x"],row["source_y"])
        set_at(layer,where,row["speed_mm_per_s"])
        set_at(coverage,where,True)
    meters=sum(hypot(a["source_x"]-b["source_x"],a["source_y"]-b["source_y"])
               for a,b in zip(rows,rows[1:]))*pair.fixture.mm_per_px
    return {"statistics":pair.observations()|{"recorded_stations":len(rows),"native_supported_path_mm":meters,"stopped_because":stop},
            "observed_path":rows,"eligibility":{"eligible":len(rows)>=2},
            "legend":"This is a spatial streamline on the estimated steady field, not a measured particle trajectory or a prediction after support ends."}, \
            {"main":layer,"support":coverage,"selection":coverage}


def surveyed_polygon(options,shape):
    raw=sequence(options.get("points",[[70,49],[152,49],[152,105],[70,105]]),"Surveyed outline",3,16)
    vertices=[]
    for index,row in enumerate(raw,1):
        x,y=sequence(row,f"Vertex {index}",2,2)
        vertices.append((integer(x,"Vertex column",0,shape[1]-1),integer(y,"Vertex row",0,shape[0]-1)))
    if len(set(vertices))!=len(vertices):
        raise InputError("Each outline vertex must have a separate detector address.")
    return vertices


def observed_loop(first,second,options):
    pair=Pair.read(first,second,options)
    lattice=Lattice.from_pair(pair,options)
    polygon=surveyed_polygon(options,pair.shape)
    spacing=value_range(options.get("loop_sampling_px",5),"Outline station spacing",3,40)
    max_sites=190
    rows=[]
    for edge,(a,b) in enumerate(zip(polygon,polygon[1:]+polygon[:1],strict=True),1):
        delta=np.array(b)-a
        length=hypot(*delta)
        count=ceil(length/spacing)
        if len(rows)+count>max_sites:
            raise InputError(f"Use no more than {max_sites} actual outline probes.")
        tangent=delta/length
        length_mm=length*pair.fixture.mm_per_px/count
        for index in range(count):
            x,y=path_round(np.array(a)+delta*(index+.5)/count)
            sample=lattice.velocity(x,y)
            keep=sample is not None and lattice.safe_segment(tuple(np.array(a)+delta*index/count),tuple(np.array(a)+delta*(index+1)/count))
            measured=float(np.dot(sample[0],tangent))*length_mm if keep else None
            rows.append({"edge":edge,"source_x":x,"source_y":y,"physical_step_mm":length_mm,
                         "observed_circulation_mm2_per_s":measured,"measured":keep})
    accepted=[row for row in rows if row["measured"]]
    complete=len(rows)==len(accepted)
    summation=sum(row["observed_circulation_mm2_per_s"] for row in accepted)
    layer=np.zeros(pair.shape,dtype=float)
    cover=np.zeros(pair.shape,dtype=bool)
    for row in accepted:
        point=(row["source_x"],row["source_y"])
        set_at(layer,point,row["observed_circulation_mm2_per_s"])
        set_at(cover,point,True)
    return {"statistics":pair.observations()|{"defined_segments":len(rows),"supported_segments":len(accepted),
             "observed_partial_circulation_mm2_per_s":summation,
             "complete_loop_circulation_mm2_per_s":summation if complete else None},
            "outline_stations":rows,"eligibility":{"eligible":complete},
            "legend":"The integral follows the directed outline in the native plane. Missing path segments leave the complete loop integral unknown."}, \
            {"main":layer,"support":cover,"selection":cover}
