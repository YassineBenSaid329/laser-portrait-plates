"""Line drawing -> steel plate where the INK IS THE STEEL (reads directly on any wall).

Rebuilt version of drawing2dxf.py with the lessons of line2plate.py:
- thin strokes are WIDENED to the min metal web (never deleted);
- the drawing is scaled to cover the disc, so lines that reach the edge (shoulders, neck) join the frame ring;
- white gaps narrower than the min slot are closed;
- optional spike trim on big metal areas (hair/beard bristles) that keeps long thin lines;
- loose ink (brows, nostrils, pupils) is joined by the SHORTEST crossing of white to the main piece,
  largest pieces first; tiny specks are dropped instead of bridged.

usage: python ink2plate.py '{"in":"d.png","out":"work/x","d_mm":300,"thk":1}'
Writes OUT.npz (for arcfit.py / verify.py) and OUT_preview.png (black = steel, white = cut away).
"""
import sys, json, cv2, numpy as np
from skimage import measure, morphology, graph

P = json.loads(sys.argv[1])
IN, OUT = P["in"], P.get("out", "work/i")
D_MM = P.get("d_mm", 300.0); THK = P.get("thk", 1.0); PX = P.get("px_mm", 6.0)
MINW = P.get("min_metal_mm", max(1.2, 1.2 * THK))   # narrowest steel web
MINH = P.get("min_hole_mm", max(0.7, 0.7 * THK))    # narrowest cut slot (needs a small-hole cutting condition below the sheet thickness)
BR = P.get("bridge_mm", MINW + 0.3)                 # bridge width
RING = P.get("ring_mm", 9.0)
SPECK = P.get("speck_mm2", 2.0)
SP = P.get("spike_mm", 0)
mpx = lambda mm: mm * PX
def disk(r):
    r = max(1, int(round(r))); return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))

g = cv2.imread(IN, 0).astype(np.float32); H0, W0 = g.shape
N = int(round(D_MM * PX)); inner = N - 2 * mpx(RING) + 2 * mpx(1.0)     # drawing runs 1 mm into the ring
s = inner / min(W0, H0) * P.get("fill", 1.0)                              # cover the inner circle
M = np.float32([[s, 0, (N - s * W0) / 2], [0, s, (N - s * H0) / 2 + mpx(P.get("dy_mm", 0))]])
gp = cv2.warpAffine(g, M, (N, N), flags=cv2.INTER_CUBIC, borderValue=255)
gp_raw = gp.copy(); gp = cv2.GaussianBlur(gp, (0, 0), mpx(P.get("smooth_mm", 0.25)))
ink = gp < P.get("thr", 128)
if P.get("hyst", 1):                                          # faint pixels kept only when touching a dark line
    weak = gp < P.get("thr_weak", 190); lw = measure.label(weak, connectivity=2)
    ink = np.isin(lw, np.unique(lw[ink])) & weak & (lw > 0)
Y, X = np.mgrid[0:N, 0:N]; rr = np.hypot(X - (N - 1) / 2, Y - (N - 1) / 2); R = N / 2 - 1
disc = rr <= R; ring = disc & (rr >= R - mpx(RING)); usable = disc & ~ring

# 0) secondary strokes: short, narrow, loose marks in the drawing (eye bags, wrinkle ticks, fragments).
#    On steel they turn into hard dashes that fuse onto features or need bridges -> drop them.
dropped = np.zeros_like(ink)
if P.get("detail_len_mm", 0) > 0:
    lab0 = measure.label(ink, connectivity=2); sk0 = morphology.skeletonize(ink)
    for r in measure.regionprops(lab0):
        A = r.area / PX ** 2
        if A > P.get("detail_area_mm2", 60): continue
        cm = lab0[r.slice] == r.label; L = (cm & sk0[r.slice]).sum() / PX; w = A / max(L, 0.1)
        if w < P.get("detail_w_mm", 2.0) and L < P.get("detail_len_mm", 20): dropped[r.slice] |= cm
    ink = ink & ~dropped

# 0b) symmetry filter: a secondary curve is kept when its mirror image (across the face axis from landmarks)
#     lands on ink on the other side, or when it sits on the axis (nose, mouth) or is long. Unpaired short
#     curves are treated as noise. Main features are never touched (likeness).
sym_info = {}
if P.get("sym", 1):
    from scipy import ndimage as ndi
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from faces import detect
    fd = detect(cv2.imread(IN)); kp = None if fd is None else fd["kps"]
    if kp is not None:
        kp = kp * M[0, 0] + M[:, 2]                      # (x, y) in plate px: eyeL, eyeR, nose, mouthL, mouthR
        mids = np.array([(kp[0] + kp[1]) / 2, kp[2], (kp[3] + kp[4]) / 2])
        # axis direction: perpendicular to the eye line, through the mean of the mid points
        ev = kp[1] - kp[0]; ev /= np.linalg.norm(ev); c0 = mids.mean(0)
        def mirror_xy(X, Yy):
            dx, dy = X - c0[0], Yy - c0[1]; along = dx * ev[0] + dy * ev[1]
            return X - 2 * along * ev[0], Yy - 2 * along * ev[1]
        A_MAX = P.get("sym_area_mm2", 60); TOL = mpx(P.get("sym_tol_mm", 2.5))
        lab0 = measure.label(ink, connectivity=2); sk0 = morphology.skeletonize(ink)
        kept = dropped_sym = 0; sym_drop_mask = np.zeros_like(ink)
        eye_d = np.linalg.norm(kp[1] - kp[0]); eye_y = (kp[0][1] + kp[1][1]) / 2; mouth_y = (kp[3][1] + kp[4][1]) / 2
        regs = measure.regionprops(lab0); sec = np.zeros_like(ink); cand = []
        for r in regs:
            Amm = r.area / PX ** 2
            if Amm > A_MAX: continue
            cm = lab0[r.slice] == r.label; sp = np.argwhere(cm & sk0[r.slice]) + [r.slice[0].start, r.slice[1].start]
            if len(sp) == 0: continue
            L = len(sp) / PX
            if Amm / max(L, 0.1) >= P.get("detail_w_mm", 2.0): continue        # blobs: pupils, nostrils
            sec[r.slice] |= cm; cand.append((r, sp, L))
        dist_sec = ndi.distance_transform_edt(~sec)
        decide = {}
        for r, sp, L in cand:
            cy, cx = sp[:, 0].mean(), sp[:, 1].mean()
            off = np.abs((sp[:, 1] - c0[0]) * ev[0] + (sp[:, 0] - c0[1]) * ev[1]).mean()
            nose_zone = off < 0.45 * eye_d and eye_y + 0.15 * eye_d < cy < mouth_y + 0.1 * eye_d
            if off / PX < P.get("sym_center_mm", 6) or nose_zone or L >= P.get("sym_keep_len_mm", 30):
                decide[r.label] = 1.0; continue
            mx_, my_ = mirror_xy(sp[:, 1].astype(float), sp[:, 0].astype(float))
            ok = (mx_ >= 0) & (mx_ < N) & (my_ >= 0) & (my_ < N)
            own = np.zeros(1)
            d = dist_sec[my_[ok].astype(int), mx_[ok].astype(int)]
            # exclude hits on the stroke itself (strokes crossing the axis)
            selfhit = lab0[my_[ok].astype(int), mx_[ok].astype(int)] == r.label
            decide[r.label] = float(((d <= TOL) & ~selfhit).mean()) if ok.any() else 0.0
        # two-way: a stroke survives if it covers its mirror OR something on the other side mirrors onto it
        for r, sp, L in cand:
            if decide[r.label] >= P.get("sym_frac", 0.4): kept += 1; continue
            mx_, my_ = mirror_xy(sp[:, 1].astype(float), sp[:, 0].astype(float))
            ok = (mx_ >= 0) & (mx_ < N) & (my_ >= 0) & (my_ < N)
            back = set(np.unique(lab0[my_[ok].astype(int), mx_[ok].astype(int)])) - {0, r.label}
            if any(decide.get(int(b_), 0) >= P.get("sym_frac", 0.4) and b_ in decide for b_ in back):
                kept += 1; continue
            ink[lab0 == r.label] = False; dropped_sym += 1; sym_drop_mask = sym_drop_mask | (lab0 == r.label)
        sym_info = {"sym_kept": kept, "sym_dropped": dropped_sym}; dropped |= sym_drop_mask

# 1) widen thin strokes to the min web
thick = cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_OPEN, disk(mpx(MINW) / 2)).astype(bool)
DET, TICK = P.get("detail_mm", 8.0), P.get("tick_mm", 2.5)
if DET > 0:
    thin = ink & ~thick; lt = measure.label(thin, connectivity=2)
    near = cv2.dilate(thick.astype(np.uint8), disk(2)).astype(bool)
    sk = morphology.skeletonize(thin)
    for r in measure.regionprops(lt):
        cm = lt[r.slice] == r.label
        L = sk[r.slice][cm].sum() / PX                                # stroke length, mm
        attached = near[r.slice][cm].any()
        gray = np.median(gp_raw[r.slice][cm & sk[r.slice]]) if (cm & sk[r.slice]).any() else 255
        faint = gray > P.get("faint_gray", 256) and L < P.get("faint_mm", 25.0)   # light hairline: wrinkle / bag / shading hint
        if faint or (not attached and L < DET) or (attached and L < TICK):
            dropped[r.slice] |= cm
    ink = ink & ~dropped
    thick = cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_OPEN, disk(mpx(MINW) / 2)).astype(bool)
metal = ink | cv2.dilate((ink & ~thick).astype(np.uint8), disk(mpx(MINW) / 2)).astype(bool)
metal = (metal & disc) | ring

# 1b) optional spike trim on big steel areas (keeps long thin lines)
if SP > 0:
    lab = measure.label(metal & usable, connectivity=1)
    big = np.isin(lab, [r.label for r in measure.regionprops(lab) if r.area > P.get("big_mm2", 150) * PX ** 2])
    core = cv2.morphologyEx(big.astype(np.uint8), cv2.MORPH_OPEN, disk(mpx(SP) / 2)).astype(bool)
    rest = big & ~core; lab_r = measure.label(rest, connectivity=2); keep = np.zeros_like(rest)
    for r in measure.regionprops(lab_r):
        y0, x0, y1, x1 = r.bbox
        if max(y1 - y0, x1 - x0) > mpx(P.get("line_mm", 5.0)): keep[lab_r == r.label] = True
    core = cv2.morphologyEx(core.astype(np.uint8), cv2.MORPH_CLOSE, disk(mpx(SP) / 2)).astype(bool)
    metal = ((metal & ~big) | ((core | keep) & big) | (core & usable & ~metal & big)) | ring

# 2) close white gaps narrower than the min slot
metal = cv2.morphologyEx(metal.astype(np.uint8), cv2.MORPH_CLOSE, disk(mpx(MINH) / 2)).astype(bool) & disc
hole = morphology.remove_small_objects(disc & ~metal, max_size=int(P.get("min_hole_mm2", 0.4) * PX ** 2))
metal = disc & ~hole

brmask = np.zeros((N, N), bool)
# 3) drop specks, join the rest by the shortest crossing of white
def label_main(m):
    lab = measure.label(m, connectivity=1); return lab, lab[N // 2, 2]
lab, main = label_main(metal)
for r in measure.regionprops(lab):
    if r.label != main and r.area < SPECK * PX ** 2: metal[lab == r.label] = False

# 3a) stroke continuation (gap closing): a loose stroke is extended from one of its ENDS, following its own
#     tangent / curvature, until it touches another line. The join then reads as the line carrying on.
def trace_back(sk, p, n):
    path = [p]; prev = None; cur = p
    for _ in range(n):
        y, x = cur; nb = [(y + dy, x + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy or dx)
              and 0 <= y + dy < N and 0 <= x + dx < N and sk[y + dy, x + dx] and (y + dy, x + dx) not in path[-3:]]
        if len(nb) != 1 and cur != p: break
        if not nb: break
        cur = nb[0]; path.append(cur)
    return np.array(path, float)

def extend_one(isl, others, sk_isl, max_mm):
    best = None; ys, xs = np.nonzero(sk_isl)
    if len(ys) == 0: return None
    nbc = cv2.filter2D(sk_isl.astype(np.uint8), -1, np.ones((3, 3), np.float32))
    ends = np.argwhere(sk_isl & (nbc == 2))
    for e in ends:
        pth = trace_back(sk_isl, (int(e[0]), int(e[1])), int(mpx(4)))
        if len(pth) < mpx(1.5): continue
        p0, pm, pk = pth[0], pth[len(pth) // 2], pth[-1]
        t = p0 - pm; t /= (np.linalg.norm(t) + 1e-9)
        # signed curvature from the 3 points (circle through them), clamped to radius >= 6 mm
        a, b, c = pk, pm, p0; area2 = (b[1] - a[1]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[1] - a[1])
        la, lb, lc = np.linalg.norm(b - c), np.linalg.norm(a - c), np.linalg.norm(a - b)
        k = 2 * area2 / (la * lb * lc + 1e-9); k = float(np.clip(k, -1 / mpx(6), 1 / mpx(6)))
        for kk in (k, 0.0):                                   # follow the curve, or go straight
            q = p0.copy(); d = t.copy(); pts = []
            for step in range(int(mpx(max_mm))):
                ang = kk; c_, s_ = np.cos(ang), np.sin(ang)
                d = np.array([c_ * d[0] - s_ * d[1], s_ * d[0] + c_ * d[1]]); q = q + d
                yi, xi = int(round(q[0])), int(round(q[1]))
                if not (0 <= yi < N and 0 <= xi < N) or not disc[yi, xi]: break
                pts.append((yi, xi))
                if others[yi, xi]:
                    L = step / PX
                    if best is None or L < best[0]: best = (L, pts)
                    break
                if isl[yi, xi] and step > mpx(1): break           # curling back into itself
    return best

ext_count = 0
if P.get("extend", 1):
    for _ in range(300):
        lab, main = label_main(metal)
        others_l = [r for r in measure.regionprops(lab) if r.label != main]
        if not others_l: break
        done = False
        for r in sorted(others_l, key=lambda r: -r.area):
            isl = lab == r.label
            y0, x0, y1, x1 = r.bbox; ext = max(y1 - y0, x1 - x0) / PX
            sk_isl = morphology.skeletonize(isl)
            mx = min(P.get("extend_max_mm", 8.0), max(1.5, P.get("extend_ratio", 0.6) * ext))
            got = extend_one(isl, metal & ~isl, sk_isl, mx)
            if got:
                L, pts = got; br = np.zeros(metal.shape, np.uint8)
                pts = np.array(pts); br[pts[:, 0], pts[:, 1]] = 1
                br = cv2.dilate(br, disk(mpx(MINW) / 2)).astype(bool) & disc
                brmask |= br & ~metal; metal |= br; ext_count += 1; done = True; break
        if not done: break
cost = np.where(metal, 0.02, 1.0) + np.where(~disc, 1e6, 0)
bridges = []
for _ in range(400):
    lab, main = label_main(metal)
    others = [r for r in measure.regionprops(lab) if r.label != main]
    if not others: break
    r = max(others, key=lambda r: r.area); isl = lab == r.label
    edge = isl & ~cv2.erode(isl.astype(np.uint8), disk(1)).astype(bool)
    mainm = lab != r.label; mainm &= metal
    mend = mainm & ~cv2.erode(mainm.astype(np.uint8), disk(1)).astype(bool)
    starts = np.argwhere(edge)[:: max(1, int(edge.sum() // 400))]; ends = np.argwhere(mend)
    m = graph.MCP_Geometric(cost); costs, _ = m.find_costs(starts, ends, find_all_ends=False)
    e = ends[np.argmin(costs[ends[:, 0], ends[:, 1]])]
    blen = costs[e[0], e[1]] / PX; y0, x0, y1, x1 = r.bbox; ext = max(y1 - y0, x1 - x0) / PX
    iw = ink[isl].sum() / max(1, morphology.skeletonize(ink & isl).sum()) / PX
    if P.get("debug"): print("ISL", int(r.centroid[0]/PX), int(r.centroid[1]/PX), "area", round(r.area/PX**2,1), "blen", round(blen,2), "ext", round(ext,1), "w", round(iw,2), file=sys.stderr)
    iw = ink[isl].sum() / max(1, morphology.skeletonize(ink & isl).sum()) / PX      # drawn stroke width, mm
    if blen > P.get("free_bridge_mm", 1.5) and iw < P.get("thin_loose_mm", 1.0) and r.area < P.get("keep_mm2", 25) * PX ** 2 * 3:
        metal[isl] = False; dropped |= isl; continue                                      # thin loose detail: no bridge, drop
    if P.get("bridge_ratio", 0.5) > 0 and r.area < P.get("keep_mm2", 25) * PX ** 2 and blen > max(P.get("free_bridge_mm", 1.5), P.get("bridge_ratio", 0.5) * ext):
        metal[isl] = False; dropped |= isl; continue
    path = np.array(m.traceback(tuple(e)))
    br = np.zeros(metal.shape, np.uint8); br[path[:, 0], path[:, 1]] = 1
    br = cv2.dilate(br, disk(mpx(BR) / 2)).astype(bool) & disc
    bridges.append(round(float((~metal & br).sum() / PX ** 2), 1)); brmask |= br & ~metal; metal |= br; cost = np.where(metal, 0.02, 1.0) + np.where(~disc, 1e6, 0)

# 4) final: no slot thinner than MINH left by bridges
hole = disc & ~metal
hole = cv2.morphologyEx(hole.astype(np.uint8), cv2.MORPH_OPEN, disk(mpx(MINH) / 2 * 0.9)).astype(bool)
hole = morphology.remove_small_objects(hole, max_size=int(0.4 * PX ** 2))
metal = disc & ~hole
lab, main = label_main(metal)
print(json.dumps({**sym_info, "extensions": ext_count, "bridges": len(bridges), "bridge_area_mm2": bridges, "holes": int(measure.label(hole).max()), "pieces": int(lab.max())}))
np.savez_compressed(OUT + ".npz", metal=metal, px_mm=PX, d_mm=D_MM, M=M, frame="circle", h_mm=N / PX, ink=ink & disc, bridge=brmask, dropped=dropped)
prev = np.full((N, N), 255, np.uint8); prev[metal] = 0
cv2.imwrite(OUT + "_preview.png", cv2.resize(prev, (900, 900), interpolation=cv2.INTER_AREA))
