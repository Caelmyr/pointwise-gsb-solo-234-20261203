#!/usr/bin/env python3
"""Decode all seeded PulseFlow return captures with PulseFlow's own readers.

Reads only the task input directory passed as argv[1]; writes a JSON summary
to argv[2].  Run with `python3 -I`; this script adds the packaged site dir.
"""
import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")

import json
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from pulseflow.frame import Frame, Scene, from_upload
from pulseflow.timing import read_clock, gauge

INPUT = Path(sys.argv[1])
OUT = Path(sys.argv[2])

RULER = {"ruler_width_mm": 23.75, "ruler_height_mm": 14.75}
PARAMS = {
    "captured_at": "2026-12-02T00:00:00+00:00",
    "instrument": "seeded program return",
    "orientation": "upright",
    "light_mode": "transmitted",
    "specimen_kind": "flow-channel",
    "specimen_part": "first",
    "mm_per_pixel": 0.125,
    "notes": "vortex-route-inputs seeded return",
}


def load_pair_files(stem):
    photo = (INPUT / f"{stem}.png").read_bytes()
    mask_path = INPUT / f"{stem}-support.png"
    mask = mask_path.read_bytes() if mask_path.exists() else None
    params = dict(PARAMS)
    params["name"] = stem
    frame = from_upload(BytesIO(photo), params,
                        support_upload=BytesIO(mask) if mask else None,
                        source_name=f"{stem}.png",
                        support_name=f"{stem}-support.png" if mask else None,
                        synthetic=True)
    return frame


def mask_gap_info(frame, mask_bytes=None):
    valid = frame.valid
    h, w = valid.shape
    bad = ~valid
    ys, xs = np.where(bad)
    info = {"shape": [h, w], "unsupported_pixels": int(bad.sum())}
    if len(xs):
        info["bbox_x"] = [int(xs.min()), int(xs.max())]
        info["bbox_y"] = [int(ys.min()), int(ys.max())]
        # column and row coverage of the gap
        col_counts = np.bincount(xs, minlength=w)
        row_counts = np.bincount(ys, minlength=h)
        info["gap_columns_with_bad"] = [int(i) for i in np.where(col_counts > 0)[0]]
        info["gap_rows_with_bad"] = [int(i) for i in np.where(row_counts > 0)[0]]
        info["max_col_bad_count"] = int(col_counts.max())
        info["max_row_bad_count"] = int(row_counts.max())
    if mask_bytes is not None:
        im = Image.open(BytesIO(mask_bytes)).convert("L")
        m = np.asarray(im)
        info["mask_mode_original"] = Image.open(BytesIO(mask_bytes)).mode
        info["mask_min"] = int(m.min())
        info["mask_max"] = int(m.max())
        dark = m < 128
        dy, dx = np.where(dark)
        if len(dx):
            info["mask_dark_bbox_x"] = [int(dx.min()), int(dx.max())]
            info["mask_dark_bbox_y"] = [int(dy.min()), int(dy.max())]
            cc = np.bincount(dx, minlength=m.shape[1])
            info["mask_dark_columns"] = [int(i) for i in np.where(cc > 0)[0]]
            info["mask_dark_col_counts"] = {int(i): int(cc[i]) for i in np.where(cc > 0)[0]}
    return info


def describe(stem):
    mask_path = INPUT / f"{stem}-support.png"
    mask_bytes = mask_path.read_bytes() if mask_path.exists() else None
    frame = load_pair_files(stem)
    clock = read_clock(frame)
    g = gauge(frame, RULER)
    return {
        "stem": stem,
        "image_shape": [int(frame.rgb.shape[0]), int(frame.rgb.shape[1])],
        "clock": clock.public(),
        "clock_cells": [{"index": c["index"], "x": c["native_x"], "y": c["native_y"], "bit": c["bit"]}
                        for c in clock.cells],
        "gauge": {
            "mm_per_px_median": g.mm_per_px,
            "horizontal_spans_px": list(g.horizontal_spans),
            "vertical_spans_px": list(g.vertical_spans),
            "points": [[float(x), float(y)] for x, y in g.points],
            "skew_error": g.skew_error,
        },
        "support": mask_gap_info(frame, mask_bytes),
        "sha256_photo": __import__("hashlib").sha256((INPUT / f"{stem}.png").read_bytes()).hexdigest(),
        "sha256_mask": __import__("hashlib").sha256(mask_bytes).hexdigest() if mask_bytes else None,
    }


def main():
    stems = ["repeat-A", "repeat-B", "shear-A", "shear-B", "vortex-thin-loss-B"]
    result = {"inputs_dir": str(INPUT), "captures": []}
    for stem in stems:
        try:
            result["captures"].append(describe(stem))
            print(f"[ok] {stem}")
        except Exception as exc:  # noqa: BLE001
            result["captures"].append({"stem": stem, "error": f"{type(exc).__name__}: {exc}"})
            print(f"[ERR] {stem}: {type(exc).__name__}: {exc}")

    # Built-in Clocked vortex frames produced by PulseFlow's own demo generator.
    from pulseflow.demo import survey_frames
    for frame in survey_frames():
        name = frame.metadata.name
        if name.startswith("Clocked vortex"):
            clock = read_clock(frame)
            g = gauge(frame, RULER)
            result["captures"].append({
                "stem": "builtin-" + name.replace(" · ", "-").replace(" ", "-"),
                "image_shape": [int(frame.rgb.shape[0]), int(frame.rgb.shape[1])],
                "clock": clock.public(),
                "gauge": {"mm_per_px_median": g.mm_per_px,
                          "horizontal_spans_px": list(g.horizontal_spans),
                          "vertical_spans_px": list(g.vertical_spans),
                          "points": [[float(x), float(y)] for x, y in g.points]},
                "support": mask_gap_info(frame),
                "builtin_name": name,
            })
            print(f"[ok] builtin {name}")

    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
