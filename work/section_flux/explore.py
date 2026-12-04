import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
from PIL import Image
import numpy as np
from pathlib import Path

root = Path(sys.argv[1])
for cid in ['W13','E14','W16','E17','W18','E19','W21']:
    a = np.asarray(Image.open(root/f"{cid}-A-support.png")) >= 128
    invalid = ~a
    print(cid, 'invalid px total:', int(invalid.sum()))
    sub = invalid[36:120,:]
    cols = np.where(sub.any(axis=0))[0]
    if len(cols):
        runs=[]
        start=cols[0]; prev=cols[0]
        for c in cols[1:]:
            if c==prev+1: prev=c
            else: runs.append((start,prev)); start=c; prev=c
        runs.append((start,prev))
        for (c0,c1) in runs:
            rr=np.where(sub[:,c0:c1+1].any(axis=1))[0]
            print('   cols',c0,'-',c1,'(w=%d)'%(c1-c0+1),'rows:',rr.min()+36,'-',rr.max()+36)
    out = invalid.copy(); out[36:120,:]=False
    ys,xs=np.where(out)
    if len(xs): print('   outside frame invalid bbox: x',xs.min(),xs.max(),'y',ys.min(),ys.max(),'count',len(xs))
