import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
from PIL import Image
import numpy as np
from pathlib import Path
ROOT = Path("/workspace/data/section-flux-inputs")

for cid in ['W13','E14','W16','E17','W18','E19','W21']:
    valid = np.asarray(Image.open(ROOT/f"{cid}-A-support.png")) >= 128
    sub = valid[36:120, :]
    # opening inside the right plate zone x>=122: rows where x 122..193 all valid
    right = sub[:, 122:194]
    rows_open = np.where(right.all(axis=1))[0] + 36
    # for each row, invalid column runs
    print(cid)
    if len(rows_open):
        print("  rows where cols122-193 ALL valid:", rows_open.min(), "-", rows_open.max())
    # check E: any valid in 160-193
    print("  any valid in x160-193 rows36-119:", bool(sub[:,160:194].any()))
    # distinct invalid row patterns
    patterns = {}
    for y in range(36,120):
        bad = tuple(np.where(~valid[y,:])[0].tolist())
        # compress to runs
        runs=[]
        if bad:
            s=bad[0]; p=bad[0]
            for c in bad[1:]:
                if c==p+1: p=c
                else: runs.append((s,p)); s=c; p=c
            runs.append((s,p))
        key=tuple(runs)
        patterns.setdefault(key, []).append(y)
    for runs, rows in patterns.items():
        print("   rows", rows[0], "-", rows[-1], f"({len(rows)} rows)", "invalid runs:", runs)
