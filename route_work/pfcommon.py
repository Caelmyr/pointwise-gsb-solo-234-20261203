#!/usr/bin/env python3
"""Shared PulseFlow loading helpers for the vortex route selection work."""
import sys
from io import BytesIO
from pathlib import Path

sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")

from pulseflow.frame import from_upload  # noqa: E402
from pulseflow.demo import survey_frames  # noqa: E402

INPUT_DIR = Path("/workspace/data/vortex-route-inputs")
WORK_DIR = Path("/workspace/route_work")
OUT_DIR = WORK_DIR / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Exact fixed station map from data/vortex-route-inputs/route-card.json
CARD = {
    "left_px": 52, "right_px": 179, "top_px": 35, "bottom_px": 120,
    "grid_stride_px": 14, "loop_sampling_px": 5,
    "core": (108, 77), "outside": (144, 77),
    "circulation_tolerance_mm2_per_s": 10,
    "minimum_speed_mm_per_s": 1.0,
    "maximum_neighbour_change_exclusive_degrees": 90.0,
    "upload_mm_per_pixel": 0.125,
}

# PulseFlow loop-circulation tool defaults (operations.TOOLS["loop-circulation"])
TOOL_OPTIONS = {
    "ruler_width_mm": 23.75,
    "ruler_height_mm": 14.75,
    "window_radius_px": 9,
    "maximum_shift_px": 6,
    "minimum_support": 0.83,
    "minimum_correlation": 0.58,
    "minimum_peak_gap": 0.10,
    "minimum_pattern_contrast": 4.0,
    "grid_stride_px": CARD["grid_stride_px"],
    "left_px": CARD["left_px"],
    "right_px": CARD["right_px"],
    "top_px": CARD["top_px"],
    "bottom_px": CARD["bottom_px"],
    "loop_sampling_px": CARD["loop_sampling_px"],
}

SEED_PARAMS = {
    "captured_at": "2026-12-02T08:00:00+00:00",
    "instrument": "Seeded program return camera",
    "orientation": "upright",
    "light_mode": "transmitted",
    "specimen_kind": "flow-channel",
    "specimen_part": "first",
    "mm_per_pixel": 0.125,
    "notes": "vortex-route-inputs program return",
}


def load_seeded(stem, part="first"):
    photo = (INPUT_DIR / f"{stem}.png").read_bytes()
    mask_path = INPUT_DIR / f"{stem}-support.png"
    mask = mask_path.read_bytes() if mask_path.exists() else None
    params = dict(SEED_PARAMS)
    params["name"] = stem
    params["specimen_part"] = part
    return from_upload(
        BytesIO(photo), params,
        support_upload=BytesIO(mask) if mask else None,
        source_name=f"{stem}.png",
        support_name=f"{stem}-support.png" if mask else None,
        synthetic=True,
    )


def builtin_vortex_frames():
    frames = {f.metadata.name: f for f in survey_frames()}
    return frames["Clocked vortex · A"], frames["Clocked vortex · B"]


def evidence_pairs():
    """Return the four evidence pairs used in this task, with provenance."""
    va, vb = builtin_vortex_frames()
    rep_a = load_seeded("repeat-A", "first")
    rep_b = load_seeded("repeat-B", "second")
    sh_a = load_seeded("shear-A", "first")
    sh_b = load_seeded("shear-B", "second")
    loss_b = load_seeded("vortex-thin-loss-B", "second")
    return {
        "vortex3-builtin": {
            "first": va, "second": vb,
            "kind": "canonical Clocked vortex pair (app built-in visit 3, 100 ticks)",
            "selection_evidence": True,
        },
        "repeat7-return": {
            "first": rep_a, "second": rep_b,
            "kind": "public program return pair repeat-A/B (visit 7, 75 ticks)",
            "selection_evidence": False,
        },
        "shear8-control": {
            "first": sh_a, "second": sh_b,
            "kind": "public program return pair shear-A/B (visit 8, 100 ticks; shear control)",
            "selection_evidence": False,
        },
        "thinloss3-gap": {
            "first": va, "second": loss_b,
            "kind": "additional pair: built-in Clocked vortex A + vortex-thin-loss-B (x=130 cover strip)",
            "selection_evidence": False,
        },
    }


def grid_coordinates():
    xs = list(range(CARD["left_px"], CARD["right_px"], CARD["grid_stride_px"]))
    ys = list(range(CARD["top_px"], CARD["bottom_px"], CARD["grid_stride_px"]))
    return xs, ys
