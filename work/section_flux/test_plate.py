import sys
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
sys.path.insert(0, "/workspace/work/section_flux")
from pulseflow.flow import section_flux
from pulseflow.vector_plate import velocity_plate
from pulseflow.render import result_image, LAYERS
from load_cases import load_case
opts = {"ruler_width_mm":23.75,"ruler_height_mm":14.75,"window_radius_px":5,
        "maximum_shift_px":6,"minimum_support":0.83,"aperture_left_px":81,"aperture_width_px":57}
frames = load_case("W13")
report, arrays = section_flux(frames["A"], frames["B"], opts)
# render every boolean layer
for layer in ("selection","uncertain","support"):
    img, used = result_image(arrays, {}, layer)
    print("layer", layer, "rendered", img.size)
# main numeric
img, used = result_image(arrays, {}, None)
print("main rendered", img.size)
# velocity plate should raise clean InputError rather than crash oddly
try:
    png = velocity_plate(frames["A"], report)
    print("velocity_plate produced", len(png), "bytes")
except Exception as exc:
    print("velocity_plate ->", type(exc).__name__, exc)
