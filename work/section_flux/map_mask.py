import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
from PIL import Image
import numpy as np
from pathlib import Path
ROOT = Path("/workspace/data/section-flux-inputs")

for cid in ["W13","E14","W21"]:
    valid = np.asarray(Image.open(ROOT/f"{cid}-A-support.png")) >= 128
    print("="*70)
    print(cid)
    # ASCII map rows 30..125, cols 75..145, each char = 2 cols
    for y in range(30, 126, 2):
        line = ""
        for x in range(75, 146, 1):
            line += "." if valid[y, x] else "#"
        print(f"y{y:3d} x75->145: {line}")
