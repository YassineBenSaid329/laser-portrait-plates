"""Independent DXF check: entity types, closed chains, geometry vs mask, one-piece metal, min widths."""
import sys, json, math, numpy as np, ezdxf, cv2
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
F, NPZ = sys.argv[1], sys.argv[2]
MINW = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
MINH = float(sys.argv[4]) if len(sys.argv) > 4 else 2.0
doc = ezdxf.readfile(F); msp = doc.modelspace()
types = {}
for e in msp: types[e.dxftype()] = types.get(e.dxftype(), 0) + 1
res = {"types": types}
def pts_of(e, n_per_mm=4):
    if e.dxftype() == "LINE":
        return [tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]]
    c, r = e.dxf.center, e.dxf.radius
    a1, a2 = math.radians(e.dxf.start_angle), math.radians(e.dxf.end_angle)
    if a2 <= a1: a2 += 2 * math.pi
    k = max(2, int((a2 - a1) * r * n_per_mm))
    return [(c.x + r * math.cos(a), c.y + r * math.sin(a)) for a in np.linspace(a1, a2, k + 1)]
# chain inner entities into loops by end points
segs = [pts_of(e) for e in msp if e.dxf.layer == "INNER"]
ends = {}
def key(p): return (round(p[0], 5), round(p[1], 5))
for i, s in enumerate(segs):
    for p in (s[0], s[-1]): ends.setdefault(key(p), []).append(i)
bad_nodes = sum(1 for v in ends.values() if len(v) != 2)
res["open_or_branching_nodes"] = bad_nodes
used = set(); loops = []
for i in range(len(segs)):
    if i in used: continue
    loop = list(segs[i]); used.add(i); cur = key(segs[i][-1]); start = key(segs[i][0])
    while cur != start:
        nxt = [j for j in ends[cur] if j not in used]
        if not nxt: break
        j = nxt[0]; used.add(j); s = segs[j]
        if key(s[0]) != cur: s = s[::-1]
        loop += s[1:]; cur = key(s[-1])
    if cur == start: loop[-1] = loop[0]          # exact closure (arc endpoints differ by ~1e-9)
    loops.append((loop, cur == start))
res["loops"] = len(loops); res["all_closed"] = all(c for _, c in loops)
polys = [Polygon(l) for l, _ in loops]
res["all_valid_polygons"] = all(p.is_valid for p in polys)
# geometry vs the source mask
z = np.load(NPZ); metal = z["metal"]; pxmm = float(z["px_mm"]); D = float(z["d_mm"]); N = metal.shape[0]
HP, WP = metal.shape; HMM, WMM = HP / pxmm, WP / pxmm
FRAME = str(z["frame"]) if "frame" in z.files else "circle"
img = np.zeros((HP, WP), np.uint8)
for p in polys:
    c = np.array(p.exterior.coords); c = np.c_[c[:, 0] * pxmm, (HMM - c[:, 1]) * pxmm]
    cv2.fillPoly(img, [np.round(c * 16).astype(np.int32)], 1, shift=4)
Y, X = np.mgrid[0:HP, 0:WP]
disk = (np.hypot(X - (WP - 1) / 2, Y - (HP - 1) / 2) <= N / 2 - 1) if FRAME == "circle" else np.ones((HP, WP), bool)
holes_mask = (~metal) & disk
diff = (img.astype(bool) ^ holes_mask).sum() / pxmm ** 2
res["area_mismatch_mm2"] = round(diff, 1); res["hole_area_mm2"] = round(holes_mask.sum() / pxmm ** 2)
# one-piece metal: holes don't touch each other or the outer edge; min widths
from shapely.geometry import box
if FRAME == "circle":
    R = D / 2; outer = Point(R, R).buffer(R, 720)
else:
    outer = box(0, 0, WMM, HMM)
# outer layer must be a closed chain too
osegs = [pts_of(e) for e in msp if e.dxf.layer == "OUTER"]
oends = {}
for s_ in osegs:
    for p_ in (s_[0], s_[-1]): oends[key(p_)] = oends.get(key(p_), 0) + 1
res["outer_closed"] = all(v == 2 for v in oends.values())
dmin = min(polys[i].distance(polys[j]) for i in range(len(polys)) for j in range(i + 1, len(polys))) if len(polys) > 1 else 99
res["min_gap_between_holes_mm"] = round(dmin, 2)
res["min_gap_hole_to_edge_mm"] = round(min(outer.exterior.distance(p) for p in polys), 2)
plate = outer.difference(unary_union(polys))
res["metal_pieces"] = 1 if plate.geom_type == "Polygon" else len(plate.geoms)
thin = plate.buffer(-MINW / 2 * 0.9).buffer(MINW / 2 * 0.9)
res["thin_metal_area_mm2(<%.1fmm)" % MINW] = round(plate.area - thin.area, 1)
res["holes_narrower_than_%.1fmm" % MINH] = sum(1 for p in polys if p.buffer(-MINH / 2 * 0.9).is_empty)
print(json.dumps(res, indent=1))
