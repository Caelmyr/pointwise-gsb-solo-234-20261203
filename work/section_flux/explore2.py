import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
from PIL import Image
import numpy as np
from pathlib import Path

root = Path(sys.argv[1])
for cid, left in [('W13',81),('E14',103),('W16',81),('E17',103),('W18',81),('E19',103),('W21',81)]:
    valid = np.asarray(Image.open(root/f"{cid}-A-support.png")) >= 128
    win = valid[36:120, left:left+57]
    colfrac = win.mean(axis=0)
    # summarize columns with any invalid pixels
    bad_cols = np.where(~win.all(axis=0))[0]
    print(cid, 'window cols', left, '-', left+56)
    if len(bad_cols):
        runs=[]; s=bad_cols[0]; p=bad_cols[0]
        for c in bad_cols[1:]:
            if c==p+1: p=c
            else: runs.append((s,p)); s=c; p=c
        runs.append((s,p))
        for c0,c1 in runs:
            block = win[:,c0:c1+1]
            rows = np.where(~block.all(axis=1))[0]
            print('   invalid inside window: native cols', left+c0,'-',left+c1, 'rows', rows.min()+36,'-',rows.max()+36,
                  'fully-invalid-cols:', int((~block.all(axis=0)).sum()))
    else:
        print('   fully open')
