"""Estimate native fixed-grid tracer displacements from independently supported rasters."""

from dataclasses import dataclass
from math import hypot

import numpy as np

from .timing import Gauge, gauge, read_clock
from .values import InputError, integer, value_range


@dataclass(frozen=True)
class Pair:
    before: object
    after: object
    fixture: Gauge
    interval: float
    pair_id: int

    @classmethod
    def read(cls, first, second, options):
        if first.shape != second.shape:
            raise InputError("Use two independent original exposures on the same detector grid.")
        t0, t1 = read_clock(first), read_clock(second)
        if t0.second or not t1.second or t0.pulse_ticks != t1.pulse_ticks or t0.exposure_group != t1.exposure_group:
            raise InputError("Pair a native first exposure with its second exposure at the same filmed timing and visit.")
        a, b = gauge(first, options), gauge(second, options)
        if np.max(np.linalg.norm(np.array(a.points) - b.points, axis=1)) > .65:
            raise InputError("The photographed fixture moved between the two detector exposures.")
        return cls(first, second, a, t0.seconds, t0.exposure_group)

    @property
    def rate(self):
        return self.fixture.mm_per_px / self.interval

    @property
    def shape(self):
        return self.before.shape

    def observations(self):
        return {"photographed_pair":self.pair_id, "measured_interval_s":self.interval,
                "mm_per_native_pixel":self.fixture.mm_per_px}


@dataclass(frozen=True)
class Analysis:
    radius: int
    search: int
    minimum_support: float
    minimum_score: float
    peak_gap: float
    texture: float
    stride: int

    @classmethod
    def read(cls, options):
        return cls(integer(options.get("window_radius_px", 9), "Interrogation window radius", 5, 15),
                   integer(options.get("maximum_shift_px", 6), "Native translation search", 2, 12),
                   value_range(options.get("minimum_support", .83), "Common original support", .5, 1),
                   value_range(options.get("minimum_correlation", .58), "Minimum normalized correlation", .15, .99),
                   value_range(options.get("minimum_peak_gap", .10), "Minimum lead over a remote peak", .015, .6),
                   value_range(options.get("minimum_pattern_contrast", 4.0), "Native luminance texture", 1, 60),
                   integer(options.get("grid_stride_px", 14), "Native measurement spacing", 6, 80))

    @property
    def extent(self):
        return self.radius + self.search


def sample_region(shape, options, bounds=(27,31,186,124)):
    height, width = shape
    x0 = integer(options.get("left_px", bounds[0]), "First detector column", 0, width-1)
    x1 = integer(options.get("right_px", min(width,bounds[2])), "Last detector column exclusive", x0+1, width)
    y0 = integer(options.get("top_px", bounds[1]), "First detector row", 0, height-1)
    y1 = integer(options.get("bottom_px", min(height,bounds[3])), "Last detector row exclusive", y0+1, height)
    return x0,y0,x1,y1


def native_point(shape, options, default):
    return (integer(options.get("x", default[0]), "Native sample column", 0, shape[1]-1),
            integer(options.get("y", default[1]), "Native sample row", 0, shape[0]-1))


def detector_arrays(pair):
    weights = np.array([.2126,.7152,.0722])
    return pair.before.rgb @ weights, pair.after.rgb @ weights


def refine_peak(scores, dx, dy):
    middle = scores[(dx,dy)][0]
    result = []
    for (a,b),(c,d) in (((dx-1,dy),(dx+1,dy)),((dx,dy-1),(dx,dy+1))):
        if (a,b) not in scores or (c,d) not in scores:
            result.append(0.0)
            continue
        before, after = scores[(a,b)][0], scores[(c,d)][0]
        curved = before + after - 2*middle
        offset = .5*(before-after)/curved if curved < -1e-7 else 0.
        result.append(float(np.clip(offset,-.5,.5)))
    return dx+result[0], dy+result[1]


def score_shift(before, after, common, settings):
    density = float(common.mean())
    if density < settings.minimum_support:
        return None, density
    a,b = before[common],after[common]
    a = a-a.mean()
    b = b-b.mean()
    first, second = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if min(first,second) < settings.texture*np.sqrt(len(a)):
        return None,density
    return float(np.clip(a@b/(first*second),-1,1)),density


def vector_at(pair, arrays, x, y, settings):
    radius = settings.radius
    prior = {"native_x":x, "native_y":y, "source_x0":x-radius,"source_y0":y-radius,
             "source_x1_exclusive":x+radius+1,"source_y1_exclusive":y+radius+1}
    if not (settings.extent <= x < pair.shape[1]-settings.extent and settings.extent <= y < pair.shape[0]-settings.extent):
        return prior | {"status":"window leaves detector", "qualified":False}
    first, second = arrays
    original = np.s_[y-radius:y+radius+1,x-radius:x+radius+1]
    held = pair.before.valid[original]
    scores = {}
    full_density = 0.
    for dy in range(-settings.search,settings.search+1):
        for dx in range(-settings.search,settings.search+1):
            area = np.s_[y-radius+dy:y+radius+dy+1,x-radius+dx:x+radius+dx+1]
            present = held & pair.after.valid[area]
            strength,density = score_shift(first[original],second[area],present,settings)
            full_density = max(full_density,density)
            if strength is not None:
                scores[(dx,dy)] = (strength,density)
    if not scores:
        return prior | {"status":"missing original support" if full_density < settings.minimum_support else "insufficient native texture",
                        "best_common_support":full_density, "qualified":False}
    peak = max(scores,key=lambda point:(scores[point][0],-hypot(*point)))
    dx,dy = peak
    strength,density = scores[peak]
    alternates = [point for point in scores if max(abs(point[0]-dx),abs(point[1]-dy))>1]
    next_peak = max(alternates,key=lambda point:scores[point][0],default=None)
    remote = scores[next_peak][0] if next_peak is not None else None
    gap = strength-remote if remote is not None else None
    state = ("weak peak" if strength < settings.minimum_score else "search boundary" if max(abs(dx),abs(dy))==settings.search
             else "ambiguous alternate" if gap is None or gap < settings.peak_gap else "measured")
    output = prior | {"status":state,"qualified":state=="measured","integer_dx_px":dx,"integer_dy_px":dy,
                      "correlation":strength,"remote_peak":remote,"peak_gap":gap,"best_common_support":density,
                      "remote_dx_px":None if next_peak is None else next_peak[0],
                      "remote_dy_px":None if next_peak is None else next_peak[1]}
    if state=="measured":
        ux,uy=refine_peak(scores,dx,dy)
        output |= {"dx_px":ux,"dy_px":uy,"u_mm_per_s":ux*pair.rate,"v_mm_per_s":uy*pair.rate,
                   "speed_mm_per_s":hypot(ux,uy)*pair.rate,"returned_x":x+ux,"returned_y":y+uy}
    return output


def grid_positions(pair, options, settings):
    bounds=sample_region(pair.shape,options)
    x0,y0,x1,y1=bounds
    xs=list(range(x0,x1,settings.stride))
    ys=list(range(y0,y1,settings.stride))
    if len(xs)*len(ys)>180:
        raise InputError("Reduce the measured window or increase real grid spacing to at most 180 vector sites.")
    return bounds,xs,ys


def measure_grid(pair, options, settings):
    bounds,xs,ys=grid_positions(pair,options,settings)
    images=detector_arrays(pair)
    vectors=[vector_at(pair,images,x,y,settings) | {"grid_row":j,"grid_column":i}
             for j,y in enumerate(ys) for i,x in enumerate(xs)]
    return bounds,xs,ys,vectors


def placed_plane(shape, stations, quantity, *, chosen=None):
    layer=np.zeros(shape,dtype=float)
    coverage=np.zeros(shape,dtype=bool)
    selections=coverage.copy()
    for station in stations:
        x,y=station["native_x"],station["native_y"]
        area=np.s_[max(0,y-2):y+3,max(0,x-2):x+3]
        if station.get(quantity) is not None:
            layer[area]=station[quantity]
            coverage[area]=True
        if chosen is not None and chosen(station):
            selections[area]=True
    return {"main":layer,"support":coverage,"selection":selections}


def pair_support(first, second, options):
    pair=Pair.read(first,second,options)
    rect=sample_region(pair.shape,options)
    x0,y0,x1,y1=rect
    raw=np.s_[y0:y1,x0:x1]
    a,b=first.valid[raw],second.valid[raw]
    common=a&b
    only_before,only_after=a&~b,b&~a
    peak=np.zeros(pair.shape,dtype=bool)
    peak[raw]=only_before|only_after
    return {"statistics":pair.observations()|{"expected_pixels":int(a.size),"common":int(common.sum()),
             "first_only":int(only_before.sum()),"second_only":int(only_after.sum()),"neither":int((~a&~b).sum())},
            "legend":"Only these original detector pixels are jointly visible before a translated comparison. A vector can lose further evidence at a particular candidate shift."}, \
            {"main":first.rgb.mean(axis=2)/255,"support":first.valid&second.valid,"uncertain":peak}


def native_vector(first,second,options):
    pair=Pair.read(first,second,options)
    settings=Analysis.read(options)
    x,y=native_point(pair.shape,options,(69,43))
    candidate=vector_at(pair,detector_arrays(pair),x,y,settings)
    arrays=placed_plane(pair.shape,[candidate],"u_mm_per_s")
    return {"statistics":pair.observations() | {"status":candidate["status"],"qualified":candidate["qualified"],
            "u_mm_per_s":candidate.get("u_mm_per_s"),"v_mm_per_s":candidate.get("v_mm_per_s")},
            "vectors":[candidate],"eligibility":{"eligible":candidate["qualified"]},
            "legend":"Coordinates refer to the local collective image shift at one detector station. Positive horizontal speed is toward the original right edge."},arrays


def velocity_field(first,second,options):
    pair=Pair.read(first,second,options)
    settings=Analysis.read(options)
    _,_,_,rows=measure_grid(pair,options,settings)
    useful=[item for item in rows if item["qualified"]]
    min_required=value_range(options.get("minimum_grid_fraction",.70),"Required measured field fraction",.25,1)
    return {"statistics":pair.observations()|{"expected_sites":len(rows),"observed_vectors":len(useful),
            "ambiguous_or_missing":len(rows)-len(useful),"accepted_fraction":len(useful)/len(rows),
            "maximum_speed_mm_per_s":max((item["speed_mm_per_s"] for item in useful),default=None)}, "vectors":rows,
            "legend":"The plate marks actually measured station centres. It does not interpolate over unsupported locations.",
            "eligibility":{"eligible":len(useful)/len(rows)>=min_required}},placed_plane(pair.shape,rows,"u_mm_per_s")
