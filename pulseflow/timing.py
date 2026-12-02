"""Read the photographed calibration and double-pulse clock from detector originals."""

from dataclasses import dataclass
from math import hypot

import numpy as np

from .values import InputError, value_range


TAGS = ((227, 63, 64), (63, 205, 131), (58, 123, 232), (217, 177, 44))
SYNC = (71, 219, 220)
CLOCK_LOW = (34, 57, 86)
CLOCK_HIGH = (239, 133, 42)
CLOCK_FIELDS = (5, 9, 1)
CLOCK_CELLS = sum(CLOCK_FIELDS) + 2
QUARTER_MILLISECOND = .00025


@dataclass(frozen=True)
class Clock:
    exposure_group: int
    pulse_ticks: int
    second: bool
    cells: tuple

    @property
    def seconds(self):
        return self.pulse_ticks * QUARTER_MILLISECOND

    def public(self):
        return {"photographed_pair": self.exposure_group, "clock_ticks": self.pulse_ticks,
                "time_between_pulses_s": self.seconds, "exposure_order": 2 if self.second else 1}


@dataclass(frozen=True)
class Gauge:
    points: tuple
    mm_per_px: float
    horizontal_spans: tuple
    vertical_spans: tuple
    skew_error: float


def clock_word(pair, ticks, second):
    observed = [int(source) >> position & 1 for source, width in zip((pair, ticks, second), CLOCK_FIELDS, strict=True)
                for position in range(width)]
    return observed + [sum(observed[::2]) % 2, sum(observed[1::2]) % 2]


def mark_pixels(frame, ink):
    different = np.max(np.abs(frame.rgb.astype(np.int16) - np.asarray(ink)), axis=2)
    return np.argwhere(frame.valid & (different <= 24))


def centroid(measured, description):
    if not 11 <= len(measured) <= 270:
        raise InputError(f"The original does not show one clear {description}.")
    if np.ptp(measured, axis=0).max() > 20:
        raise InputError(f"The original shows conflicting locations for the {description}.")
    y, x = measured.mean(axis=0)
    return float(x), float(y)


def clock_endpoints(frame):
    markers = mark_pixels(frame, SYNC)
    if not 20 <= len(markers) <= 500:
        raise InputError("Read both cyan clock endpoints from the original detector.")
    middle = (markers[:, 1].min() + markers[:, 1].max()) / 2
    return (centroid(markers[markers[:, 1] < middle], "left timing stop"),
            centroid(markers[markers[:, 1] > middle], "right timing stop"))


def read_clock(frame):
    left, right = clock_endpoints(frame)
    gap = hypot(right[0] - left[0], right[1] - left[1]) / (CLOCK_CELLS + 1)
    if gap < 4:
        raise InputError("The detector does not resolve the photographed pulse marks.")
    codes = []
    recorded = []
    for index in range(1, CLOCK_CELLS + 1):
        fraction = index / (CLOCK_CELLS + 1)
        x, y = (round(a + fraction * (b - a)) for a, b in zip(left, right, strict=True))
        if not (1 <= x < frame.shape[1] - 1 and 1 <= y < frame.shape[0] - 1):
            raise InputError("One clock position lies outside the original detector.")
        area = np.s_[y-1:y+2, x-1:x+2]
        if not frame.valid[area].all():
            raise InputError(f"Clock mark {index} has missing original support.")
        signal = np.median(frame.rgb[area], axis=(0, 1))
        low, high = np.linalg.norm(np.array([CLOCK_LOW, CLOCK_HIGH]) - signal, axis=1)
        if min(low, high) > 46 or abs(low - high) < 60:
            raise InputError(f"Clock mark {index} is neither a clear rising nor falling level.")
        bit = int(high < low)
        recorded.append({"index": index, "native_x": x, "native_y": y, "bit": bit,
                         "r": int(signal[0]), "g": int(signal[1]), "b": int(signal[2])})
        codes.append(bit)
    result = []
    offset = 0
    for width in CLOCK_FIELDS:
        result.append(sum(value << index for index, value in enumerate(codes[offset:offset+width])))
        offset += width
    if clock_word(*result) != codes or result[0] < 1 or result[1] < 1:
        raise InputError("The filmed pair tag, pulse length or timing parity is inconsistent.")
    return Clock(result[0], result[1], bool(result[2]), tuple(recorded))


def gauge(frame, options):
    measured = tuple(centroid(mark_pixels(frame, colour), label)
                     for colour, label in zip(TAGS, ("upper-left red", "upper-right green",
                                                     "lower-left blue", "lower-right yellow"), strict=True))
    a, b, c, d = np.asarray(measured)
    rays = (b - a, d - c, c - a, d - b)
    horizontal, vertical = tuple(float(np.linalg.norm(v)) for v in rays[:2]), tuple(float(np.linalg.norm(v)) for v in rays[2:])
    if min((*horizontal, *vertical)) < 20:
        raise InputError("The imaged flow fixture is too small to set the physical scale.")
    if min(rays[0][0], rays[1][0], rays[2][1], rays[3][1]) <= 0:
        raise InputError("Orient the original detector with the channel marks in expected order.")
    skew = max(*(abs(v[1] / v[0]) for v in rays[:2]), *(abs(v[0] / v[1]) for v in rays[2:]))
    width = value_range(options.get("ruler_width_mm", 23.75), "Photographed fixture ruler width", 1, 1000)
    height = value_range(options.get("ruler_height_mm", 14.75), "Photographed fixture ruler height", 1, 1000)
    pitches = [width/value for value in horizontal] + [height/value for value in vertical]
    central = float(np.median(pitches))
    mismatch = max(abs(value-central)/central for value in pitches)
    if skew > .06 or mismatch > .045:
        raise InputError("The four physical ruler spans disagree with a straight, common image scale.")
    return Gauge(measured, central, horizontal, vertical, float(max(skew, mismatch)))


def marker_plane(frame, points):
    marks = np.zeros(frame.shape, dtype=bool)
    for x, y in points:
        yy, xx = round(y), round(x)
        marks[max(0,yy-2):yy+3,max(0,xx-2):xx+3]=True
    return {"main": frame.rgb.mean(axis=2)/255, "support": frame.valid, "selection": marks}


def camera_gauge(frame, options):
    read = gauge(frame, options)
    data = {"mm_per_native_pixel": read.mm_per_px, "perspective_disagreement": read.skew_error,
            "upper_span_px": read.horizontal_spans[0], "lower_span_px": read.horizontal_spans[1],
            "left_span_px": read.vertical_spans[0], "right_span_px": read.vertical_spans[1]}
    return {"statistics": data,
            "fixture_points": [{"name":name, "source_x":x, "source_y":y}
                               for name, (x,y) in zip(("upper left", "upper right", "lower left", "lower right"),read.points,strict=True)],
            "legend":"The four independent measured edges must fit one native pixel pitch on the single calibrated channel plane."}, marker_plane(frame,read.points)


def timing_card(frame, options):
    stamp = read_clock(frame)
    return {"statistics":stamp.public(), "source_clock_marks":list(stamp.cells),
            "legend":"The original photographed tag and parity determine exposure order and the measured pulse interval."}, marker_plane(frame, [(row["native_x"],row["native_y"]) for row in stamp.cells])
