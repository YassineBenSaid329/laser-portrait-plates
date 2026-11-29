"""Metal mask -> DXF made only of LINE and ARC entities, minimal count.

Each hole boundary is a closed path; it is split greedily into the longest
pieces that fit a line or a circular arc within TOL (mm). Arcs pass exactly
through their end points, so consecutive entities share end points exactly.
"""
import sys, json, math, numpy as np, ezdxf, cv2
from skimage import measure

P = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
IN = P.get("in", "work/style.npz")
OUT = P.get("out", "work/portrait.dxf")
TOL = P.get("tol", 0.12)             # max deviation from the smooth contour (mm)
STEP = P.get("step", 0.25)           # resample spacing (mm)
MAX_SWEEP = math.radians(P.get("max_sweep_deg", 300))

z = np.load(IN)
metal, pxmm, D = z["metal"], float(z["px_mm"]), float(z["d_mm"])
N = metal.shape[0]; HP, WP = metal.shape
FRAME = str(z["frame"]) if "frame" in z.files else "circle"
HMM = HP / pxmm; WMM = WP / pxmm                      # plate size in mm (y is flipped with HMM)
CORNER = P.get("corner_mm", 6.0)                      # rect frame: rounded corners (arcs)


def resample_closed(c, step):
    c = np.vstack([c, c[:1]])
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]
    L = d[-1]
    n = max(8, int(round(L / step)))
    t = np.linspace(0, L, n, endpoint=False)
    return np.c_[np.interp(t, d, c[:, 0]), np.interp(t, d, c[:, 1])]


def fit_line(Q):
    A, B = Q[0], Q[-1]
    v = B - A; L = np.hypot(*v)
    if L < 1e-9:
        return None
    nrm = np.array([-v[1], v[0]]) / L
    if np.abs((Q - A) @ nrm).max() > TOL:
        return None
    # no backtracking along the chord
    s = (Q - A) @ (v / L)
    if s.min() < -TOL or s.max() > L + TOL:
        return None
    return ("L", A, B)


def fit_arc(Q):
    A, B = Q[0], Q[-1]
    M = (A + B) / 2; v = B - A; L = np.hypot(*v)
    if L < 1e-6 or len(Q) < 3:
        return None
    n = np.array([-v[1], v[0]]) / L
    h2 = (L / 2) ** 2
    PM = Q - M
    a = (PM ** 2).sum(1) - h2
    w = 2 * (PM @ n)
    den = (w * w).sum()
    if den < 1e-12:
        return None
    t = (w * a).sum() / den
    C = M + t * n
    r = math.hypot(*(A - C))
    if r > 1e5:
        return None
    if np.abs(np.hypot(*(Q - C).T) - r).max() > TOL:
        return None
    ang = np.unwrap(np.arctan2(Q[:, 1] - C[1], Q[:, 0] - C[0]))
    da = np.diff(ang)
    sgn = np.sign(ang[-1] - ang[0])
    if sgn == 0 or (da * sgn < -1e-3).any():
        return None
    sweep = abs(ang[-1] - ang[0])
    if sweep > MAX_SWEEP:
        return None
    return ("A", A, B, C, r, sgn > 0)


def fit(Q):
    return fit_line(Q) or fit_arc(Q)


def segment_closed(pts):
    n = len(pts)
    # start at the sharpest corner
    k = 5
    v1 = pts - np.roll(pts, k, 0); v2 = np.roll(pts, -k, 0) - pts
    turn = np.abs(np.arctan2(v1[:, 0] * v2[:, 1] - v1[:, 1] * v2[:, 0], (v1 * v2).sum(1)))
    s0 = int(np.argmax(turn))
    pts = np.roll(pts, -s0, 0)
    ext = np.vstack([pts, pts[:1]])           # closed: last point == first
    segs, i = [], 0
    while i < n:
        lo, hi = i + 1, n                     # j in (i, n], Q = ext[i:j+1]
        best = (lo, fit(ext[i:lo + 1]) or ("L", ext[i], ext[lo]))
        # exponential then binary search for the longest fitting run
        step = 2
        j = lo
        while True:
            j2 = min(i + step, hi)
            f = fit(ext[i:j2 + 1])
            if f is None:
                hi = j2 - 1
                break
            best = (j2, f)
            if j2 == hi:
                break
            step *= 2
        lo = best[0]
        while lo < hi:
            mid = (lo + hi + 1) // 2
            f = fit(ext[i:mid + 1])
            if f is not None:
                best = (mid, f); lo = mid
            else:
                hi = mid - 1
        segs.append(best[1])
        i = best[0]
    return segs


TRACE = P.get("trace", "raster")       # raster | potrace (smooth Bezier tracing, far fewer entities)
ALPHAMAX = P.get("alphamax", 1.0); OPTTOL = P.get("opttolerance", 0.3)


P2 = lambda p: np.array([p.x, p.y], float)


def contours_potrace(metal):
    import potrace
    hole = ~metal
    Y, X = np.mgrid[0:HP, 0:WP]
    if FRAME == "circle":
        hole[np.hypot(X - (WP - 1) / 2, Y - (HP - 1) / 2) > N / 2 - 3] = False
    else:
        hole[np.minimum.reduce([X, Y, WP - 1 - X, HP - 1 - Y]) < 3] = False
    plist = potrace.Bitmap(~hole).trace(turdsize=2, turnpolicy=potrace.POTRACE_TURNPOLICY_MINORITY,
                                       alphamax=ALPHAMAX, opticurve=True, opttolerance=OPTTOL)
    out = []
    for curve in plist:
        pts = [P2(curve.start_point)]
        for sg in curve.segments:
            p0 = pts[-1]
            if sg.is_corner:
                pts += [P2(sg.c), P2(sg.end_point)]
            else:
                c1, c2, p3 = P2(sg.c1), P2(sg.c2), P2(sg.end_point)
                L = np.hypot(*(c1 - p0)) + np.hypot(*(c2 - c1)) + np.hypot(*(p3 - c2))
                k = max(4, int(L / (STEP * pxmm * 0.5)))
                t = np.linspace(0, 1, k + 1)[1:, None]
                pts += list((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * c1 + 3 * (1 - t) * t ** 2 * c2 + t ** 3 * p3)
        c = np.array(pts)
        mm = np.c_[c[:, 0] / pxmm, HMM - c[:, 1] / pxmm]
        if len(mm) >= 4: out.append(mm)
    return out


def contours_of_holes(metal):
    if TRACE == "potrace":
        return contours_potrace(metal)
    field = cv2.GaussianBlur((~metal).astype(np.float32), (0, 0), 0.7)
    Y, X = np.mgrid[0:HP, 0:WP]
    if FRAME == "circle":
        field[np.hypot(X - (WP - 1) / 2, Y - (HP - 1) / 2) > N / 2 - 3] = 0
    else:
        field[np.minimum.reduce([X, Y, WP - 1 - X, HP - 1 - Y]) < 3] = 0
    out = []
    for c in measure.find_contours(np.pad(field, 1), 0.5):
        c = c[:, ::-1] - 1                      # (x, y) px
        if len(c) < 10:
            continue
        mm = np.c_[c[:, 0] / pxmm, HMM - c[:, 1] / pxmm]
        out.append(mm)
    return out


doc = ezdxf.new("R12")
for name, col in (("OUTER", 1), ("INNER", 3)):
    doc.layers.add(name, color=col)
msp = doc.modelspace()

# outer edge: circle = two half arcs (no CIRCLE entity); rect = 4 lines + 4 corner arcs
if FRAME == "circle":
    R = D / 2; n_outer = 2
    msp.add_arc((R, R), R, 0, 180, dxfattribs={"layer": "OUTER"})
    msp.add_arc((R, R), R, 180, 360, dxfattribs={"layer": "OUTER"})
else:
    c = CORNER; W, H = WMM, HMM; at = {"layer": "OUTER"}; n_outer = 4 if c <= 0 else 8
    msp.add_line((c, 0), (W - c, 0), dxfattribs=at); msp.add_line((W, c), (W, H - c), dxfattribs=at)
    msp.add_line((W - c, H), (c, H), dxfattribs=at); msp.add_line((0, H - c), (0, c), dxfattribs=at)
    if c > 0:
        msp.add_arc((W - c, c), c, 270, 360, dxfattribs=at); msp.add_arc((W - c, H - c), c, 0, 90, dxfattribs=at)
        msp.add_arc((c, H - c), c, 90, 180, dxfattribs=at); msp.add_arc((c, c), c, 180, 270, dxfattribs=at)

nl = na = 0
paths = []
for c in contours_of_holes(metal):
    pts = resample_closed(c[:-1] if np.allclose(c[0], c[-1]) else c, STEP)
    segs = segment_closed(pts)
    paths.append(segs)
    for sg in segs:
        if sg[0] == "L":
            msp.add_line(tuple(sg[1]), tuple(sg[2]), dxfattribs={"layer": "INNER"}); nl += 1
        else:
            _, A, B, C, r, ccw = sg
            a1 = math.degrees(math.atan2(A[1] - C[1], A[0] - C[0]))
            a2 = math.degrees(math.atan2(B[1] - C[1], B[0] - C[0]))
            if not ccw:
                a1, a2 = a2, a1
            msp.add_arc(tuple(C), r, a1 % 360, a2 % 360, dxfattribs={"layer": "INNER"}); na += 1
doc.saveas(OUT)
print(json.dumps({"holes": len(paths), "lines": nl, "arcs": na, "outer_entities": n_outer, "total": nl + na + n_outer,
                  "tol_mm": TOL}))
