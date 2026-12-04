import sys
sys.path.insert(0,"/opt/pointwise-env/site-packages"); sys.path.insert(0,"/workspace")
from pulseflow import aperture as ap

# --- both duties signable from one common evidence set ---
T_W = 14*0.125
def strip(v):
    if v is None:
        return {"qualified":False,"signed_flux_mm2_per_s":None}
    return {"qualified":True,"signed_flux_mm2_per_s":v*T_W}
# fully measured target, all positive small -> net strictly positive, return 0
target=[strip(3.0) for _ in range(6)]
lo,hi=ap._sum_interval(target,T_W,22.0)
rl,ru,n=ap._return_bounds(target,T_W)
print("all-positive: net interval",(round(lo,3),round(hi,3)),"return upper",round(ru,3),
      "-> direction",("positive" if lo>0 else "neg" if hi<0 else "indet"),
      "| return ok",ru<=62,"| BOTH",lo>0 and ru<=62)

# --- conflict: strip interval vs disjoint balance interval ---
strip_lo,strip_hi=10.0,20.0
box_lo,box_hi=-30.0,-20.0
net_lo=max(strip_lo,box_lo); net_hi=min(strip_hi,box_hi)
print("disjoint intervals -> overlap empty:", net_lo>net_hi, "(conflict must be listed)")

# --- return upper math with mixed measured/hidden strips (E14-like) ---
target=[strip(None)]+[strip(v) for v in (5.022,10.035,-9.919,0.045,0.002)]
rl,ru,n=ap._return_bounds(target,T_W)
print("E14-like: measured return",round(rl,3),"upper",round(ru,3),"hidden",n,"| signable",ru<=62)

# --- port completeness gate ---
complete=[{"qualified":True}]*7
partial=[{"qualified":True}]*6+[{"qualified":False}]
print("balance allowed only when all three ports complete:",
      ap._balance_interval(([strip(1)]*6,[strip(0.1)]*6,[strip(0.1)]*6)) is not None,
      ap._balance_interval(([strip(1)]*6,partial,[strip(0.1)]*7)) is None)
