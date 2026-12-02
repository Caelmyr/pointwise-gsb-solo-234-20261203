#!/usr/bin/env python3
"""Step 1: measure the fixed 10x7 station grid on every seeded evidence pair
using PulseFlow's own Pair/Analysis/measure_grid, and dump qualification maps."""
import json
import sys
import time
from math import hypot

sys.path.insert(0, "/workspace/route_work")
from pfcommon import OUT_DIR, TOOL_OPTIONS, evidence_pairs, grid_coordinates  # noqa: E402

from pulseflow.field import Pair, Analysis, measure_grid  # noqa: E402


def main():
    xs, ys = grid_coordinates()
    print("grid xs:", xs)
    print("grid ys:", ys)
    pairs = evidence_pairs()
    bundle = {"xs": xs, "ys": ys, "pairs": {}}
    for key, spec in pairs.items():
        t0 = time.time()
        pair = Pair.read(spec["first"], spec["second"], TOOL_OPTIONS)
        settings = Analysis.read(TOOL_OPTIONS)
        bounds, gxs, gys, rows = measure_grid(pair, TOOL_OPTIONS, settings)
        assert gxs == xs and gys == ys, (gxs, gys)
        station_map = {}
        for row in rows:
            k = f"{row['grid_row']},{row['grid_column']}"
            station_map[k] = {
                "x": row["native_x"], "y": row["native_y"],
                "qualified": bool(row["qualified"]), "status": row["status"],
                "dx_px": row.get("dx_px"), "dy_px": row.get("dy_px"),
                "integer_dx_px": row.get("integer_dx_px"),
                "integer_dy_px": row.get("integer_dy_px"),
                "u_mm_per_s": row.get("u_mm_per_s"),
                "v_mm_per_s": row.get("v_mm_per_s"),
                "speed_mm_per_s": row.get("speed_mm_per_s"),
                "correlation": row.get("correlation"),
                "peak_gap": row.get("peak_gap"),
                "best_common_support": row.get("best_common_support"),
            }
        q = [[station_map[f"{j},{i}"]["qualified"] for i in range(len(xs))] for j in range(len(ys))]
        print(f"\n=== {key}: {spec['kind']}")
        print(f"clock pair={pair.pair_id} interval={pair.interval}s rate={pair.rate:.5f} mm/s per px "
              f"scale={pair.fixture.mm_per_px} measured in {time.time()-t0:.1f}s")
        print("qualification map (rows y=%s top->bottom; cols x=%s):" % (ys, xs))
        for j, y in enumerate(ys):
            line = "".join("Q" if q[j][i] else "." for i in range(len(xs)))
            print(f"  y={y:3d} {line}")
        bad = [(station_map[f'{j},{i}']['x'], station_map[f'{j},{i}']['y'],
                station_map[f'{j},{i}']['status'])
               for j in range(len(ys)) for i in range(len(xs)) if not q[j][i]]
        print("unqualified:", bad)
        speeds = [station_map[f"{j},{i}"]["speed_mm_per_s"] or 0
                  for j in range(len(ys)) for i in range(len(xs)) if q[j][i]]
        print(f"qualified {len(speeds)}/{len(rows)}; speed min={min(speeds):.3f} max={max(speeds):.3f}")
        # vector arrow map as (u,v) rounded
        for j, y in enumerate(ys):
            cells = []
            for i, x in enumerate(xs):
                s = station_map[f"{j},{i}"]
                if s["qualified"]:
                    cells.append(f"({s['u_mm_per_s']:+6.2f},{s['v_mm_per_s']:+6.2f})")
                else:
                    cells.append(f"{'--':>15}")
            print(f"  y={y:3d} " + " ".join(cells))
        bundle["pairs"][key] = {
            "kind": spec["kind"],
            "pair_id": pair.pair_id,
            "interval_s": pair.interval,
            "mm_per_px": pair.fixture.mm_per_px,
            "rate_mm_per_s_per_px": pair.rate,
            "stations": station_map,
            "unqualified": [{"x": b[0], "y": b[1], "status": b[2]} for b in bad],
        }
    out = OUT_DIR / "grid-fields.json"
    out.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nwrote", out)


if __name__ == "__main__":
    main()
