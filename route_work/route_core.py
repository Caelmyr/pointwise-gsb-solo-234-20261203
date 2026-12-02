#!/usr/bin/env python3
"""Route selection geometry + the task's direction-winding audit.

All circulation numbers here are produced by PulseFlow's own
``pulseflow.circuit.observed_loop`` / ``Lattice`` code path; this module only
adds graph search and the handover-specific winding checks from route-card.json.
"""
import sys
from math import atan2, degrees, hypot

sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/route_work")

from pulseflow.circuit import Lattice, path_round  # noqa: E402
from pulseflow.field import Pair  # noqa: E402

from pfcommon import CARD, TOOL_OPTIONS, grid_coordinates  # noqa: E402

XS, YS = grid_coordinates()
NX, NY = len(XS), len(YS)

# The single sign route adopted for the handover:
# shortest clockwise grid cycle that strictly encloses BOTH clicked marks
# (core (108,77) and outer check (144,77)), corners on existing stations.
CHOSEN = [[94, 63], [150, 63], [150, 91], [94, 91]]
# Conflict alternative A: absolute shortest cycle enclosing only the mandatory core.
CORE_ONLY = [[94, 63], [122, 63], [122, 91], [94, 91]]
# Conflict alternative B: full fixed station-map outer ring (max outer stations).
MAP_RING = [[52, 35], [178, 35], [178, 119], [52, 119]]


# ---------------------------------------------------------------- geometry
def node_xy(node):
    j, i = divmod(node, NX)
    return XS[i], YS[j]


def xy_node(x, y):
    return YS.index(y) * NX + XS.index(x)


def on_segment(p, a, b, eps=1e-9):
    px, py = p
    cross = (px - a[0]) * (b[1] - a[1]) - (py - a[1]) * (b[0] - a[0])
    if abs(cross) > eps:
        return False
    return (min(a[0], b[0]) - eps <= px <= max(a[0], b[0]) + eps and
            min(a[1], b[1]) - eps <= py <= max(a[1], b[1]) + eps)


def point_in_polygon_strict(p, verts):
    """True only when p is strictly inside; a point on any edge is rejected."""
    if any(on_segment(p, verts[k], verts[(k + 1) % len(verts)]) for k in range(len(verts))):
        return False
    inside = False
    px, py = p
    for k, a in enumerate(verts):
        b = verts[(k + 1) % len(verts)]
        if (a[1] > py) != (b[1] > py):
            x_inter = a[0] + (py - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if x_inter > px:
                inside = not inside
    return inside


def shoelace_sign(verts):
    """Positive in native (x right, y down) coordinates == screen-clockwise."""
    s = 0.0
    for k, a in enumerate(verts):
        b = verts[(k + 1) % len(verts)]
        s += a[0] * b[1] - b[0] * a[1]
    return s


def expanded_unit_edges(verts):
    """Expand long grid-line polygon edges into ordered unit station edges."""
    units = []
    for k, a in enumerate(verts):
        b = verts[(k + 1) % len(verts)]
        if a[0] == b[0]:
            step = 14 if b[1] > a[1] else -14
            y = a[1]
            while y != b[1]:
                y2 = y + step
                units.append(((a[0], y), (a[0], y2)))
                y = y2
        elif a[1] == b[1]:
            step = 14 if b[0] > a[0] else -14
            x = a[0]
            while x != b[0]:
                x2 = x + step
                units.append(((x, a[1]), (x2, a[1])))
                x = x2
        else:
            raise ValueError(f"route edge not axis-aligned on grid: {a}->{b}")
    return units


def turn_count_from_units(units):
    dirs = []
    for a, b in units:
        dirs.append((b[0] - a[0], b[1] - a[1]))
    turns = 0
    for k in range(len(dirs)):
        if dirs[k] != dirs[(k - 1) % len(dirs)]:
            turns += 1
    return turns


def perimeter_px(verts):
    return sum(hypot(b[0] - a[0], b[1] - a[1])
               for k, a in enumerate(verts) for b in [verts[(k + 1) % len(verts)]])


# ------------------------------------------------------- tool-faithful probes
def probe_plan(verts, spacing=CARD["loop_sampling_px"]):
    """Exact copy of circuit.observed_loop's per-edge probe construction."""
    plan = []
    for edge, (a0, b0) in enumerate(zip(verts, verts[1:] + verts[:1]), start=1):
        a = np_array(a0)
        b = np_array(b0)
        delta = b - a
        length = hypot(float(delta[0]), float(delta[1]))
        count = max(1, int(np_ceil(length / spacing)))
        tangent = delta / length
        for index in range(count):
            center = path_round(a + delta * (index + 0.5) / count)
            seg_a = tuple(a + delta * index / count)
            seg_b = tuple(a + delta * (index + 1) / count)
            plan.append({
                "edge": edge, "probe_in_edge": index + 1, "edge_count": count,
                "center": (float(center[0]), float(center[1])),
                "seg_start": (float(seg_a[0]), float(seg_a[1])),
                "seg_end": (float(seg_b[0]), float(seg_b[1])),
                "tangent": (float(tangent[0]), float(tangent[1])),
                "edge_length_px": length, "probe_weight_px": length / count,
            })
    return plan


def np_array(p):
    import numpy as np
    return np.array(p, dtype=float)


def np_ceil(x):
    import numpy as np
    return int(np.ceil(x))


def evaluate_plan(lattice, plan, mm_per_px):
    rows = []
    for p in plan:
        cx, cy = p["center"]
        sample = lattice.velocity(cx, cy)
        vel = None
        vel_ok = sample is not None
        if vel_ok:
            (u, v), witnesses = sample
            vel = {"u": float(u), "v": float(v), "speed": hypot(float(u), float(v)),
                   "witnesses": [[int(w[0]), int(w[1])] for w in witnesses]}
        seg_ok = lattice.safe_segment(p["seg_start"], p["seg_end"])
        keep = vel_ok and seg_ok
        length_mm = p["edge_length_px"] * mm_per_px / p["edge_count"]
        circ = float(vel["u"] * p["tangent"][0] + vel["v"] * p["tangent"][1]) * length_mm if keep else None
        rows.append({
            "edge": p["edge"], "probe_in_edge": p["probe_in_edge"],
            "source_x": cx, "source_y": cy,
            "measured": bool(keep), "velocity_ok": bool(vel_ok), "coverage_ok": bool(seg_ok),
            "failure": None if keep else ("missing four vector corners" if not vel_ok
                                          else "original support gap on probe segment"),
            "physical_step_mm": length_mm,
            "tangent_x": p["tangent"][0], "tangent_y": p["tangent"][1],
            "circulation_mm2_per_s": circ,
            "velocity": vel,
        })
    return rows


def polygon_feasible(lattice, verts, mm_per_px):
    plan = probe_plan(verts)
    rows = evaluate_plan(lattice, plan, mm_per_px)
    bad = [r for r in rows if not r["measured"]]
    return {"complete": not bad, "probes": len(rows), "bad": bad, "rows": rows}


# ------------------------------------------------------------- winding audit
def wrap180(delta):
    return (delta + 180.0) % 360.0 - 180.0


def direction_audit(rows, *, speed_floor=CARD["minimum_speed_mm_per_s"],
                    turn_limit=CARD["maximum_neighbour_change_exclusive_degrees"]):
    """Walk probe directions first->last then close back to first.

    Every adjacent pair is joined by the smaller (<180 deg) change, exactly as
    specified. Flags links reaching the exclusive 90 deg limit, probes slower
    than 1 mm/s, and probes lacking original evidence.
    """
    n = len(rows)
    angles = []
    for r in rows:
        v = r["velocity"]
        angles.append(degrees(atan2(v["v"], v["u"])) % 360.0 if v else None)
    links = []
    total_turn = 0.0
    flags = {"turn_at_or_over_90": [], "speed_below_1": [], "missing_evidence": []}
    for k in range(n):
        r = rows[k]
        if not r["measured"] or r["velocity"] is None:
            flags["missing_evidence"].append({
                "link": f"E{r['edge']}#{r['probe_in_edge']}",
                "point": [r["source_x"], r["source_y"]],
                "reason": r["failure"],
                "coverage_ok": r["coverage_ok"], "velocity_ok": r["velocity_ok"],
            })
        elif r["velocity"]["speed"] < speed_floor:
            flags["speed_below_1"].append({
                "station": f"E{r['edge']}#{r['probe_in_edge']}",
                "point": [r["source_x"], r["source_y"]],
                "speed_mm_per_s": r["velocity"]["speed"],
            })
    for k in range(n):
        k2 = (k + 1) % n
        a0, a1 = angles[k], angles[k2]
        r0, r1 = rows[k], rows[k2]
        label0 = f"E{r0['edge']}#{r0['probe_in_edge']}"
        label1 = f"E{r1['edge']}#{r1['probe_in_edge']}"
        closing = k2 == 0
        if a0 is None or a1 is None:
            links.append({"from": label0, "to": label1, "closing": closing,
                          "angle_from": a0, "angle_to": a1, "delta_deg": None,
                          "flag": "missing direction"})
            continue
        delta = wrap180(a1 - a0)
        total_turn += delta
        flag = None
        if abs(delta) >= turn_limit:  # card limit is exclusive: reaching 90 is a flag
            flag = "adjacent change reaches 90 deg"
            flags["turn_at_or_over_90"].append({
                "link": f"{label0} -> {label1}" + (" (closure)" if closing else ""),
                "delta_deg": round(delta, 3),
                "points": [[r0["source_x"], r0["source_y"]], [r1["source_x"], r1["source_y"]]],
                "edge_hint": f"edge {r0['edge']}" if r0["edge"] == r1["edge"] else f"edges {r0['edge']}->{r1['edge']}",
            })
        links.append({"from": label0, "to": label1, "closing": closing,
                      "angle_from_deg": round(a0, 3), "angle_to_deg": round(a1, 3),
                      "delta_deg": round(delta, 3), "flag": flag})
    winding_turns = total_turn / 360.0
    one_positive_turn = (total_turn > 0 and abs(winding_turns - 1.0) <= 0.18
                         and not flags["turn_at_or_over_90"]
                         and not flags["speed_below_1"]
                         and not flags["missing_evidence"])
    return {
        "convention": "native image plane, x right, y down; angle=atan2(v_down,u_right); "
                       "screen-clockwise route accumulates +360 deg for a clockwise vortex",
        "probe_count": n,
        "total_signed_turn_deg": round(total_turn, 2),
        "winding_turns": round(winding_turns, 4),
        "composes_one_positive_rotation": bool(one_positive_turn),
        "links": links,
        "flags": flags,
    }


# ------------------------------------------------------------- graph search
def all_rectangles():
    out = []
    for i1 in range(NX):
        for i2 in range(i1 + 1, NX):
            for j1 in range(NY):
                for j2 in range(j1 + 1, NY):
                    verts = [[XS[i1], YS[j1]], [XS[i2], YS[j1]],
                             [XS[i2], YS[j2]], [XS[i1], YS[j2]]]
                    out.append({"verts": verts, "span_x": XS[i2] - XS[i1],
                                "span_y": YS[j2] - YS[j1],
                                "perimeter_px": perimeter_px(verts),
                                "unit_edges": 2 * ((i2 - i1) + (j2 - j1)),
                                "probes": sum(max(1, int((lambda L: -(-L // CARD["loop_sampling_px"]))(
                                    hypot(b[0] - a[0], b[1] - a[1]))))
                                              for k, a in enumerate(verts)
                                              for b in [verts[(k + 1) % 4]])})
    return out


def short_cycles(max_unit_edges=12):
    """Enumerate simple grid cycles of <= max_unit_edges, each once (min node start)."""
    adj = {n: [] for n in range(NX * NY)}
    for j in range(NY):
        for i in range(NX):
            n = j * NX + i
            if i + 1 < NX:
                m = n + 1
                adj[n].append(m); adj[m].append(n)
            if j + 1 < NY:
                m = n + NX
                adj[n].append(m); adj[m].append(n)
    cycles = []

    def coords(path):
        return [list(node_xy(n)) for n in path]

    for start in range(NX * NY):
        stack = [(start, [start], {start})]
        while stack:
            cur, path, seen = stack.pop()
            if len(path) >= 4 and start in adj[cur]:
                cycles.append(coords(path))
            if len(path) >= max_unit_edges:
                continue
            for nxt in adj[cur]:
                if nxt in seen:
                    continue
                if nxt < start:
                    continue  # start must stay the minimum node of the cycle
                stack.append((nxt, path + [nxt], seen | {nxt}))
    # DFS may record the same cycle via different closure timing? Each path is a
    # unique node sequence starting at its minimum; dedupe by edge set.
    uniq = {}
    for cyc in cycles:
        key = tuple(sorted(tuple(sorted((a, b))) for a, b in expanded_unit_edges(cyc)))
        uniq.setdefault(key, cyc)
    return list(uniq.values())


def lattice_for(pair_spec):
    pair = Pair.read(pair_spec["first"], pair_spec["second"], TOOL_OPTIONS)
    lattice = Lattice.from_pair(pair, TOOL_OPTIONS)
    return pair, lattice


def gap_unit_edges(lattice):
    """Every grid unit edge whose fine coverage samples hit an invalid pixel."""
    blocked = []
    for j in range(NY):
        for i in range(NX):
            a = (XS[i], YS[j])
            if i + 1 < NX:
                b = (XS[i + 1], YS[j])
                if not lattice.safe_segment(a, b):
                    blocked.append({"edge": [list(a), list(b)], "orientation": "horizontal", "row_y": YS[j]})
            if j + 1 < NY:
                b = (XS[i], YS[j + 1])
                if not lattice.safe_segment(a, b):
                    blocked.append({"edge": [list(a), list(b)], "orientation": "vertical", "col_x": XS[i]})
    return blocked
