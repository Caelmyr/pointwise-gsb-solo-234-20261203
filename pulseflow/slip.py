"""Certify opposed tracer slip along a photographed fluorescent interface.

The fluorescent guide is read independently on each original exposure. One pair of
same-distance native windows is placed symmetrically on the actual normal at the card
station; each side testifies only with original pixels that stay on its own side of the
photographed guide in both exposures. The two reads are never merged into one
cross-interface peak. A saved ticket records the weaker side's common support and the
farthest evidenced pixel distance from the guide as the promises an independent return
must keep to reuse the ticket.
"""

from dataclasses import dataclass
from math import hypot

import numpy as np

from .field import Pair, detector_arrays
from .values import InputError, integer, rounded, value_range

EPSILON = 1e-9


@dataclass(frozen=True)
class SlipCard:
    ink: tuple
    station_x: int
    span: tuple
    min_columns: int
    radius: int
    search: int
    min_common: float
    min_correlation: float
    min_lead: float
    min_texture: float
    standoffs: tuple
    shift_uncertainty: float
    normal_limit: float
    max_distance_mm: float
    max_gradient: float

    @classmethod
    def read(cls, options):
        ink = tuple(integer(options.get(f"mark_{channel}", default), f"Guide mark {channel} channel", 0, 255)
                    for channel, default in (("r", 211), ("g", 38), ("b", 231)))
        station = integer(options.get("station_column_px", 102), "Guide station detector column", 0, 1023)
        left = integer(options.get("guide_span_left_px", 80), "Guide span first column", 0, 1016)
        right = integer(options.get("guide_span_right_px", 123), "Guide span last column", left + 7, 1024)
        radius = integer(options.get("window_radius_px", 5), "Side window radius", 3, 9)
        search = integer(options.get("maximum_shift_px", 6), "Native translation search", 2, 12)
        first = value_range(options.get("standoff_first_px", 5.5), "First symmetric standoff", 2, 200)
        last = value_range(options.get("standoff_last_px", 17.5), "Last symmetric standoff", first, 400)
        step = value_range(options.get("standoff_step_px", 1.0), "Standoff adjustment", 0.25, 50)
        count = int(round((last - first) / step)) + 1
        if count > 40:
            raise InputError("Reduce the symmetric standoff span to at most 40 evaluated pairs.")
        return cls(
            ink, station, (left, right),
            integer(options.get("minimum_guide_columns", 8), "Minimum supported guide columns", 2, 400),
            radius, search,
            value_range(options.get("minimum_common_fraction", .83), "Minimum common original support", .5, 1),
            value_range(options.get("minimum_correlation", .58), "Minimum normalized correlation", .15, .99),
            value_range(options.get("minimum_peak_lead", .10), "Minimum lead over a remote peak", .015, .6),
            value_range(options.get("minimum_luminance_texture_dn", 4.0), "Native luminance texture", 1, 60),
            tuple(first + index * step for index in range(count)),
            value_range(options.get("shift_component_uncertainty_px", .5), "Integer shift component uncertainty", 0, 2),
            value_range(options.get("allowed_normal_slip_mm_per_s", 2.5), "Allowed absolute normal slip", .01, 1000),
            value_range(options.get("maximum_side_window_distance_mm", 2.875), "Maximum side window distance", .05, 500),
            value_range(options.get("maximum_tangent_gradient_mm_per_s_per_mm", 6.0),
                        "Allowed tangential speed change toward the guide", .01, 1000),
        )

    @property
    def cells(self):
        return (2 * self.radius + 1) ** 2


@dataclass(frozen=True)
class Guide:
    slope: float
    intercept: float
    columns: int
    residual: float

    def point_at(self, x):
        return np.array([float(x), self.slope * x + self.intercept])

    @property
    def tangent(self):
        length = hypot(1.0, self.slope)
        return np.array([1.0 / length, self.slope / length])

    @property
    def normal(self):
        tangent = self.tangent
        return np.array([-tangent[1], tangent[0]])

    def public(self, index, station_x):
        tangent, normal = self.tangent, self.normal
        return {
            "capture_index": index, "slope": rounded(self.slope, 6),
            "intercept_px": rounded(self.intercept, 4), "supported_columns": self.columns,
            "largest_centre_residual_px": rounded(self.residual, 4),
            "station_row_px": rounded(self.slope * station_x + self.intercept, 4),
            "tangent_xy": [rounded(tangent[0], 6), rounded(tangent[1], 6)],
            "normal_xy": [rounded(normal[0], 6), rounded(normal[1], 6)],
        }


def guide_cells(frame, ink):
    difference = np.max(np.abs(frame.rgb.astype(np.int16) - np.asarray(ink)), axis=2)
    return frame.valid & (difference <= 24)


def fit_guide(frame, ink, span, min_columns):
    marks = guide_cells(frame, ink)
    columns, centres = [], []
    for x in range(span[0], min(span[1] + 1, frame.shape[1])):
        rows = np.nonzero(marks[:, x])[0]
        if len(rows):
            columns.append(x)
            centres.append((rows[0] + rows[-1]) / 2)
    if len(columns) < min_columns:
        return None, marks, len(columns)
    columns = np.asarray(columns, dtype=float)
    centres = np.asarray(centres, dtype=float)
    slope, intercept = np.polyfit(columns, centres, 1)
    residual = float(np.max(np.abs(centres - (slope * columns + intercept))))
    return Guide(float(slope), float(intercept), len(columns), residual), marks, len(columns)


@dataclass(frozen=True)
class Sides:
    """Per-original same-side testimony masks and signed normal coordinates."""

    usable: tuple
    side_of: tuple
    signed: tuple

    @classmethod
    def read(cls, pair, card, guides, marks):
        usable, side_of, signed = [], [], []
        for frame, guide, mark in zip((pair.before, pair.after), guides, marks, strict=True):
            usable.append(frame.valid & ~mark)
            yy, xx = np.mgrid[0:frame.shape[0], 0:frame.shape[1]]
            origin = guide.point_at(card.station_x)
            coordinate = (xx - origin[0]) * guide.normal[0] + (yy - origin[1]) * guide.normal[1]
            signed.append(coordinate)
            side_of.append(np.sign(coordinate).astype(np.int8))
        return cls(tuple(usable), tuple(side_of), tuple(signed))


def side_window(pair, arrays, sides, card, guide, standoff, side):
    centre = guide.point_at(card.station_x) + side * standoff * guide.normal
    cx, cy = int(np.rint(centre[0])), int(np.rint(centre[1]))
    extent = card.radius + card.search
    record = {"standoff_px": rounded(standoff, 4), "side": "upper" if side < 0 else "lower",
              "native_x": cx, "native_y": cy}
    height, width = pair.shape
    if not (extent <= cx < width - extent and extent <= cy < height - extent):
        return record | {"status": "window leaves detector", "qualified": False}
    radius = card.radius
    rows = np.s_[cy - radius:cy + radius + 1]
    cols = np.s_[cx - radius:cx + radius + 1]
    before_ok = sides.usable[0][rows, cols] & (sides.side_of[0][rows, cols] == side)
    first, second = arrays
    source_first = first[rows, cols]
    scores = {}
    best_density = 0.0
    for dy in range(-card.search, card.search + 1):
        for dx in range(-card.search, card.search + 1):
            moved_rows = np.s_[cy - radius + dy:cy + radius + dy + 1]
            moved_cols = np.s_[cx - radius + dx:cx + radius + dx + 1]
            common = before_ok & sides.usable[1][moved_rows, moved_cols] & \
                     (sides.side_of[1][moved_rows, moved_cols] == side)
            density = float(common.sum()) / card.cells
            best_density = max(best_density, density)
            if density < card.min_common:
                continue
            a = source_first[common].astype(float)
            b = second[moved_rows, moved_cols][common].astype(float)
            a, b = a - a.mean(), b - b.mean()
            norm_a, norm_b = float(np.linalg.norm(a)), float(np.linalg.norm(b))
            if min(norm_a, norm_b) < card.min_texture * np.sqrt(common.sum()):
                continue
            scores[(dx, dy)] = (float(np.clip(a @ b / (norm_a * norm_b), -1, 1)), density)
    if not scores:
        state = "missing original support" if best_density < card.min_common else "insufficient native texture"
        return record | {"status": state, "qualified": False, "best_common_support": rounded(best_density, 5)}
    peak = max(scores, key=lambda shift: (scores[shift][0], -hypot(*shift)))
    dx, dy = peak
    strength, density = scores[peak]
    alternates = [shift for shift in scores if max(abs(shift[0] - dx), abs(shift[1] - dy)) > 1]
    remote = max((scores[shift][0] for shift in alternates), default=None)
    lead = strength - remote if remote is not None else None
    state = ("weak peak" if strength < card.min_correlation else
             "search boundary" if max(abs(dx), abs(dy)) == card.search else
             "ambiguous alternate" if lead is None or lead < card.min_lead else "measured")
    record |= {"status": state, "qualified": state == "measured", "integer_dx_px": dx, "integer_dy_px": dy,
               "correlation": rounded(strength, 5), "remote_peak": rounded(remote, 5),
               "peak_gap": rounded(lead, 5), "common_support": rounded(density, 5)}
    if state == "measured":
        moved_rows = np.s_[cy - radius + dy:cy + radius + dy + 1]
        moved_cols = np.s_[cx - radius + dx:cx + radius + dx + 1]
        common = before_ok & sides.usable[1][moved_rows, moved_cols] & \
                 (sides.side_of[1][moved_rows, moved_cols] == side)
        distance = max(float(np.abs(sides.signed[0][rows, cols][common]).max()),
                       float(np.abs(sides.signed[1][moved_rows, moved_cols][common]).max()))
        record |= {"support_cells": int(common.sum()),
                   "observed_distance_px": rounded(distance, 4),
                   "observed_distance_mm": rounded(distance * pair.fixture.mm_per_px, 5),
                   "source_x0": cx - radius, "source_y0": cy - radius,
                   "source_x1_exclusive": cx + radius + 1, "source_y1_exclusive": cy + radius + 1,
                   "support_mask": common}
    return record


def judge_pair(pair, card, tangent, normal, guide_speed, upper, lower):
    """Combine one standoff's two side reads into a signable decision."""
    combined = {"standoff_px": upper["standoff_px"],
                "upper_status": upper["status"], "lower_status": lower["status"],
                "upper_common_support": upper.get("common_support", upper.get("best_common_support")),
                "lower_common_support": lower.get("common_support", lower.get("best_common_support")),
                "signable": False}
    if not (upper["qualified"] and lower["qualified"]):
        missing = [f"{name} window {row['status']}" for name, row in (("upper", upper), ("lower", lower))
                   if not row["qualified"]]
        return combined | {"held_back": "; ".join(missing)}
    distance_mm = max(upper["observed_distance_mm"], lower["observed_distance_mm"])
    enlarge = card.max_gradient * distance_mm
    held = []
    intervals = {}
    for name, row in (("upper", upper), ("lower", lower)):
        shift = np.array([row["integer_dx_px"], row["integer_dy_px"]], dtype=float)
        along = float(shift @ tangent)
        across = float(shift @ normal)
        t_slack = card.shift_uncertainty * (abs(tangent[0]) + abs(tangent[1]))
        n_slack = card.shift_uncertainty * (abs(normal[0]) + abs(normal[1]))
        edge = ((along - t_slack) * pair.rate - enlarge, (along + t_slack) * pair.rate + enlarge)
        margin = ((across - n_slack) * pair.rate - guide_speed, (across + n_slack) * pair.rate - guide_speed)
        normal_ok = bool(max(abs(margin[0]), abs(margin[1])) <= card.normal_limit + EPSILON)
        intervals[name] = (edge, margin, normal_ok)
        combined[f"{name}_integer_dx_px"] = row["integer_dx_px"]
        combined[f"{name}_integer_dy_px"] = row["integer_dy_px"]
        combined[f"{name}_edge_tangent_lo_mm_per_s"] = rounded(edge[0], 4)
        combined[f"{name}_edge_tangent_hi_mm_per_s"] = rounded(edge[1], 4)
        combined[f"{name}_relative_normal_lo_mm_per_s"] = rounded(margin[0], 4)
        combined[f"{name}_relative_normal_hi_mm_per_s"] = rounded(margin[1], 4)
        combined[f"{name}_normal_margin_mm_per_s"] = rounded(max(abs(margin[0]), abs(margin[1])), 4)
        combined[f"{name}_normal_within_limit"] = normal_ok
        if not normal_ok:
            held.append(f"{name} relative normal margin exceeds {card.normal_limit:g} mm/s")
        row["edge_tangent_interval_mm_per_s"] = [rounded(edge[0], 4), rounded(edge[1], 4)]
        row["relative_normal_interval_mm_per_s"] = [rounded(margin[0], 4), rounded(margin[1], 4)]
    upper_edge, lower_edge = intervals["upper"][0], intervals["lower"][0]
    opposed = bool((upper_edge[0] > EPSILON and lower_edge[1] < -EPSILON) or
                   (upper_edge[1] < -EPSILON and lower_edge[0] > EPSILON))
    combined["observed_distance_mm"] = rounded(distance_mm, 5)
    combined["edge_signs_definite_and_opposed"] = opposed
    if not opposed:
        held.append("edge tangential ranges are not definitely opposed")
    if distance_mm > card.max_distance_mm + EPSILON:
        held.append(f"evidenced distance exceeds {card.max_distance_mm:g} mm")
    combined["signable"] = not held
    combined["weaker_common_support"] = rounded(min(upper["common_support"], lower["common_support"]), 5)
    if held:
        combined["held_back"] = "; ".join(held)
    return combined


def evaluate(pair, card):
    """Read both guides and scan the symmetric standoff range on one photographed pair."""
    before_guide, before_marks, before_columns = fit_guide(pair.before, card.ink, card.span, card.min_columns)
    after_guide, after_marks, after_columns = fit_guide(pair.after, card.ink, card.span, card.min_columns)
    found = {"before_columns": before_columns, "after_columns": after_columns,
             "before_guide": before_guide, "after_guide": after_guide}
    if before_guide is None or after_guide is None:
        missing = [name for name, guide in (("first", before_guide), ("second", after_guide)) if guide is None]
        return found | {"available": False,
                        "reason": f"The fluorescent guide is not identified on the {' and '.join(missing)} "
                                  f"original inside the working span."}
    slope = (before_guide.slope + after_guide.slope) / 2
    length = hypot(1.0, slope)
    tangent = np.array([1.0 / length, slope / length])
    normal = np.array([-tangent[1], tangent[0]])
    move_px = float((after_guide.point_at(card.station_x) - before_guide.point_at(card.station_x)) @ normal)
    guide_speed = move_px * pair.rate
    sides = Sides.read(pair, card, (before_guide, after_guide), (before_marks, after_marks))
    arrays = detector_arrays(pair)
    candidates = []
    for standoff in card.standoffs:
        reads = [side_window(pair, arrays, sides, card, before_guide, standoff, side) for side in (-1, 1)]
        candidates.append((reads, judge_pair(pair, card, tangent, normal, guide_speed, *reads)))
    signable = [(reads, verdict) for reads, verdict in candidates if verdict["signable"]]
    adopted = signable[0] if signable else None
    return found | {"available": True, "tangent": tangent, "normal": normal,
                    "move_px": move_px, "guide_speed": guide_speed,
                    "candidates": candidates, "adopted": adopted, "sides": sides}


def public_window(row):
    return {key: value for key, value in row.items() if key != "support_mask"}


def candidate_rows(candidates):
    return [verdict for _, verdict in candidates]


def slip_planes(pair, candidates, adopted):
    main = pair.before.rgb.mean(axis=2) / 255
    selection = np.zeros(pair.shape, dtype=bool)
    if adopted is not None:
        reads, _ = adopted
        for row in reads:
            mask = row.get("support_mask")
            if mask is not None:
                selection[row["source_y0"]:row["source_y1_exclusive"],
                          row["source_x0"]:row["source_x1_exclusive"]] |= mask
    evaluated = np.zeros(pair.shape, dtype=bool)
    for reads, _ in candidates:
        for row in reads:
            x, y = row["native_x"], row["native_y"]
            evaluated[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = True
    return {"main": main, "support": pair.before.valid, "selection": selection, "uncertain": evaluated}


def guide_statistics(card, found):
    return {"station_column_px": card.station_x,
            "guide_columns_before": found["before_columns"], "guide_columns_after": found["after_columns"]}


def interface_slip(first, second, options):
    pair = Pair.read(first, second, options)
    card = SlipCard.read(options)
    found = evaluate(pair, card)
    statistics = pair.observations() | guide_statistics(card, found)
    if not found["available"]:
        return {"statistics": statistics | {"outcome": "unavailable", "slip_certified": False},
                "legend": found["reason"] + " The slip result is unavailable.",
                "eligibility": {"eligible": False}}, \
               {"main": first.rgb.mean(axis=2) / 255, "support": first.valid,
                "selection": np.zeros(pair.shape, dtype=bool), "uncertain": np.zeros(pair.shape, dtype=bool)}
    statistics |= {"guide_normal_shift_px": rounded(found["move_px"], 4),
                   "guide_normal_speed_mm_per_s": rounded(found["guide_speed"], 4),
                   "evaluated_standoff_pairs": len(found["candidates"]),
                   "signable_standoff_pairs": sum(1 for _, verdict in found["candidates"] if verdict["signable"])}
    report = {"guide_lines": [found["before_guide"].public(1, card.station_x),
                              found["after_guide"].public(2, card.station_x)],
              "standoff_candidates": candidate_rows(found["candidates"])}
    adopted = found["adopted"]
    if adopted is None:
        return {"statistics": statistics | {"outcome": "withheld", "slip_certified": False},
                "legend": "No symmetric window pair certifies opposed slip at this station. The candidate table "
                          "keeps each standoff's own support, edge range and normal margin visible.",
                "eligibility": {"eligible": False}} | report, \
               slip_planes(pair, found["candidates"], None)
    reads, verdict = adopted
    promises = {"station_column_px": card.station_x,
                "adopted_standoff_px": verdict["standoff_px"],
                "minimum_common_support": verdict["weaker_common_support"],
                "maximum_observed_distance_mm": verdict["observed_distance_mm"]}
    statistics |= {"outcome": "certified", "slip_certified": True,
                   "adopted_standoff_px": verdict["standoff_px"],
                   "promised_common_support": promises["minimum_common_support"],
                   "promised_observed_distance_mm": promises["maximum_observed_distance_mm"],
                   "upper_edge_tangent_lo_mm_per_s": verdict["upper_edge_tangent_lo_mm_per_s"],
                   "upper_edge_tangent_hi_mm_per_s": verdict["upper_edge_tangent_hi_mm_per_s"],
                   "lower_edge_tangent_lo_mm_per_s": verdict["lower_edge_tangent_lo_mm_per_s"],
                   "lower_edge_tangent_hi_mm_per_s": verdict["lower_edge_tangent_hi_mm_per_s"],
                   "upper_normal_margin_mm_per_s": verdict["upper_normal_margin_mm_per_s"],
                   "lower_normal_margin_mm_per_s": verdict["lower_normal_margin_mm_per_s"]}
    vectors = []
    for row in reads:
        shift = np.array([row["integer_dx_px"], row["integer_dy_px"]], dtype=float)
        vectors.append({"native_x": row["native_x"], "native_y": row["native_y"], "qualified": True,
                        "u_mm_per_s": rounded(shift[0] * pair.rate, 4),
                        "v_mm_per_s": rounded(shift[1] * pair.rate, 4),
                        "speed_mm_per_s": rounded(float(np.linalg.norm(shift)) * pair.rate, 4),
                        "side": row["side"]})
    report |= {"side_windows": [public_window(row) for row in reads], "promises": promises,
               "vectors": vectors,
               "legend": "Each side is read only from original pixels that stay on its own side of the "
                         "photographed fluorescent guide in both exposures; cells on the mark, cells crossing "
                         "it after translation and cells missing in either original do not testify. The two "
                         "reads are never merged into one cross-interface peak, and each side's normal margin "
                         "against the photographed guide movement is checked on its own, never averaged "
                         "across the sides. The ticket promises are the weaker side's common support and the "
                         "farthest evidenced pixel distance from the guide; the candidate table compares "
                         "every symmetric standoff so a nearer narrow certificate and a farther complete one "
                         "stay distinct.",
               "eligibility": {"eligible": True}}
    return {"statistics": statistics} | report, slip_planes(pair, found["candidates"], adopted)


def interface_slip_recheck(first, second, options):
    pair = Pair.read(first, second, options)
    card = SlipCard.read(options)
    ticket = options.get("prior_ticket")
    if ticket is None:
        raise InputError("Choose the saved interface slip ticket to renew.")
    promises = ticket["report"].get("promises")
    if not isinstance(promises, dict):
        raise InputError("The saved record did not certify a slip and cannot be renewed.")
    if int(promises.get("station_column_px", -1)) != card.station_x:
        raise InputError("The saved ticket belongs to a different guide station column.")
    found = evaluate(pair, card)
    statistics = pair.observations() | guide_statistics(card, found) | {
        "renewed_ticket_id": ticket["id"],
        "ticket_promised_common_support": promises["minimum_common_support"],
        "ticket_promised_observed_distance_mm": promises["maximum_observed_distance_mm"],
        "return_uses_ticket_photographs": [source["id"] for source in ticket["report"].get("captures", [])]
                                          == list(options.get("capture_ids", [])),
    }
    report = {"ticket_promises": promises}
    if not found["available"]:
        return {"statistics": statistics | {"return_outcome": "missing evidence"},
                "legend": found["reason"] + " Both exposures may show tracer, but a covered guide is missing "
                                            "evidence for the ticket; the original finding is kept.",
                "eligibility": {"eligible": False}} | report, \
               {"main": first.rgb.mean(axis=2) / 255, "support": first.valid,
                "selection": np.zeros(pair.shape, dtype=bool), "uncertain": np.zeros(pair.shape, dtype=bool)}
    statistics |= {"guide_normal_shift_px": rounded(found["move_px"], 4),
                   "guide_normal_speed_mm_per_s": rounded(found["guide_speed"], 4),
                   "evaluated_standoff_pairs": len(found["candidates"]),
                   "signable_standoff_pairs": sum(1 for _, verdict in found["candidates"] if verdict["signable"])}
    report["guide_lines"] = [found["before_guide"].public(1, card.station_x),
                             found["after_guide"].public(2, card.station_x)]
    report["standoff_candidates"] = candidate_rows(found["candidates"])
    signable = [(reads, verdict) for reads, verdict in found["candidates"] if verdict["signable"]]
    compatible = [(reads, verdict) for reads, verdict in signable
                  if verdict["observed_distance_mm"] <= promises["maximum_observed_distance_mm"] + EPSILON
                  and verdict["weaker_common_support"] >= promises["minimum_common_support"] - EPSILON]
    new_evidence = [{"standoff_px": verdict["standoff_px"],
                     "weaker_common_support": verdict["weaker_common_support"],
                     "observed_distance_mm": verdict["observed_distance_mm"],
                     "upper_edge_tangent_lo_mm_per_s": verdict["upper_edge_tangent_lo_mm_per_s"],
                     "upper_edge_tangent_hi_mm_per_s": verdict["upper_edge_tangent_hi_mm_per_s"],
                     "lower_edge_tangent_lo_mm_per_s": verdict["lower_edge_tangent_lo_mm_per_s"],
                     "lower_edge_tangent_hi_mm_per_s": verdict["lower_edge_tangent_hi_mm_per_s"]}
                    for _, verdict in signable]
    report["new_usable_evidence"] = new_evidence
    if compatible:
        reads, verdict = compatible[0]
        statistics |= {"return_outcome": "reused", "reused_standoff_px": verdict["standoff_px"],
                       "return_common_support": verdict["weaker_common_support"],
                       "return_observed_distance_mm": verdict["observed_distance_mm"]}
        report |= {"side_windows": [public_window(row) for row in reads],
                   "promise_checks": [
                       {"check": "evidenced distance within the ticket maximum",
                        "required": promises["maximum_observed_distance_mm"],
                        "observed": verdict["observed_distance_mm"], "met": True},
                       {"check": "common support at least the ticket minimum",
                        "required": promises["minimum_common_support"],
                        "observed": verdict["weaker_common_support"], "met": True},
                       {"check": "edge slip still certifiable", "required": "definite opposed signs and normal "
                                                                  "margins within limit",
                        "observed": "certifiable", "met": True}],
                   "legend": "The return reads its own photographed guide and pulse. The renewed window pair "
                             "stays within the ticket's saved distance and support promises and still certifies "
                             "the edge slip, so the ticket is reused; the original finding is kept.",
                   "eligibility": {"eligible": True}}
        return {"statistics": statistics} | report, \
               slip_planes(pair, found["candidates"], (reads, verdict))
    measured = any(verdict.get("upper_status") == "measured" and verdict.get("lower_status") == "measured"
                   for _, verdict in found["candidates"])
    outcome = "missing evidence" if signable or not measured else "confirmed change"
    statistics |= {"return_outcome": outcome}
    if outcome == "confirmed change":
        reason = "The return's own windows are measured, but no symmetric pair certifies the edge slip any " \
                 "more; the ticket's certified condition has changed."
    elif signable:
        reason = "The return still certifies the edge slip, but only outside the ticket's saved distance or " \
                 "support promises, so the ticket cannot be reused; the separately listed new evidence can " \
                 "found a new ticket."
    else:
        reason = "The return does not provide enough same-side original evidence to judge the ticket."
    report |= {"promise_checks": [], "legend": reason + " The original finding is kept.",
               "eligibility": {"eligible": outcome == "confirmed change"}}
    return {"statistics": statistics} | report, \
           slip_planes(pair, found["candidates"], None)
