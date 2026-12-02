"""Material-line dye test sheet for the PulseFlow local-planar-curl station.

This operation is the dye-line test sheet requested beside **Measure local
planar curl** (`local-rotation`).  The work card
``data/material-line-inputs/material-line-card.json`` signs the observation
rules:

* one line per exposure: magenta body, a pink labelled *first* end and a green
  labelled *other* end; the line is centred on the fixed original station;
* the body angular certificate accepts a directed axis only when **all**
  same-colour supported body pixels fit a band at most 1.8 px wide, and a
  body span of at least 45 native pixels is required to report an angular
  interval without the endpoints;
* only the two actually photographed, separately supported coded endpoint
  marks supply length; each labelled centroid carries +/-0.5 native px on each
  axis.  A masked or unphotographed end is absence of evidence -- never the
  body cutoff and never the nominal 78 px planning length;
* two independently calibrated candidate maps act on the signed vector from
  the labelled first end to the labelled other end: ``shape_preserved`` (a
  pure rotation, length kept) and ``shape_changed`` (the calibrated affine
  mode that also stretches or compresses the material).

The handler is deterministic and only reads the two stored original frames,
their independent support masks and the signed criteria below.  It returns the
report tables plus image-sized evidence planes for the saved finding view and
a custom annotated plate via :func:`material_line_plate`.
"""

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from math import atan2, cos, degrees, hypot, radians, sin

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .field import Pair
from .render import png_bytes
from .store import json_text
from .timing import read_clock
from .values import InputError, value_range

SHEET_KIND = "material-line-sheet-v1"
CARD_REFERENCE = "data/material-line-inputs/material-line-card.json"

#: Signed criteria copied from the work card so a saved finding is reproducible
#: from its stored captures and parameters alone (the card is not packaged).
BUILTIN_CRITERIA = {
    "card_reference": CARD_REFERENCE,
    "station_center_native_xy": [108, 77],
    "horizontal_and_vertical_native_ruler_spans_mm": [23.75, 14.75],
    "physical_pulse_ms": 25,
    "nominal_initial_line_length_px_for_planning": 78,
    "continuous_initial_direction_degrees_inclusive": [-75, 75],
    "body_RGB": [216, 40, 228],
    "first_end_RGB": [236, 161, 227],
    "other_end_RGB": [188, 236, 64],
    "endpoint_coordinate_uncertainty_px": 0.5,
    "supported_body_maximum_transverse_half_width_px": 0.9,
    "body_band_total_width_px": 1.8,
    "minimum_body_span_px": 45,
    "angle_convention": "directed degrees atan2(dy,dx) in native axes, x right positive and y down positive; choose the x-positive direction; labels fix the sign when both ends are recorded",
    "maps": {
        "shape_preserved": [
            [0.9921567416492215, -0.125],
            [0.125, 0.9921567416492215],
        ],
        "shape_changed": [
            [1.107628313382132, -0.1113051912231963],
            [0.1386948087768037, 0.888892542644636],
        ],
    },
    "map_meaning": "Each matrix acts on the original signed vector from the labelled initial end to the labelled other end at the photographed 25 ms interval; the initial release centre stays at the fixed station.",
    "distance_certificate": "Only the two actual separately supported coded endpoint marks provide length. Half a native pixel at each labelled centroid on each axis. No endpoint extrapolation or use of the nominal 78 px as a received measurement.",
}

MAP_ORDER = ("shape_preserved", "shape_changed")

PLATE_COLORS = {
    "body_a": (216, 40, 228),
    "body_b": (80, 230, 255),
    "ends_a": (236, 161, 227),
    "ends_b": (188, 236, 64),
    "station": (255, 255, 255),
    "sp": (95, 224, 214),
    "sc": (248, 193, 70),
    "mask": (213, 143, 235),
    "axis": (255, 230, 80),
}


def r4(value, digits=4):
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(result):
        return None
    return round(result, digits)


def angle_deg(vector):
    return degrees(atan2(float(vector[1]), float(vector[0])))


def resolve_criteria(options):
    """Merge tool parameters / an explicit signed criteria object over the card."""
    criteria = deepcopy(BUILTIN_CRITERIA)
    overrides = options.get("criteria")
    if overrides is not None:
        if not isinstance(overrides, dict):
            raise InputError("The signed criteria must be a JSON object.")
        for key, value in overrides.items():
            if key == "maps" and isinstance(value, dict):
                for name, matrix in value.items():
                    if name in MAP_ORDER and _valid_matrix(matrix):
                        criteria["maps"][name] = [list(map(float, row)) for row in matrix]
            elif key in criteria and key not in ("maps",):
                criteria[key] = deepcopy(value)
    station_x = value_range(options.get("station_x_px", criteria["station_center_native_xy"][0]),
                            "Station column", 0, 1023)
    station_y = value_range(options.get("station_y_px", criteria["station_center_native_xy"][1]),
                            "Station row", 0, 1023)
    criteria["station_center_native_xy"] = [station_x, station_y]
    criteria["endpoint_coordinate_uncertainty_px"] = value_range(
        options.get("endpoint_uncertainty_px", criteria["endpoint_coordinate_uncertainty_px"]),
        "Endpoint coordinate uncertainty", 0.0, 5.0)
    criteria["supported_body_maximum_transverse_half_width_px"] = value_range(
        options.get("body_half_width_px", criteria["supported_body_maximum_transverse_half_width_px"]),
        "Body band half width", 0.0, 5.0)
    criteria["body_band_total_width_px"] = 2.0 * criteria["supported_body_maximum_transverse_half_width_px"]
    criteria["minimum_body_span_px"] = value_range(
        options.get("min_body_span_px", criteria["minimum_body_span_px"]),
        "Minimum body span", 8, 400)
    a0 = value_range(options.get("angle_min_deg", criteria["continuous_initial_direction_degrees_inclusive"][0]),
                     "Launch angle minimum", -89.9, 89.9)
    a1 = value_range(options.get("angle_max_deg", criteria["continuous_initial_direction_degrees_inclusive"][1]),
                     "Launch angle maximum", -89.9, 89.9)
    if a0 >= a1:
        raise InputError("The launch angle range must have a lower and upper bound in order.")
    criteria["continuous_initial_direction_degrees_inclusive"] = [a0, a1]
    criteria["sweep_step_deg"] = value_range(options.get("sweep_step_deg", 1.0), "Angle sweep step", 0.25, 10.0)
    criteria["ruler_width_mm"] = value_range(options.get("ruler_width_mm", 23.75), "Fixture ruler width", 1, 1000)
    criteria["ruler_height_mm"] = value_range(options.get("ruler_height_mm", 14.75), "Fixture ruler height", 1, 1000)
    trial = options.get("trial_direction_degrees", None)
    trial_direction = None if trial in (None, "") else value_range(trial, "Adopted trial direction", -89.9, 89.9)
    signature = sha256(json_text(criteria).encode("utf-8")).hexdigest()
    return criteria, trial_direction, signature


def _valid_matrix(matrix):
    try:
        arr = np.asarray(matrix, dtype=float)
    except (TypeError, ValueError):
        return False
    return arr.shape == (2, 2) and np.all(np.isfinite(arr))


# ---------------------------------------------------------------------------
# Original-pixel readings
# ---------------------------------------------------------------------------

def _color_pixels(frame, rgb):
    target = np.asarray(rgb, dtype=np.uint8)
    selected = np.all(frame.rgb == target, axis=2) & frame.valid
    ys, xs = np.where(selected)
    return xs.astype(float), ys.astype(float)


def read_endpoint(frame, rgb, label):
    xs, ys = _color_pixels(frame, rgb)
    if len(xs) == 0:
        return {"label": label, "rgb": list(map(int, rgb)), "present": False, "pixel_count": 0,
                "centroid_x_px": None, "centroid_y_px": None, "bbox": None}
    return {
        "label": label, "rgb": list(map(int, rgb)), "present": True, "pixel_count": int(len(xs)),
        "centroid_x_px": r4(xs.mean(), 3), "centroid_y_px": r4(ys.mean(), 3),
        "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
    }


def read_body_axis(frame, criteria):
    """Feasible directed angles whose <=1.8 px band holds every body pixel."""
    xs, ys = _color_pixels(frame, criteria["body_RGB"])
    n = int(len(xs))
    if n < 5:
        return {"available": False, "pixel_count": n, "theta_pca_deg": None,
                "feasible_lo_deg": None, "feasible_hi_deg": None, "span_px": None,
                "span_meets_minimum": False}
    points = np.column_stack([xs, ys])
    centre = points.mean(axis=0)
    cov = np.cov((points - centre).T)
    _, vectors = np.linalg.eigh(cov)
    direction = vectors[:, -1]  # principal axis (largest variance)
    if direction[0] < 0:
        direction = -direction
    theta_pca = angle_deg(direction)
    half = float(criteria["supported_body_maximum_transverse_half_width_px"])
    step = 0.02
    thetas = np.arange(-89.99, 90.0, step)
    radians_grid = np.radians(thetas)
    directions = np.column_stack([np.cos(radians_grid), np.sin(radians_grid)])
    normals = np.column_stack([-np.sin(radians_grid), np.cos(radians_grid)])
    projections = (points - centre) @ normals.T          # (N, T) perpendicular
    along = (points - centre) @ directions.T             # (N, T) axial
    widths = projections.max(axis=0) - projections.min(axis=0)
    spans = along.max(axis=0) - along.min(axis=0)
    feasible = widths <= 2.0 * half + 1e-9
    if not np.any(feasible):
        best = int(np.argmin(widths))
        return {"available": True, "pixel_count": n,
                "centroid_x_px": r4(centre[0], 3), "centroid_y_px": r4(centre[1], 3),
                "theta_pca_deg": r4(theta_pca), "feasible_lo_deg": None, "feasible_hi_deg": None,
                "band_half_needed_px": r4(widths[best] / 2.0, 3),
                "span_px": r4(spans[np.argmin(np.abs(thetas - theta_pca))], 2),
                "span_meets_minimum": bool(spans.max() >= criteria["minimum_body_span_px"])}
    lo = float(thetas[feasible].min())
    hi = float(thetas[feasible].max())
    # Refine the two band boundaries to 0.002 deg.
    lo = _refine_boundary(thetas, widths, lo, half, side="low")
    hi = _refine_boundary(thetas, widths, hi, half, side="high")
    pca_index = int(np.argmin(np.abs(thetas - theta_pca)))
    return {
        "available": True, "pixel_count": n,
        "centroid_x_px": r4(centre[0], 3), "centroid_y_px": r4(centre[1], 3),
        "theta_pca_deg": r4(theta_pca),
        "feasible_lo_deg": r4(lo), "feasible_hi_deg": r4(hi),
        "feasible_width_deg": r4(hi - lo, 3),
        "band_half_at_pca_px": r4(widths[pca_index] / 2.0, 3),
        "span_px": r4(spans[pca_index], 2),
        "span_max_feasible_px": r4(float(spans[feasible].max()), 2),
        "span_meets_minimum": bool(float(spans[feasible].max()) >= criteria["minimum_body_span_px"]),
    }


def _refine_boundary(coarse_thetas, widths, boundary, half, *, side):
    """Linearly interpolate the band-width crossing next to the coarse edge."""
    target = 2.0 * half
    order = np.argsort(coarse_thetas)
    th = coarse_thetas[order]
    w = widths[order]
    mask = (th >= boundary - 0.05) & (th <= boundary + 0.05)
    tt, ww = th[mask], w[mask]
    crossing = _crossing(tt, ww, target)
    return crossing if crossing is not None else boundary


def _crossing(xs, ys, target):
    for i in range(len(xs) - 1):
        y0, y1 = ys[i], ys[i + 1]
        if (y0 - target) * (y1 - target) <= 0 and abs(y1 - y0) > 1e-12:
            return float(xs[i] + (target - y0) * (xs[i + 1] - xs[i]) / (y1 - y0))
    return None


def support_gap(frame):
    missing = ~frame.valid
    ys, xs = np.where(missing)
    if len(xs) == 0:
        return {"unsupported_pixels": 0, "bbox": None}
    return {"unsupported_pixels": int(len(xs)),
            "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]}


# ---------------------------------------------------------------------------
# Interval certificates
# ---------------------------------------------------------------------------

def distance_interval(c1, c2, u):
    """Exact min/max Euclidean distance between the two +/-u centroid boxes."""
    ax0, ax1 = c1[0] - u, c1[0] + u
    ay0, ay1 = c1[1] - u, c1[1] + u
    bx0, bx1 = c2[0] - u, c2[0] + u
    by0, by1 = c2[1] - u, c2[1] + u
    dx_min = max(ax0 - bx1, bx0 - ax1, 0.0)
    dy_min = max(ay0 - by1, by0 - ay1, 0.0)
    d_min = hypot(dx_min, dy_min)
    d_max = hypot(max(ax1, bx1) - min(ax0, bx0), max(ay1, by1) - min(ay0, by0))
    return d_min, d_max


def angle_interval(c1, c2, u):
    angles = []
    for x1 in (c1[0] - u, c1[0] + u):
        for y1 in (c1[1] - u, c1[1] + u):
            for x2 in (c2[0] - u, c2[0] + u):
                for y2 in (c2[1] - u, c2[1] + u):
                    angles.append(angle_deg((x2 - x1, y2 - y1)))
    return min(angles), max(angles)


def vector_region(c1, c2, u):
    """Component ranges of v = centroid2 - centroid1 over the uncertainty boxes."""
    dx = c2[0] - c1[0]
    dy = c2[1] - c1[1]
    return (dx - 2 * u, dx + 2 * u, dy - 2 * u, dy + 2 * u)


def _interval_over_region(matrix, region, *, grid=21):
    vx0, vx1, vy0, vy1 = region
    xs = np.linspace(vx0, vx1, grid)
    ys = np.linspace(vy0, vy1, grid)
    values = []
    for vx in xs:
        for vy in ys:
            values.append(hypot(*(matrix @ np.array([vx, vy]))))
    corners = [hypot(*(matrix @ np.array([vx, vy]))) for vx in (vx0, vx1) for vy in (vy0, vy1)]
    return min(min(values), min(corners)), max(max(values), max(corners))


def _joint_feasible(matrix, region, station, obs_end1, obs_end2, u, *, grid=41):
    """Does one v0 in the A uncertainty region place both predicted B ends in
    the observed B endpoint uncertainty boxes (labels fixed, centre held)?"""
    vx0, vx1, vy0, vy1 = region
    xs = np.linspace(vx0, vx1, grid)
    ys = np.linspace(vy0, vy1, grid)
    best = None
    feasible_example = None
    provided = [obs for obs in (obs_end1, obs_end2) if obs is not None]
    if not provided:
        return False, None, None

    def box_slack(pred, obs):
        return max(abs(pred[0] - obs[0]) - u, abs(pred[1] - obs[1]) - u, 0.0)

    for vx in xs:
        for vy in ys:
            v1 = matrix @ np.array([vx, vy])
            predictions = [
                np.array([station[0] - v1[0] / 2.0, station[1] - v1[1] / 2.0]),
                np.array([station[0] + v1[0] / 2.0, station[1] + v1[1] / 2.0]),
            ]
            slacks = [box_slack(pred, obs) for pred, obs in zip(predictions, (obs_end1, obs_end2), strict=False)
                      if obs is not None]
            worst = max(slacks)
            if best is None or worst < best:
                best = worst
                feasible_example = [r4(vx, 3), r4(vy, 3)]
            if worst <= 1e-9:
                return True, 0.0, [r4(vx, 3), r4(vy, 3)]
    return False, r4(best, 3), feasible_example


# ---------------------------------------------------------------------------
# Sweep and model checks
# ---------------------------------------------------------------------------

def angle_sweep(criteria, length_px):
    a0, a1 = criteria["continuous_initial_direction_degrees_inclusive"]
    step = float(criteria["sweep_step_deg"])
    thetas = np.arange(a0, a1 + step / 2, step)
    rows = []
    for theta0 in thetas:
        r = radians(float(theta0))
        unit = np.array([cos(r), sin(r)])
        row = {"theta0_deg": r4(theta0, 2)}
        for name in MAP_ORDER:
            matrix = np.asarray(criteria["maps"][name], dtype=float)
            v1 = matrix @ unit
            theta1 = angle_deg(v1)
            lam = hypot(float(v1[0]), float(v1[1]))
            row[f"{name}_theta1_deg"] = r4(theta1, 3)
            row[f"{name}_turn_deg"] = r4(theta1 - float(theta0), 3)
            row[f"{name}_length_factor"] = r4(lam, 6)
            row[f"{name}_elongation_at_plan78_px"] = r4((lam - 1.0) * 78.0, 3)
        row["turn_gap_sp_minus_sc_deg"] = r4(row["shape_preserved_turn_deg"] - row["shape_changed_turn_deg"], 3)
        row["length_gap_sp_minus_sc_at_L_px"] = r4(
            (row["shape_preserved_length_factor"] - row["shape_changed_length_factor"]) * length_px, 3)
        rows.append(row)
    return rows


def _theta_interval_over_direction(matrix, lo, hi):
    grid = np.linspace(lo, hi, 201)
    values = []
    for theta in grid:
        r = radians(theta)
        values.append(angle_deg(matrix @ np.array([cos(r), sin(r)])))
    return min(values), max(values)


def _intervals_overlap(lo1, hi1, lo2, hi2, eps=1e-6):
    return max(lo1, lo2) <= min(hi1, hi2) + eps


# ---------------------------------------------------------------------------
# Main operation
# ---------------------------------------------------------------------------

def material_line_sheet(first, second, options):
    criteria, trial_direction, criteria_signature = resolve_criteria(options)
    station = [float(criteria["station_center_native_xy"][0]),
                float(criteria["station_center_native_xy"][1])]
    if not (0 <= station[0] < first.shape[1] and 0 <= station[1] < first.shape[0]):
        raise InputError("The declared original station lies outside the detector.")

    # Real photographed clock codes and the four measured fixture rulers establish
    # the actual 25 ms pulse and the native scale for THIS pair.
    gauge_options = {"ruler_width_mm": criteria["ruler_width_mm"],
                     "ruler_height_mm": criteria["ruler_height_mm"]}
    pair = Pair.read(first, second, gauge_options)
    clock_a = read_clock(first).public()
    clock_b = read_clock(second).public()
    scale = float(pair.fixture.mm_per_px)
    interval_s = float(pair.interval)
    u = float(criteria["endpoint_coordinate_uncertainty_px"])

    e1a = read_endpoint(first, criteria["first_end_RGB"], "first_end_pink")
    e2a = read_endpoint(first, criteria["other_end_RGB"], "other_end_green")
    e1b = read_endpoint(second, criteria["first_end_RGB"], "first_end_pink")
    e2b = read_endpoint(second, criteria["other_end_RGB"], "other_end_green")
    axis_a = read_body_axis(first, criteria)
    axis_b = read_body_axis(second, criteria)
    gap_a = support_gap(first)
    gap_b = support_gap(second)

    endpoints = [
        {"photo": "A_first", **e1a}, {"photo": "A_first", **e2a},
        {"photo": "B_second", **e1b}, {"photo": "B_second", **e2b},
    ]
    body_axes = [{"photo": "A_first", **axis_a}, {"photo": "B_second", **axis_b}]

    a_ends = e1a["present"] and e2a["present"]
    b_ends = e1b["present"] and e2b["present"]

    # ---- Initial direction actually read from THIS first original ----
    if a_ends:
        c1a = (e1a["centroid_x_px"], e1a["centroid_y_px"])
        c2a = (e2a["centroid_x_px"], e2a["centroid_y_px"])
        v0 = np.array([c2a[0] - c1a[0], c2a[1] - c1a[1]])
        theta0_point = angle_deg(v0)
        theta0_end_iv = angle_interval(c1a, c2a, u)
        l0_point = hypot(float(v0[0]), float(v0[1]))
        l0_iv = distance_interval(c1a, c2a, u)
        region_a = vector_region(c1a, c2a, u)
        mid_a = ((c1a[0] + c2a[0]) / 2, (c1a[1] + c2a[1]) / 2)
        centre_holds_a = r4(hypot(mid_a[0] - station[0], mid_a[1] - station[1]), 3)
    else:
        v0 = None
        theta0_point = axis_a["theta_pca_deg"]
        theta0_end_iv = None
        l0_point = l0_iv = region_a = None
        mid_a = None
        centre_holds_a = None

    theta0_body_iv = (axis_a["feasible_lo_deg"], axis_a["feasible_hi_deg"]) if axis_a["feasible_lo_deg"] is not None else None
    possible0 = [iv for iv in (theta0_end_iv, theta0_body_iv) if iv is not None]
    initial_interval = (min(iv[0] for iv in possible0), max(iv[1] for iv in possible0)) if possible0 else None

    # ---- Final photo readings ----
    if b_ends:
        c1b = (e1b["centroid_x_px"], e1b["centroid_y_px"])
        c2b = (e2b["centroid_x_px"], e2b["centroid_y_px"])
        v1_obs = np.array([c2b[0] - c1b[0], c2b[1] - c1b[1]])
        theta1_point = angle_deg(v1_obs)
        theta1_end_iv = angle_interval(c1b, c2b, u)
        l1_point = hypot(float(v1_obs[0]), float(v1_obs[1]))
        l1_iv = distance_interval(c1b, c2b, u)
        mid_b = ((c1b[0] + c2b[0]) / 2, (c1b[1] + c2b[1]) / 2)
        centre_holds_b = r4(hypot(mid_b[0] - station[0], mid_b[1] - station[1]), 3)
        obs_end1_box = c1b
        obs_end2_box = c2b
    else:
        theta1_point = axis_b["theta_pca_deg"]
        theta1_end_iv = None
        l1_point = l1_iv = None
        mid_b = None
        centre_holds_b = None
        obs_end1_box = (e1b["centroid_x_px"], e1b["centroid_y_px"]) if e1b["present"] else None
        obs_end2_box = (e2b["centroid_x_px"], e2b["centroid_y_px"]) if e2b["present"] else None
    theta1_body_iv = (axis_b["feasible_lo_deg"], axis_b["feasible_hi_deg"]) if axis_b["feasible_lo_deg"] is not None else None

    turn_point = (theta1_point - theta0_point) if theta0_point is not None and theta1_point is not None else None
    turn_body_iv = None
    if theta0_body_iv and theta1_body_iv:
        turn_body_iv = (r4(theta1_body_iv[0] - theta0_body_iv[1], 3),
                        r4(theta1_body_iv[1] - theta0_body_iv[0], 3))
    turn_end_iv = None
    if theta0_end_iv and theta1_end_iv:
        turn_end_iv = (r4(theta1_end_iv[0] - theta0_end_iv[1], 3),
                        r4(theta1_end_iv[1] - theta0_end_iv[0], 3))
    elongation_point = (l1_point - l0_point) if l1_point is not None and l0_point is not None else None
    elongation_iv = None
    if l0_iv and l1_iv:
        elongation_iv = (r4(l1_iv[0] - l0_iv[1], 3), r4(l1_iv[1] - l0_iv[0], 3))

    adopted = trial_direction if trial_direction is not None else (r4(theta0_point, 3) if theta0_point is not None else None)
    adopted_in_range = adopted is not None and criteria["continuous_initial_direction_degrees_inclusive"][0] <= adopted <= criteria["continuous_initial_direction_degrees_inclusive"][1]
    adopted_matches_read = None
    if adopted is not None and initial_interval is not None:
        adopted_matches_read = bool(initial_interval[0] - 1e-6 <= adopted <= initial_interval[1] + 1e-6)

    # ---- Full deploy-angle comparison of the two calibrated drives ----
    sweep_length = float(criteria["nominal_initial_line_length_px_for_planning"])
    sweep = angle_sweep(criteria, sweep_length)
    max_turn_gap_row = max(sweep, key=lambda row: abs(row["turn_gap_sp_minus_sc_deg"]))
    max_len_gap_row = max(sweep, key=lambda row: abs(row["length_gap_sp_minus_sc_at_L_px"]))

    def margins_at(theta):
        r = radians(float(theta))
        unit = np.array([cos(r), sin(r)])
        out = {}
        for name in MAP_ORDER:
            matrix = np.asarray(criteria["maps"][name], dtype=float)
            v1 = matrix @ unit
            out[name] = {"theta1": angle_deg(v1), "turn": angle_deg(v1) - float(theta),
                         "length_factor": hypot(float(v1[0]), float(v1[1]))}
        turn_gap = out["shape_preserved"]["turn"] - out["shape_changed"]["turn"]
        len_gap_l0 = (out["shape_preserved"]["length_factor"] - out["shape_changed"]["length_factor"]) * (l0_point or sweep_length)
        return {"theta0_deg": r4(theta, 3),
                "shape_preserved_turn_deg": r4(out["shape_preserved"]["turn"]),
                "shape_changed_turn_deg": r4(out["shape_changed"]["turn"]),
                "turn_gap_sp_minus_sc_deg": r4(turn_gap),
                "length_gap_sp_minus_sc_at_read_L_px": r4(len_gap_l0, 3),
                "length_gap_sp_minus_sc_at_read_L_mm": r4(len_gap_l0 * scale, 4)}

    margins_adopted = margins_at(adopted) if adopted is not None else None
    margins_read = margins_at(theta0_point) if theta0_point is not None else None

    # ---- Check each drive against THIS pair's readings ----
    model_checks = []
    for name in MAP_ORDER:
        matrix = np.asarray(criteria["maps"][name], dtype=float)
        check = {"drive": name}
        if v0 is not None:
            v1_point = matrix @ v0
            theta1_pred = angle_deg(v1_point)
            l1_pred = hypot(float(v1_point[0]), float(v1_point[1]))
            check.update({
                "predicted_final_direction_deg": r4(theta1_pred),
                "predicted_directed_turn_deg": r4(theta1_pred - theta0_point),
                "predicted_final_length_px": r4(l1_pred, 3),
                "predicted_elongation_px": r4(l1_pred - l0_point, 3) if l0_point is not None else None,
                "predicted_elongation_mm": r4((l1_pred - l0_point) * scale, 4) if l0_point is not None else None,
                "predicted_first_end_xy": [r4(station[0] - v1_point[0] / 2, 2), r4(station[1] - v1_point[1] / 2, 2)],
                "predicted_other_end_xy": [r4(station[0] + v1_point[0] / 2, 2), r4(station[1] + v1_point[1] / 2, 2)],
            })
        # Angular certificate (body band, works without endpoints).
        angle_pass = None
        angle_detail = "body angular evidence not reportable"
        if theta1_body_iv is not None and theta0_body_iv is not None and axis_b["span_meets_minimum"] and axis_a["span_meets_minimum"]:
            pred_iv = _theta_interval_over_direction(matrix, *theta0_body_iv)
            point_in_band = check.get("predicted_final_direction_deg") is not None and theta1_body_iv[0] - 0.05 <= check["predicted_final_direction_deg"] <= theta1_body_iv[1] + 0.05
            overlap = _intervals_overlap(pred_iv[0], pred_iv[1], *theta1_body_iv)
            angle_pass = bool(overlap and point_in_band)
            angle_detail = (f"predicted final-angle interval over A body band {r4(theta0_body_iv[0])}..{r4(theta0_body_iv[1])} "
                            f"-> {r4(pred_iv[0])}..{r4(pred_iv[1])}; B body band {theta1_body_iv[0]}..{theta1_body_iv[1]}; "
                            f"point {check.get('predicted_final_direction_deg')} in band={point_in_band}")
        check["angle_certificate_pass"] = angle_pass
        check["angle_certificate_detail"] = angle_detail
        # Distance certificate (two actual B endpoint marks).
        distance_pass = None
        distance_detail = "two-endpoint distance evidence unavailable"
        if b_ends and l1_iv is not None and region_a is not None:
            pred_len_iv = _interval_over_region(matrix, region_a)
            overlap = _intervals_overlap(pred_len_iv[0], pred_len_iv[1], l1_iv[0], l1_iv[1])
            joint_ok, slack, example = _joint_feasible(matrix, region_a, station, obs_end1_box, obs_end2_box, u)
            distance_pass = bool(overlap and joint_ok)
            distance_detail = (f"B distance interval {r4(l1_iv[0], 2)}..{r4(l1_iv[1], 2)} px; "
                               f"predicted length interval over A endpoint boxes {r4(pred_len_iv[0], 2)}..{r4(pred_len_iv[1], 2)}; "
                               f"joint endpoint-box feasibility={joint_ok} (best slack {slack} px, example v0={example})")
            check["joint_endpoint_feasible"] = joint_ok
            check["joint_best_slack_px"] = slack
            check["joint_example_v0_px"] = example
            check["predicted_length_interval_px"] = [r4(pred_len_iv[0], 2), r4(pred_len_iv[1], 2)]
        elif e1b["present"] or e2b["present"]:
            # One coded end survives the independent mask: report its station-relative
            # consistency as a hint only -- the distance certificate needs both ends.
            present_box = obs_end1_box if e1b["present"] else obs_end2_box
            joint_ok, slack, example = _joint_feasible(
                matrix, region_a or (0, 0, 0, 0), station,
                present_box if e1b["present"] else None,
                present_box if e2b["present"] else None, u) if region_a else (None, None, None)
            distance_detail = (f"only one B coded endpoint is supported "
                               f"({'first/pink' if e1b['present'] else 'other/green'}); the two-endpoint distance "
                               f"certificate is NOT available and the missing end is not inferred from the cutoff or plan")
            check["single_end_geometry_slack_px"] = slack
            check["single_end_geometry_consistent"] = joint_ok
        check["distance_certificate_pass"] = distance_pass
        check["distance_certificate_detail"] = distance_detail
        model_checks.append(check)

    # ---- Evidence-class separation and verdict ----
    angle_results = {c["drive"]: c["angle_certificate_pass"] for c in model_checks}
    distance_results = {c["drive"]: c["distance_certificate_pass"] for c in model_checks}
    angle_available = any(v is not None for v in angle_results.values()) and axis_b["span_meets_minimum"]
    distance_available = b_ends and a_ends
    angle_separates = angle_available and angle_results["shape_preserved"] is not None and angle_results["shape_changed"] is not None and angle_results["shape_preserved"] != angle_results["shape_changed"]
    distance_separates = distance_available and distance_results["shape_preserved"] is not None and distance_results["shape_changed"] is not None and distance_results["shape_preserved"] != distance_results["shape_changed"]

    excluded = [c["drive"] for c in model_checks if c["angle_certificate_pass"] is False or c["distance_certificate_pass"] is False]
    passing = [name for name in MAP_ORDER if name not in excluded]
    separating = angle_separates or distance_separates

    evidence_classes = [
        {"class": "directed_angle_body_band", "available": bool(angle_available),
         "separates_drives": bool(angle_separates),
         "sp_pass": angle_results["shape_preserved"], "sc_pass": angle_results["shape_changed"],
         "certificate": f"all same-colour body pixels in <=1.8 px band; span {axis_b.get('span_px')} px (need >=45)"},
        {"class": "two_coded_endpoint_distance", "available": bool(distance_available),
         "separates_drives": bool(distance_separates),
         "sp_pass": distance_results["shape_preserved"], "sc_pass": distance_results["shape_changed"],
         "certificate": "two supported labelled centroid marks, +/-0.5 px per axis; no extrapolation"},
    ]

    return_context = options.get("return_context") if isinstance(options.get("return_context"), dict) else None
    verdict = _verdict(passing, excluded, separating, angle_separates, distance_separates,
                       angle_available, distance_available, model_checks, criteria,
                       adopted, initial_interval, margins_adopted, return_context)

    statistics = {
        "photographed_pair": pair.pair_id,
        "measured_interval_s": r4(interval_s, 6),
        "mm_per_native_pixel": r4(scale, 6),
        "station_x_px": station[0], "station_y_px": station[1],
        "adopted_trial_direction_deg": adopted,
        "adopted_in_launch_range": bool(adopted_in_range),
        "adopted_matches_this_first_photo": adopted_matches_read,
        "read_initial_direction_deg": r4(theta0_point, 3),
        "initial_direction_body_band_deg": [theta0_body_iv[0], theta0_body_iv[1]] if theta0_body_iv else None,
        "read_final_direction_deg": r4(theta1_point, 3),
        "final_direction_body_band_deg": [theta1_body_iv[0], theta1_body_iv[1]] if theta1_body_iv else None,
        "directed_turn_deg": r4(turn_point, 3),
        "directed_turn_body_interval_deg": list(turn_body_iv) if turn_body_iv else None,
        "original_length_px": r4(l0_point, 3),
        "original_length_mm": r4(l0_point * scale, 4) if l0_point is not None else None,
        "original_length_interval_px": [r4(l0_iv[0], 2), r4(l0_iv[1], 2)] if l0_iv else None,
        "final_length_px": r4(l1_point, 3),
        "final_length_mm": r4(l1_point * scale, 4) if l1_point is not None else None,
        "final_length_interval_px": [r4(l1_iv[0], 2), r4(l1_iv[1], 2)] if l1_iv else None,
        "actual_elongation_px": r4(elongation_point, 3),
        "actual_elongation_mm": r4(elongation_point * scale, 4) if elongation_point is not None else None,
        "elongation_interval_px": list(elongation_iv) if elongation_iv else None,
        "angle_margin_at_adopted_turn_gap_deg": margins_adopted["turn_gap_sp_minus_sc_deg"] if margins_adopted else None,
        "length_margin_at_adopted_gap_px": margins_adopted["length_gap_sp_minus_sc_at_read_L_px"] if margins_adopted else None,
        "length_margin_at_adopted_gap_mm": margins_adopted["length_gap_sp_minus_sc_at_read_L_mm"] if margins_adopted else None,
        "sweep_max_turn_gap_deg": r4(abs(max_turn_gap_row["turn_gap_sp_minus_sc_deg"]), 3),
        "sweep_max_turn_gap_at_theta0_deg": max_turn_gap_row["theta0_deg"],
        "sweep_max_length_gap_at_plan78_px": r4(abs(max_len_gap_row["length_gap_sp_minus_sc_at_L_px"]), 3),
        "sweep_max_length_gap_at_theta0_deg": max_len_gap_row["theta0_deg"],
        "body_span_A_px": axis_a.get("span_px"), "body_span_B_px": axis_b.get("span_px"),
        "B_other_end_supported": e2b["present"], "B_first_end_supported": e1b["present"],
        "B_mask_unsupported_pixels": gap_b["unsupported_pixels"],
        "verdict_outcome": verdict["outcome"],
        "confirmed_drive": verdict["confirmed_drive"],
        "adopted_evidence_class": verdict["adopted_evidence_class"],
    }

    report = {
        "title": "Material-line dye test sheet · 染线试验单 at local-curl station",
        "sheet_kind": SHEET_KIND,
        "legend": ("One three-colour dye line centred on the fixed station; readings use the photographed "
                   "25 ms dual-pulse code and the four measured ruler pitch. The body band gives the directed "
                   "angle certificate; the two coded endpoint marks give the length certificate. Each calibrated "
                   "drive is checked with the SAME direction read from this pair's first original."),
        "station_native_xy": station,
        "card_reference": CARD_REFERENCE,
        "criteria_signature": criteria_signature,
        "criteria": criteria,
        "provenance": {
            "photographed_pair": pair.pair_id,
            "pulse_interval_s": interval_s,
            "mm_per_native_pixel": scale,
            "clock_A_first": clock_a,
            "clock_B_second": clock_b,
            "gauge_mm_per_px": pair.fixture.mm_per_px,
            "gauge_horizontal_spans_px": list(pair.fixture.horizontal_spans),
            "gauge_vertical_spans_px": list(pair.fixture.vertical_spans),
            "gauge_skew_or_disagreement": pair.fixture.skew_error,
            "station_midpoint_offset_A_px": centre_holds_a,
            "station_midpoint_offset_B_px": centre_holds_b,
            "support_gap_A": gap_a, "support_gap_B": gap_b,
        },
        "endpoint_marks": endpoints,
        "body_axes": body_axes,
        "direction_readings": [
            {"photo": "A_first", "directed_angle_deg": r4(theta0_point, 3),
             "endpoint_box_interval_deg": [r4(theta0_end_iv[0], 2), r4(theta0_end_iv[1], 2)] if theta0_end_iv else None,
             "body_band_interval_deg": list(theta0_body_iv) if theta0_body_iv else None},
            {"photo": "B_second", "directed_angle_deg": r4(theta1_point, 3),
             "endpoint_box_interval_deg": [r4(theta1_end_iv[0], 2), r4(theta1_end_iv[1], 2)] if theta1_end_iv else None,
             "body_band_interval_deg": list(theta1_body_iv) if theta1_body_iv else None,
             "directed_turn_point_deg": r4(turn_point, 3),
             "directed_turn_body_interval_deg": list(turn_body_iv) if turn_body_iv else None,
             "directed_turn_endpoint_interval_deg": list(turn_end_iv) if turn_end_iv else None},
        ],
        "length_readings": [
            {"photo": "A_first", "endpoint_distance_px": r4(l0_point, 3), "endpoint_distance_mm": r4(l0_point * scale, 4) if l0_point is not None else None,
             "distance_interval_px": [r4(l0_iv[0], 2), r4(l0_iv[1], 2)] if l0_iv else None},
            {"photo": "B_second", "endpoint_distance_px": r4(l1_point, 3), "endpoint_distance_mm": r4(l1_point * scale, 4) if l1_point is not None else None,
             "distance_interval_px": [r4(l1_iv[0], 2), r4(l1_iv[1], 2)] if l1_iv else None,
             "actual_elongation_point_px": r4(elongation_point, 3),
             "actual_elongation_point_mm": r4(elongation_point * scale, 4) if elongation_point is not None else None,
             "elongation_interval_px": list(elongation_iv) if elongation_iv else None},
        ],
        "angle_sweep": sweep,
        "sweep_extrema": {
            "max_turn_gap_deg": r4(abs(max_turn_gap_row["turn_gap_sp_minus_sc_deg"]), 3),
            "max_turn_gap_at_theta0_deg": max_turn_gap_row["theta0_deg"],
            "max_length_gap_at_plan78_px": r4(abs(max_len_gap_row["length_gap_sp_minus_sc_at_L_px"]), 3),
            "max_length_gap_at_theta0_deg": max_len_gap_row["theta0_deg"],
        },
        "margins_at_adopted_direction": margins_adopted,
        "margins_at_read_direction": margins_read,
        "evidence_classes": evidence_classes,
        "model_checks": model_checks,
        "verdict": verdict,
        "return_context": return_context,
        "plate": _plate_annotations({
            "criteria": criteria, "station": station, "adopted": adopted, "theta0_point": theta0_point,
            "theta1_point": theta1_point, "turn_point": turn_point, "l0_point": l0_point, "l1_point": l1_point,
            "elongation_point": elongation_point, "theta0_body_iv": theta0_body_iv, "theta1_body_iv": theta1_body_iv,
            "turn_body_iv": turn_body_iv, "l0_iv": l0_iv, "l1_iv": l1_iv, "elongation_iv": elongation_iv,
            "margins_adopted": margins_adopted, "verdict": verdict, "model_checks": model_checks,
            "e1a": e1a, "e2a": e2a, "e1b": e1b, "e2b": e2b, "gap_b": gap_b, "pair": pair}),
        "statistics": statistics,
        "eligibility": {"eligible": True,
                        "reason": "The dye-line sheet was read from the two original exposures with their independent masks; the verdict states which signed certificate supports the drive decision."},
    }

    arrays = _evidence_planes(first, second, criteria, axis_a, axis_b, e1a, e2a, e1b, e2b,
                              station, model_checks, gap_b)
    return report, arrays


def _verdict(passing, excluded, separating, angle_separates, distance_separates,
             angle_available, distance_available, model_checks, criteria, adopted,
             initial_interval, margins_adopted, return_context):
    outcome = None
    confirmed = None
    adopted_class = None
    missing = None
    conflicts = []
    if len(passing) == 1 and separating:
        confirmed = passing[0]
        # The angular body certificate is the robust primary witness whenever it
        # separates; the distance class is adopted when the angle is degenerate
        # (the two maps share their final angle near theta0 = 0).
        adopted_class = "directed_angle_body_band" if angle_separates else "two_coded_endpoint_distance"
        if confirmed == "shape_preserved":
            summary_en = ("Only shape_preserved (rigid rotation, original length kept) satisfies the signed "
                          "certificates; shape_changed is contradicted by the read directed angle/endpoints.")
            summary_cn = "仅 shape_preserved（保长刚性转动）通过所签判据；shape_changed 与实读有向转角/端点冲突。"
        else:
            summary_en = ("Only shape_changed (the calibrated stretching/shearing mode) satisfies the signed "
                          "certificates; shape_preserved is contradicted by the read angle or endpoint distance.")
            summary_cn = "仅 shape_changed（带伸长/剪切的已校模式）通过所签判据；shape_preserved 被实读转角或端距排除。"
    elif not passing:
        outcome = "conflict"
        for check in model_checks:
            conflicts.append(f"{check['drive']}: angle_pass={check['angle_certificate_pass']}, distance_pass={check['distance_certificate_pass']}")
        summary_en = "Neither calibrated drive fits the actual readings under the signed certificates; the conflicts are listed."
        summary_cn = "两种已校驱动都不合实读；已列出具体判据冲突，不得强行选边。"
    else:
        outcome = "both_explain_pending"
        if not distance_available:
            missing = ("the two separately supported coded endpoint marks are not both photographed under the "
                       "independent mask, so the length/elongation certificate is absent; where the two maps give "
                       "nearly the same final angle at this launch direction the body band cannot separate them")
        elif not angle_available:
            missing = "the body angular certificate could not be reported (short or masked true body)"
        else:
            missing = "the available certificates do not separate the two drives at this launch direction"
        summary_en = "Both drives remain compatible with the available evidence; the missing witness is stated."
        summary_cn = "两种驱动都能解释现有证据；按规则记待证，并指出尚缺哪一类见证。"
    if outcome is None:
        outcome = "confirmed_single_drive"
    if outcome == "both_explain_pending":
        # keep the label used by the return protocol
        outcome = "pending_evidence"
    result = {
        "outcome": outcome,
        "confirmed_drive": confirmed,
        "excluded_drives": excluded,
        "passing_drives": passing,
        "angle_certificate_separates": bool(angle_separates),
        "distance_certificate_separates": bool(distance_separates),
        "adopted_evidence_class": adopted_class,
        "missing_witness": missing,
        "conflicts": conflicts,
        "summary_en": summary_en if outcome != "pending_evidence" else (
            "Insufficient signed evidence to choose a drive; record as pending and obtain the missing witness."),
        "summary_cn": summary_cn if outcome != "pending_evidence" else (
            "支撑不足，记待证；原单不改写，需补缺失见证（如被罩色端的实距或非退化起向回件）。"),
    }
    if isinstance(return_context, dict):
        original_drive = return_context.get("original_confirmed_drive")
        result["return_protocol"] = {
            "role": return_context.get("role", "independent_return"),
            "return_of_result": return_context.get("return_of_result"),
            "criteria_signature_matches": return_context.get("criteria_signature") == sha256(json_text(criteria).encode()).hexdigest()
            if return_context.get("criteria_signature") else None,
            "re_read_initial_direction_from_this_first_photo": True,
            "uses_this_return_real_final_photo_and_independent_mask": True,
            "criteria_still_separate_on_this_pair": bool(separating and confirmed is not None),
            "return_confirmed_drive": confirmed,
            "differs_from_original_sheet_drive": (confirmed != original_drive) if original_drive and confirmed else None,
            "note": ("A return evidencing the other calibrated mode is recorded as a mode difference/non-conformance "
                     "for this return pair; the original P11 finding is immutable and is not rewritten."),
        }
    return result


# ---------------------------------------------------------------------------
# Evidence planes and annotated plate
# ---------------------------------------------------------------------------

def _raster_segment(shape, p, q, width=1):
    mask = Image.new("L", (shape[1], shape[0]), 0)
    draw = ImageDraw.Draw(mask)
    draw.line((float(p[0]), float(p[1]), float(q[0]), float(q[1])), fill=1, width=width)
    return np.asarray(mask, dtype=bool)


def _evidence_planes(first, second, criteria, axis_a, axis_b, e1a, e2a, e1b, e2b,
                      station, model_checks, gap_b):
    h, w = first.shape
    luminance = first.rgb @ np.array([0.2126, 0.7152, 0.0722]) / 255.0
    body_a = np.all(first.rgb == np.asarray(criteria["body_RGB"], dtype=np.uint8), axis=2) & first.valid
    body_b = np.all(second.rgb == np.asarray(criteria["body_RGB"], dtype=np.uint8), axis=2) & second.valid
    ends_a = (np.all(first.rgb == np.asarray(criteria["first_end_RGB"], dtype=np.uint8), axis=2) |
              np.all(first.rgb == np.asarray(criteria["other_end_RGB"], dtype=np.uint8), axis=2)) & first.valid
    ends_b = (np.all(second.rgb == np.asarray(criteria["first_end_RGB"], dtype=np.uint8), axis=2) |
              np.all(second.rgb == np.asarray(criteria["other_end_RGB"], dtype=np.uint8), axis=2)) & second.valid
    station_mark = np.zeros((h, w), dtype=bool)
    sx, sy = int(round(station[0])), int(round(station[1]))
    station_mark[max(0, sy - 4):sy + 5, max(0, sx):sx + 1] = True
    station_mark[max(0, sy):sy + 1, max(0, sx - 4):sx + 5] = True
    predict_sp = np.zeros((h, w), dtype=bool)
    predict_sc = np.zeros((h, w), dtype=bool)
    for check in model_checks:
        if check["drive"] == "shape_preserved" and check.get("predicted_first_end_xy"):
            predict_sp |= _raster_segment((h, w), check["predicted_first_end_xy"], check["predicted_other_end_xy"], width=1)
        if check["drive"] == "shape_changed" and check.get("predicted_first_end_xy"):
            predict_sc |= _raster_segment((h, w), check["predicted_first_end_xy"], check["predicted_other_end_xy"], width=1)
    mask_gap_b = ~second.valid
    return {
        "main": luminance.astype(np.float64),
        "support": first.valid.astype(bool),
        "body_a": body_a, "body_b": body_b, "ends_a": ends_a, "ends_b": ends_b,
        "station_mark": station_mark, "predict_sp": predict_sp, "predict_sc": predict_sc,
        "mask_gap_b": mask_gap_b,
    }


def _plate_annotations(kw):
    """Compact, JSON-safe drawing instructions + English plate text."""
    c = kw["criteria"]
    return {
        "panel_scale": 3,
        "colors": {k: list(v) for k, v in PLATE_COLORS.items()},
        "station": [r4(kw["station"][0], 2), r4(kw["station"][1], 2)],
        "A": {"end1": [kw["e1a"]["centroid_x_px"], kw["e1a"]["centroid_y_px"]] if kw["e1a"]["present"] else None,
              "end2": [kw["e2a"]["centroid_x_px"], kw["e2a"]["centroid_y_px"]] if kw["e2a"]["present"] else None},
        "B": {"end1": [kw["e1b"]["centroid_x_px"], kw["e1b"]["centroid_y_px"]] if kw["e1b"]["present"] else None,
              "end2": [kw["e2b"]["centroid_x_px"], kw["e2b"]["centroid_y_px"]] if kw["e2b"]["present"] else None,
              "mask_bbox": kw["gap_b"].get("bbox"), "mask_unsupported": kw["gap_b"]["unsupported_pixels"]},
        "readings": {
            "theta0": kw["theta0_point"], "theta1": kw["theta1_point"], "turn": kw["turn_point"],
            "theta0_band": kw["theta0_body_iv"], "theta1_band": kw["theta1_body_iv"], "turn_band": kw["turn_body_iv"],
            "l0": kw["l0_point"], "l1": kw["l1_point"], "elongation": kw["elongation_point"],
            "l0_interval": kw["l0_iv"], "l1_interval": kw["l1_iv"], "elongation_interval": kw["elongation_iv"],
        },
        "margins_adopted": kw["margins_adopted"],
        "verdict_outcome": kw["verdict"]["outcome"],
        "confirmed_drive": kw["verdict"]["confirmed_drive"],
        "adopted_evidence_class": kw["verdict"]["adopted_evidence_class"],
        "summary_en": kw["verdict"]["summary_en"],
        "model_lines": [{"drive": c["drive"],
                         "first": c.get("predicted_first_end_xy"), "other": c.get("predicted_other_end_xy"),
                         "theta1": c.get("predicted_final_direction_deg"),
                         "turn": c.get("predicted_directed_turn_deg"),
                         "length": c.get("predicted_final_length_px"),
                         "angle_pass": c["angle_certificate_pass"],
                         "distance_pass": c["distance_certificate_pass"]} for c in kw["model_checks"]],
        "clock": {"pair": kw["pair"].pair_id, "interval_s": kw["pair"].interval,
                  "mm_per_px": kw["pair"].fixture.mm_per_px},
        "criteria_text": ("Certified: body RGB %s; first end %s; other end %s; centroid +/-%s px; body band <= %s px; "
                          "body span >= %s px; launch angles %s..%s deg (x-positive, y-down)." % (
                              c["body_RGB"], c["first_end_RGB"], c["other_end_RGB"],
                              c["endpoint_coordinate_uncertainty_px"], c["body_band_total_width_px"],
                              c["minimum_body_span_px"], c["continuous_initial_direction_degrees_inclusive"][0],
                              c["continuous_initial_direction_degrees_inclusive"][1])),
    }


def _font(size=15):
    return ImageFont.load_default(size=size)


def _draw_panel(base_rgb, annotations, side, caption):
    scale = annotations["panel_scale"]
    img = Image.fromarray(base_rgb).resize((base_rgb.shape[1] * scale, base_rgb.shape[0] * scale),
                                           Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(img)
    w, h = img.size
    # native coordinate grid every 10 px
    for gx in range(0, base_rgb.shape[1] + 1, 10):
        x = gx * scale
        draw.line((x, 0, x, h), fill=(70, 70, 70), width=1)
    for gy in range(0, base_rgb.shape[0] + 1, 10):
        y = gy * scale
        draw.line((0, y, w, y), fill=(70, 70, 70), width=1)
    colors = {key: tuple(value) for key, value in annotations["colors"].items()}

    def S(p):
        return (float(p[0]) * scale, float(p[1]) * scale)

    sx, sy = S(annotations["station"])
    draw.line((sx - 14, sy, sx + 14, sy), fill=colors["station"], width=2)
    draw.line((sx, sy - 14, sx, sy + 14), fill=colors["station"], width=2)

    panel = annotations[side]
    # observed endpoint marks
    for key, color_name, tag in (("end1", "ends_a", "E1 first"), ("end2", "ends_b", "E2 other")):
        point = panel.get(key)
        if point:
            x, y = S(point)
            draw.ellipse((x - 7, y - 7, x + 7, y + 7), outline=colors[color_name], width=3)
            draw.text((x + 9, y - 8), f"{tag} {point[0]:.1f},{point[1]:.1f}", fill=colors[color_name], font=_font(14))
    # independent mask hole on B
    if side == "B" and panel.get("mask_bbox"):
        x0, y0, x1, y1 = panel["mask_bbox"]
        draw.rectangle((x0 * scale, y0 * scale, (x1 + 1) * scale, (y1 + 1) * scale),
                       outline=colors["mask"], width=3)
        draw.text((x0 * scale, max(2, y0 * scale - 20)),
                  f"independent mask gap ({panel['mask_unsupported']} px)", fill=colors["mask"], font=_font(14))
    # model prediction segments on the B panel (legend + pass/fail in footer)
    if side == "B":
        for line in annotations["model_lines"]:
            if line["first"] and line["other"]:
                color = colors["sp"] if line["drive"] == "shape_preserved" else colors["sc"]
                p, q = S(line["first"]), S(line["other"])
                draw.line((p[0], p[1], q[0], q[1]), fill=color, width=3)
    # A panel: the label-matched read vector between the two recorded ends
    if side == "A" and panel.get("end1") and panel.get("end2"):
        p, q = S(panel["end1"]), S(panel["end2"])
        draw.line((p[0], p[1], q[0], q[1]), fill=colors["axis"], width=2)
    return img, caption


def _wrap_text(draw, text, font, max_width):
    words = str(text).split()
    wrapped, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            wrapped.append(current)
            current = word
    if current:
        wrapped.append(current)
    return wrapped or [""]


def material_line_plate(frames, report):
    """Annotated two-panel evidence plate for a saved material-line finding."""
    ann = report.get("plate")
    if not ann:
        raise InputError("This finding has no material-line plate annotations.")
    first, second = frames[0], frames[1]
    scale = ann["panel_scale"]
    panel_w = first.rgb.shape[1] * scale
    panel_h = first.rgb.shape[0] * scale
    margin = 24
    gap = 28
    width = margin * 2 + panel_w * 2 + gap
    header_h = 118
    clock = ann["clock"]
    font_title = _font(24)
    font = _font(16)
    font_small = _font(14)
    measure = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    text_width = width - 2 * margin

    r = ann["readings"]
    mm = clock["mm_per_px"]

    def deg(value, digits=2):
        return "—" if value is None else f"{value:.{digits}f}"

    theta0_line = f"Initial direction theta0 = {deg(r['theta0'])} deg"
    if r["theta0_band"]:
        theta0_line += f" (body band {r['theta0_band'][0]:.2f}..{r['theta0_band'][1]:.2f})"
    theta1_line = f"Final direction theta1 = {deg(r['theta1'])} deg"
    if r["theta1_band"]:
        theta1_line += f" (body band {r['theta1_band'][0]:.2f}..{r['theta1_band'][1]:.2f})"
    if r["turn"] is not None:
        theta1_line += f"  | directed turn {r['turn']:+.2f} deg"
        if r["turn_band"]:
            theta1_line += f" (certificate interval {r['turn_band'][0]:+.2f}..{r['turn_band'][1]:+.2f})"
    lines = [theta0_line, theta1_line]
    if r["l0"] is not None:
        l0_line = f"Original length L0 = {r['l0']:.2f} px = {r['l0'] * mm:.3f} mm"
        if r["l0_interval"]:
            l0_line += f" (interval {r['l0_interval'][0]:.2f}..{r['l0_interval'][1]:.2f} px)"
        lines.append(l0_line)
    else:
        lines.append("Original length L0 not certified from two coded endpoints.")
    if r["l1"] is not None:
        l1_line = f"Final length L1 = {r['l1']:.2f} px = {r['l1'] * mm:.3f} mm"
        if r["l1_interval"]:
            l1_line += f" (interval {r['l1_interval'][0]:.2f}..{r['l1_interval'][1]:.2f} px)"
        if r["elongation"] is not None:
            l1_line += f"  | point elongation {r['elongation']:+.2f} px = {r['elongation'] * mm:+.4f} mm"
        lines.append(l1_line)
    else:
        lines.append("Final length L1 NOT certified: a coded end is absent under the independent mask; "
                     "the body cutoff and the nominal 78 px plan are not substituted.")
    ma = ann.get("margins_adopted")
    if ma:
        lines.append(f"At adopted theta0={ma['theta0_deg']:.1f}: turn gap (SP-SC) = "
                     f"{ma['turn_gap_sp_minus_sc_deg']:+.2f} deg; length gap L(SP)-L(SC) = "
                     f"{ma['length_gap_sp_minus_sc_at_read_L_px']:+.2f} px = "
                     f"{ma['length_gap_sp_minus_sc_at_read_L_mm']:+.4f} mm")
    legend_parts = []
    for line in ann["model_lines"]:
        tag = "SP shape_preserved" if line["drive"] == "shape_preserved" else "SC shape_changed"
        legend_parts.append(f"{tag}: angle={line['angle_pass']} distance={line['distance_pass']}")
    lines.append("B-panel model segments: cyan = " + "; ".join(legend_parts) + ".")
    lines.append(ann["criteria_text"])

    wrapped = []
    for line in lines:
        wrapped.extend(_wrap_text(measure, line, font_small, text_width))
    line_h = 18
    footer_top_gap = 16
    footer_height = len(wrapped) * line_h + 8
    y0 = header_h
    height = y0 + panel_h + footer_top_gap + footer_height + 20
    plate = Image.new("RGB", (width, height), (248, 248, 242))
    draw = ImageDraw.Draw(plate)
    draw.text((margin, 14), "PulseFlow material-line dye test sheet", fill=(18, 28, 34), font=font_title)
    verdict = ann["verdict_outcome"]
    drive = ann["confirmed_drive"] or "no single drive"
    head = (f"Pair P{clock['pair']} · clock {clock['interval_s']*1000:g} ms · scale {clock['mm_per_px']:g} mm/px · "
            f"verdict: {verdict} / {drive} · evidence: {ann['adopted_evidence_class'] or '-'}")
    draw.text((margin, 50), head[:150], fill=(57, 110, 87), font=font)
    draw.text((margin, 76), ann["summary_en"][:170], fill=(68, 82, 87), font=font_small)

    panel_a, _ = _draw_panel(first.rgb, ann, "A", "A first exposure")
    panel_b, _ = _draw_panel(second.rgb, ann, "B", "B second exposure")
    plate.paste(panel_a, (margin, y0))
    plate.paste(panel_b, (margin + panel_w + gap, y0))
    draw.text((margin, y0 - 22), f"A · first original (pair {clock['pair']}, exposure 1)", fill=(18, 28, 34), font=font)
    draw.text((margin + panel_w + gap, y0 - 22), f"B · second original (pair {clock['pair']}, exposure 2)", fill=(18, 28, 34), font=font)
    draw.rectangle((margin, y0, margin + panel_w - 1, y0 + panel_h - 1), outline=(30, 30, 30), width=2)
    draw.rectangle((margin + panel_w + gap, y0, margin + 2 * panel_w + gap - 1, y0 + panel_h - 1),
                   outline=(30, 30, 30), width=2)

    y = y0 + panel_h + footer_top_gap
    for line in wrapped:
        draw.text((margin, y), line, fill=(34, 44, 50), font=font_small)
        y += line_h
    out = BytesIO()
    plate.save(out, format="PNG")
    return out.getvalue()
