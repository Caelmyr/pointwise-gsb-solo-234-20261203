import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
from PIL import Image
import numpy as np
from pathlib import Path
root = Path(sys.argv[1])
for cid in ['W13','E14','W21']:
    valid = np.asarray(Image.open(root/f"{cid}-A-support.png")) >= 128
    # full extent of invalid in rows 40-50
    sub = ~valid[40:50,:]
    cols = np.where(sub.any(axis=0))[0]
    rows = np.where(sub.any(axis=1))[0]
    print(cid, 'bar cols', cols.min(), cols.max(), 'rows', rows.min()+40, rows.max()+40)
    # exact rows fully invalid across col 130
    for r in range(36,60):
        print(r, 'valid@130:', valid[r,130], end='; ')
    print()
