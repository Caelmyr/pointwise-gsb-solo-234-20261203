import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
from PIL import Image
import numpy as np
from pathlib import Path
ROOT = Path("/workspace/data/section-flux-inputs")
R = 5

def frac(valid, x, y):
    win = valid[y-R:y+R+1, x-R:x+R+1]
    return win.mean()

for cid, stations in [("W13", (135,86)), ("E14", (135,86)), ("W21", (135,86))]:
    valid = np.asarray(Image.open(ROOT/f"{cid}-A-support.png")) >= 128
    print("="*80)
    print(cid)
    for x in stations:
        print(f" x={x} A-window valid fractions (need >=0.83):")
        for y in [42,56,70,84,98,112]:
            print(f"   y={y:3d}: {frac(valid,x,y):.4f}")
    print(" top y=36 / bottom y=120, x in 89..131:")
    for y in (36,120):
        print("  y=",y, [f"x{x}:{frac(valid,x,y):.3f}" for x in [89,96,103,110,117,124,131]])
# extent of right-plate opening for W13
valid = np.asarray(Image.open(ROOT/"W13-A-support.png")) >= 128
col135 = valid[:,135]
rows_open = np.where(col135)[0]
print("W13 col135 valid rows:", rows_open.min(), "-", rows_open.max(), "count", len(rows_open))
# contiguous valid runs
d = np.diff(rows_open)
splits = np.where(d>1)[0]
print("runs:", [(rows_open[0], rows_open[splits[0]])] + [(rows_open[s+1], rows_open[min(s2+1,len(rows_open)-1)]) for s,s2 in zip(splits, list(splits[1:])+[len(rows_open)-1])])
