"""Machine-side stats of a LINE/ARC DXF: entity count, short entities, sharp corners (edge-control triggers), cut length."""
import sys, math, json, numpy as np, ezdxf
def info(e):
    if e.dxftype() == "LINE":
        a, b = np.array((e.dxf.start.x, e.dxf.start.y)), np.array((e.dxf.end.x, e.dxf.end.y)); d = b - a
        return a, b, d, d, float(np.hypot(*d))
    c, r = np.array((e.dxf.center.x, e.dxf.center.y)), e.dxf.radius
    a1, a2 = math.radians(e.dxf.start_angle), math.radians(e.dxf.end_angle)
    if a2 <= a1: a2 += 2 * math.pi
    p1 = c + r * np.array([math.cos(a1), math.sin(a1)]); p2 = c + r * np.array([math.cos(a2), math.sin(a2)])
    t1 = np.array([-math.sin(a1), math.cos(a1)]); t2 = np.array([-math.sin(a2), math.cos(a2)])
    return p1, p2, t1, t2, r * (a2 - a1)
for f in sys.argv[1:]:
    E = [info(e) for e in ezdxf.readfile(f).modelspace() if e.dxf.layer == "INNER"]
    L = np.array([x[4] for x in E])
    # corners: compare tangents at shared end points (direction-agnostic)
    ends = {}
    for i, (p1, p2, t1, t2, _) in enumerate(E):
        for p, t in ((p1, t1), (p2, t2)): ends.setdefault((round(p[0], 3), round(p[1], 3)), []).append(t / np.linalg.norm(t))
    sharp = sum(1 for v in ends.values() if len(v) == 2 and abs(np.dot(v[0], v[1])) < math.cos(math.radians(30)))
    print(json.dumps({"file": f.split("/")[-1], "entities": len(E) + 2, "short_lt_0.5mm": int((L < 0.5).sum()),
                      "median_len_mm": round(float(np.median(L)), 2), "corners_gt_30deg": sharp, "cut_length_m": round(L.sum() / 1000 + 0.94, 2)}))
