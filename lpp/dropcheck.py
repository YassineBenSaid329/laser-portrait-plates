"""Will anything drop out? Every INNER loop of the DXF must lie directly in the plate (not inside another cut loop).
A loop inside another loop = a piece of metal enclosed by a cut = it falls out."""
import sys, math, numpy as np, ezdxf
from shapely.geometry import Polygon
def pts(e):
    if e.dxftype() == "LINE": return [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
    c, r = e.dxf.center, e.dxf.radius; a1, a2 = math.radians(e.dxf.start_angle), math.radians(e.dxf.end_angle)
    if a2 <= a1: a2 += 2 * math.pi
    return [(c.x + r * math.cos(a), c.y + r * math.sin(a)) for a in np.linspace(a1, a2, 24)]
for f in sys.argv[1:]:
    segs = [pts(e) for e in ezdxf.readfile(f).modelspace() if e.dxf.layer == "INNER"]
    key = lambda p: (round(p[0], 4), round(p[1], 4)); ends = {}
    for i, s in enumerate(segs):
        for p in (s[0], s[-1]): ends.setdefault(key(p), []).append(i)
    used, loops = set(), []
    for i in range(len(segs)):
        if i in used: continue
        loop = list(segs[i]); used.add(i); cur, start = key(segs[i][-1]), key(segs[i][0])
        while cur != start:
            nxt = [j for j in ends[cur] if j not in used]
            if not nxt: break
            j = nxt[0]; used.add(j); s = segs[j]
            if key(s[0]) != cur: s = s[::-1]
            loop += s[1:]; cur = key(s[-1])
        loops.append(Polygon(loop))
    nested = [(i, j) for i, a in enumerate(loops) for j, b in enumerate(loops) if i != j and b.contains(a.representative_point()) and b.area > a.area]
    print(f.split("/")[-1], "cut loops:", len(loops), "| loose pieces that would DROP:", len(nested),
          [f"{loops[i].area:.1f} mm2 at ({loops[i].centroid.x:.0f},{loops[i].centroid.y:.0f})" for i, _ in nested])
