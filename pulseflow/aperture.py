"""Forensic aperture tickets for observed signed plane flux.

A teaching flume guard covers part of the handover section. Each trigger may
slide one optical window of fixed native width; the first exposure keeps the
window's own cover mask and the channel carries one permanent obstruction.

This module turns one actual window placement (the mask of the first original
photograph) into an evidence ticket that can sign, from original-linked native
displacements, one or both shift duties:

* section direction, only when the whole-section signed net range lies
  strictly on one side of zero, using the calibrated box balance when the same
  original pair reads every left, top and bottom port strip;
* return-flow allowance, only when the upper bound on the summed negative
  contributions does not exceed the certified limit.

Unsupported strips keep an explicit velocity interval instead of an
interpolated guess. Strips from different triggers are never combined.
"""

import numpy as np

from .field import Analysis, Pair, detector_arrays, placed_plane, vector_at
from .values import InputError, integer, value_range

# Native geometry of the teaching aperture card.
APERTURE_WIDTH = 57
TARGET_COLUMN = 135
LEFT_COLUMN = 86
TOP_ROW = 36
BOTTOM_ROW = 120
TARGET_BAND_PX = 14
PORT_BAND_PX = 7
PORT_FIRST_COLUMN = 86
PORT_LAST_COLUMN_EXCLUSIVE = 135
HIDDEN_SPEED_LIMIT = 22.0          # mm/s for an unsupported target strip
BALANCE_RESIDUAL = 4.0             # mm^2/s certified box residual
RETURN_FLOW_LIMIT = 62.0           # mm^2/s


class ApertureLayout:
    """Native placement of the single optical window of one trigger."""

    def __init__(self, options, shape):
        width = integer(options.get("aperture_width_px", APERTURE_WIDTH), "Optical window width", 8, shape[1])
        if width != APERTURE_WIDTH:
            raise InputError(f"The slide exposes one fixed window of {APERTURE_WIDTH} native columns.")
        if options.get("aperture_left_px") is None:
            raise InputError("State the optical window first native column (aperture_left_px) from the workbench card.")
        left = integer(options.get("aperture_left_px"), "Optical window first native column", 0, shape[1] - width)
        self.width = width
        self.left = left
        self.right_exclusive = left + width
        self.top = TOP_ROW
        self.bottom = BOTTOM_ROW

    def contains(self, x, y):
        return self.left <= x < self.right_exclusive and self.top <= y <= self.bottom

    def payload(self):
        return {
            "aperture_left_px": self.left,
            "aperture_right_exclusive_px": self.right_exclusive,
            "aperture_width_px": self.width,
            "first_row_px": self.top,
            "last_row_exclusive_px": self.bottom,
        }


def target_rows():
    # Native 14-px band centres, matching the workbench section_stations convention.
    count = (BOTTOM_ROW - TOP_ROW) // TARGET_BAND_PX
    return [(TOP_ROW + index * TARGET_BAND_PX + TOP_ROW + (index + 1) * TARGET_BAND_PX - 1) // 2
            for index in range(count)]


def port_columns():
    count = (PORT_LAST_COLUMN_EXCLUSIVE - PORT_FIRST_COLUMN) // PORT_BAND_PX
    return [(PORT_FIRST_COLUMN + index * PORT_BAND_PX
             + PORT_FIRST_COLUMN + (index + 1) * PORT_BAND_PX - 1) // 2
            for index in range(count)]


def _strip_record(reading, component, width_mm, band, role):
    base = {
        "role": role,
        "band": band,
        "native_x": reading["native_x"],
        "native_y": reading["native_y"],
        "qualified": reading["qualified"],
        "status": reading["status"],
        "best_common_support": reading.get("best_common_support"),
        "strip_width_mm": width_mm,
    }
    if reading["qualified"]:
        velocity = reading[component]
        base["velocity_mm_per_s"] = round(velocity, 5)
        base["signed_flux_mm2_per_s"] = round(velocity * width_mm, 5)
        base["velocity_interval_mm_per_s"] = [round(velocity, 5), round(velocity, 5)]
    else:
        base["velocity_mm_per_s"] = None
        base["signed_flux_mm2_per_s"] = None
        if role == "target":
            base["velocity_interval_mm_per_s"] = [-HIDDEN_SPEED_LIMIT, HIDDEN_SPEED_LIMIT]
        else:
            base["velocity_interval_mm_per_s"] = None
    return base


def _out_of_window_record(x, y, width_mm, band, role):
    """A physical station the adopted window cannot expose is never guessed."""
    return {
        "role": role,
        "band": band,
        "native_x": x,
        "native_y": y,
        "qualified": False,
        "status": "outside adopted optical window",
        "best_common_support": None,
        "strip_width_mm": width_mm,
        "velocity_mm_per_s": None,
        "signed_flux_mm2_per_s": None,
        "velocity_interval_mm_per_s": [-HIDDEN_SPEED_LIMIT, HIDDEN_SPEED_LIMIT] if role == "target" else None,
    }


def _collect(pair, arrays, settings, layout, positions, component, width_mm, role):
    rows = []
    for band, (x, y) in enumerate(positions, start=1):
        if layout.contains(x, y):
            rows.append(_strip_record(vector_at(pair, arrays, x, y, settings),
                                      component, width_mm, band, role))
        else:
            rows.append(_out_of_window_record(x, y, width_mm, band, role))
    return rows


def _measured(rows):
    return [row for row in rows if row["qualified"]]


def _missing(rows):
    return [row for row in rows if not row["qualified"]]


def _sum_interval(rows, width_mm, hidden_limit):
    """Joint feasible signed-flux interval of one strip collection."""
    lower = upper = 0.0
    for row in rows:
        if row["qualified"]:
            flux = row["signed_flux_mm2_per_s"]
            lower += flux
            upper += flux
        else:
            lower -= hidden_limit * width_mm
            upper += hidden_limit * width_mm
    return lower, upper


def _balance_interval(port_groups):
    """left(rightward) + top(down) - bottom(down), or None if a port is partial."""
    left_rows, top_rows, bottom_rows = port_groups
    if any(_missing(group) for group in port_groups):
        return None
    left_flux = sum(row["signed_flux_mm2_per_s"] for row in left_rows)
    top_flux = sum(row["signed_flux_mm2_per_s"] for row in top_rows)
    bottom_flux = sum(row["signed_flux_mm2_per_s"] for row in bottom_rows)
    balance = left_flux + top_flux - bottom_flux
    return {
        "left_rightward_flux_mm2_per_s": round(left_flux, 5),
        "top_downward_flux_mm2_per_s": round(top_flux, 5),
        "bottom_downward_flux_mm2_per_s": round(bottom_flux, 5),
        "box_balance_mm2_per_s": round(balance, 5),
        "certified_residual_mm2_per_s": BALANCE_RESIDUAL,
        "net_target_interval_mm2_per_s": [round(balance - BALANCE_RESIDUAL, 5),
                                         round(balance + BALANCE_RESIDUAL, 5)],
        "all_ports_complete": True,
    }


def _return_bounds(target_rows, width_mm):
    """Return-flow is the sum of the absolute values of negative terms."""
    measured_negative = sum(-row["signed_flux_mm2_per_s"]
                            for row in target_rows
                            if row["qualified"] and row["signed_flux_mm2_per_s"] < 0)
    hidden_count = len(_missing(target_rows))
    return measured_negative, measured_negative + hidden_count * HIDDEN_SPEED_LIMIT * width_mm, hidden_count


def _side_flow(top_rows, bottom_rows, threshold=0.5):
    """Actual lateral/out-of-plane motion leaves a non-negligible port normal."""
    active = []
    for role, rows in (("top", top_rows), ("bottom", bottom_rows)):
        for row in _measured(rows):
            if abs(row["signed_flux_mm2_per_s"]) >= threshold:
                active.append({"port": role, "band": row["band"],
                               "normal_flux_mm2_per_s": row["signed_flux_mm2_per_s"]})
    return active


def aperture_ticket(first, second, options):
    pair = Pair.read(first, second, options)
    settings = Analysis.read(options)
    layout = ApertureLayout(options, pair.shape)
    arrays = detector_arrays(pair)
    mm = pair.fixture.mm_per_px
    target_width = TARGET_BAND_PX * mm
    port_width = PORT_BAND_PX * mm

    target_positions = [(TARGET_COLUMN, y) for y in target_rows()]
    left_positions = [(LEFT_COLUMN, y) for y in target_rows()]
    top_positions = [(x, TOP_ROW) for x in port_columns()]
    bottom_positions = [(x, BOTTOM_ROW) for x in port_columns()]

    target = _collect(pair, arrays, settings, layout, target_positions, "u_mm_per_s", target_width, "target")
    left = _collect(pair, arrays, settings, layout, left_positions, "u_mm_per_s", target_width, "left")
    top = _collect(pair, arrays, settings, layout, top_positions, "v_mm_per_s", port_width, "top")
    bottom = _collect(pair, arrays, settings, layout, bottom_positions, "v_mm_per_s", port_width, "bottom")

    strip_lower, strip_upper = _sum_interval(target, target_width, HIDDEN_SPEED_LIMIT)
    balance = _balance_interval((left, top, bottom))
    conflicts = []
    net_lower, net_upper = strip_lower, strip_upper
    if balance is not None:
        box_lower, box_upper = balance["net_target_interval_mm2_per_s"]
        net_lower = max(strip_lower, box_lower)
        net_upper = min(strip_upper, box_upper)
        if net_lower > net_upper:
            conflicts.append({
                "kind": "balance_vs_strip_interval",
                "strip_interval_mm2_per_s": [round(strip_lower, 5), round(strip_upper, 5)],
                "balance_interval_mm2_per_s": [box_lower, box_upper],
                "note": "The calibrated box balance and the common feasible strip values do not overlap.",
            })
    else:
        missing_ports = []
        for role, rows in (("left", left), ("top", top), ("bottom", bottom)):
            for row in _missing(rows):
                missing_ports.append({"port": role, "band": row["band"], "status": row["status"]})
        balance = {"all_ports_complete": False, "missing_port_bands": missing_ports}

    return_lower, return_upper, hidden_count = _return_bounds(target, target_width)

    direction = ("positive" if net_lower > 0 else "negative" if net_upper < 0 else "indeterminate")
    direction_signable = direction in ("positive", "negative") and not conflicts
    return_signable = return_upper <= RETURN_FLOW_LIMIT and not conflicts
    signed_purposes = []
    if direction_signable:
        signed_purposes.append("section_direction")
    if return_signable:
        signed_purposes.append("return_flow_limit")

    deficits = []
    if "section_direction" not in signed_purposes:
        if conflicts:
            deficits.append("section_direction: conflicting balance and strip evidence is listed separately.")
        elif balance["all_ports_complete"]:
            deficits.append("section_direction: hidden target strips still span zero even after the box balance.")
        else:
            deficits.append(
                "section_direction: read all left, top and bottom port bands on one original pair to apply the box balance."
            )
    if "return_flow_limit" not in signed_purposes:
        deficits.append(
            f"return_flow_limit: return upper bound {return_upper:.3f} mm^2/s exceeds {RETURN_FLOW_LIMIT:.1f}; "
            f"{hidden_count} target strip(s) need an observed negative-velocity bound."
        )

    lateral = _side_flow(top, bottom)
    ticket = {
        "layout": layout.payload(),
        "original_evidence": {
            "first_original_name": first.metadata.original_name,
            "first_support_name": first.metadata.support_name,
            "first_original_sha256": first.metadata.original_sha256,
            "first_support_sha256": first.metadata.support_sha256,
            "second_original_name": second.metadata.original_name,
            "second_original_sha256": second.metadata.original_sha256,
            "photographed_pair": pair.pair_id,
            "measured_interval_s": pair.interval,
            "mm_per_native_pixel": pair.fixture.mm_per_px,
        },
        "window_settings": {
            "window_radius_px": settings.radius,
            "maximum_shift_px": settings.search,
            "minimum_support": settings.minimum_support,
        },
        "target_section": {
            "native_column": TARGET_COLUMN,
            "first_row_px": TOP_ROW,
            "last_row_exclusive_px": BOTTOM_ROW,
            "band_height_px": TARGET_BAND_PX,
            "strip_width_mm": round(target_width, 5),
            "hidden_speed_limits_mm_per_s": [-HIDDEN_SPEED_LIMIT, HIDDEN_SPEED_LIMIT],
            "strips": target,
            "observed_strip_count": len(_measured(target)),
            "unsupported_strip_count": hidden_count,
            "strip_sum_interval_mm2_per_s": [round(strip_lower, 5), round(strip_upper, 5)],
        },
        "ports": {
            "left_native_column": LEFT_COLUMN,
            "top_native_row": TOP_ROW,
            "bottom_native_row": BOTTOM_ROW,
            "port_band_width_px": PORT_BAND_PX,
            "port_strip_width_mm": round(port_width, 5),
            "left_strips": left,
            "top_strips": top,
            "bottom_strips": bottom,
            "balance": balance,
        },
        "findings": {
            "net_target_interval_mm2_per_s": [round(net_lower, 5), round(net_upper, 5)],
            "return_flow_interval_mm2_per_s": [round(return_lower, 5), round(return_upper, 5)],
            "return_flow_limit_mm2_per_s": RETURN_FLOW_LIMIT,
            "direction": direction,
            "signed_purposes": signed_purposes,
            "actual_side_flow_bands": lateral,
            "conflicting_evidence": conflicts,
            "deficits_for_next_shift": deficits,
        },
    }
    ticket["findings"]["reopen_receipt"] = reopen_receipt(ticket["findings"], options)

    all_rows = target + left + top + bottom
    arrays_out = placed_plane(
        pair.shape, all_rows, "signed_flux_mm2_per_s",
        chosen=lambda row: not row["qualified"],
    )
    # placed_plane reports the chosen (unsupported) stations on "selection";
    # keep them on "uncertain" and reserve "selection" for the adopted window.
    arrays_out["uncertain"] = arrays_out.pop("selection")
    selection = np.zeros(pair.shape, dtype=bool)
    selection[layout.top, layout.left:layout.right_exclusive] = True
    selection[layout.bottom, layout.left:layout.right_exclusive] = True
    selection[layout.top:layout.bottom + 1, layout.left] = True
    selection[layout.top:layout.bottom + 1, layout.right_exclusive - 1] = True
    arrays_out["selection"] = selection
    return ticket, arrays_out


def reopen_receipt(prior_findings, options):
    """Check a later double-pulse original against the already signed duty."""
    prior_direction = options.get("prior_commitment_direction")
    prior_limit = options.get("prior_return_commitment_mm2_per_s")
    net_lower, net_upper = prior_findings["net_target_interval_mm2_per_s"]
    receipt = {"reopened_against": [], "verdict": "no prior commitment supplied"}
    checks = []
    if prior_direction in ("positive", "negative"):
        if prior_direction == "positive":
            verdict = "holds" if net_lower > 0 else "fails" if net_upper < 0 else "pending"
        else:
            verdict = "holds" if net_upper < 0 else "fails" if net_lower > 0 else "pending"
        checks.append({"commitment": "section_direction", "signed_direction": prior_direction,
                       "current_net_interval_mm2_per_s": [net_lower, net_upper], "verdict": verdict})
    if prior_limit is not None:
        limit = value_range(prior_limit, "Prior return commitment", 0, 100000)
        upper = prior_findings["return_flow_interval_mm2_per_s"][1]
        verdict = "holds" if upper <= limit else "fails" if prior_findings["return_flow_interval_mm2_per_s"][0] > limit else "pending"
        checks.append({"commitment": "return_flow_limit", "signed_limit_mm2_per_s": limit,
                       "current_return_interval_mm2_per_s": prior_findings["return_flow_interval_mm2_per_s"],
                       "verdict": verdict})
    if checks:
        receipt = {"reopened_against": checks,
                   "verdict": "holds" if all(item["verdict"] == "holds" for item in checks) else
                              "fails" if any(item["verdict"] == "fails" for item in checks) else "pending"}
    return receipt
