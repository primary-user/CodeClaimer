import numpy as np, potrace
from PIL import Image
im = Image.open('assets/codeclaimer_icon.jpg').convert('RGB')
g = np.array(im)[:, :, 1].astype(float)
bm = potrace.Bitmap(g >= 121)   # navy pixels
plist = bm.trace(turdsize=20, alphamax=1.0, opticurve=True, opttolerance=0.3)
def f(v): return f"{v:.1f}".rstrip('0').rstrip('.')
d = []
for curve in plist:
    s = curve.start_point
    d.append(f"M{f(s.x)} {f(s.y)}")
    for seg in curve.segments:
        if seg.is_corner:
            d.append(f"L{f(seg.c.x)} {f(seg.c.y)}L{f(seg.end_point.x)} {f(seg.end_point.y)}")
        else:
            d.append(f"C{f(seg.c1.x)} {f(seg.c1.y)} {f(seg.c2.x)} {f(seg.c2.y)} {f(seg.end_point.x)} {f(seg.end_point.y)}")
    d.append("Z")
open('tools/topgg/claw.d', 'w').write("".join(d))
print(len("".join(d)))
