"""laser-portrait-plates: face photo -> line-art drawings -> one-piece steel plates (ink = steel) -> LINE/ARC DXF.

  lpp run PHOTO OUTDIR [--styles sten,comic] [--seeds 0,1,2,3] [--d 300] [--thk 1]      (drawings via API)
  lpp convert DRAWINGS_DIR_OR_PNG OUTDIR [--d 300] [--thk 1]                           (your own drawings: Kaggle, local GPU, ...)

All plates are shown on OUTDIR/SHEET.png, unranked (black = steel, white = cut away): you pick.
Only DXFs that pass every check are kept in OUTDIR/plates (failed ones get a _FAILED suffix).
"""
import os, sys, json, glob, argparse, subprocess, zipfile, cv2, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); PY = sys.executable

def _tool(name, *args):
    r = subprocess.run([PY, os.path.join(HERE, name), *map(str, args)], capture_output=True, text=True)
    return r.stdout, r.stderr

def convert_one(drawing, outdir, d=300.0, thk=1.0, spike=2.2, tol=0.15, log=print, sub=None):
    """One drawing -> checked plate. Returns a result dict (with a preview image)."""
    sys.path.insert(0, HERE); from head import head_only
    n = os.path.splitext(os.path.basename(drawing))[0]
    hd = os.path.join(outdir, "head"); pl = os.path.join(outdir, "plates"); os.makedirs(hd, exist_ok=True); os.makedirs(pl, exist_ok=True)
    sub = sub or (lambda f, msg: None)
    sub(0.0, "keeping head and neck"); img, _ = head_only(cv2.imread(drawing)); h = os.path.join(hd, n + ".png"); cv2.imwrite(h, img)
    base = os.path.join(pl, f"{n}_D{d:g}_{thk:g}mm")
    sub(0.1, "ink to steel, joining strokes"); so, se = _tool("ink2plate.py", json.dumps({"in": h, "out": base, "d_mm": d, "thk": thk, "spike_mm": spike}))
    try: conv = json.loads(so.strip().splitlines()[-1])
    except Exception: log(f"{n}: conversion failed: {se[-300:]}"); return None
    sub(0.55, "fitting lines and arcs")
    try: import potrace; trace = "potrace"          # optional extra (GPL): smoother outline, fewer entities
    except ImportError: trace = "raster"
    _tool("arcfit.py", json.dumps({"in": base + ".npz", "out": base + ".dxf", "tol": tol, "trace": trace}))
    minw, minh = max(1.2, 1.2 * thk) * 0.9, max(0.7, 0.7 * thk) * 0.9
    sub(0.85, "checking the DXF"); so, _ = _tool("verify.py", base + ".dxf", base + ".npz", minw, minh)
    try: ver = json.loads(so[so.index("{"):])
    except Exception: ver = {}
    drop, _ = _tool("dropcheck.py", base + ".dxf"); cs, _ = _tool("cutstats.py", base + ".dxf")
    try: stats = json.loads(cs.strip().splitlines()[-1])
    except Exception: stats = {}
    ok = (ver.get("metal_pieces") == 1 and ver.get("all_closed", False) and set(ver.get("types", {})) <= {"LINE", "ARC"}
          and "DROP: 0" in drop)
    dxf = base + ".dxf"
    if not ok and os.path.exists(dxf): os.replace(dxf, base + "_FAILED.dxf"); dxf = base + "_FAILED.dxf"
    m = np.load(base + ".npz")["metal"]; prev = np.full(m.shape, 255, np.uint8); prev[m] = 0
    cv2.imwrite(base + "_preview.png", prev)
    r = {"name": n, "ok": bool(ok), "dxf": dxf, "preview": base + "_preview.png", "diameter_mm": d, "thickness_mm": thk,
         "bridges": conv.get("bridges"), "entities": stats.get("entities"), "cut_length_m": stats.get("cut_length_m"),
         "sharp_corners": stats.get("corners_gt_30deg"), "trace": trace}
    log(f"{n}: {'OK' if ok else 'FAILED CHECKS'}  entities {r['entities']}  bridges {r['bridges']}  cut {r['cut_length_m']} m")
    return r

def sheet(results, path):
    tiles = []
    for i, r in enumerate(results):
        im = cv2.imread(r["preview"], 0)
        t = cv2.cvtColor(cv2.resize(im, (520, 520), interpolation=cv2.INTER_AREA), cv2.COLOR_GRAY2BGR)
        t = cv2.copyMakeBorder(t, 36, 6, 6, 6, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        cv2.putText(t, f"{i + 1}. {r['name']}" + ("" if r["ok"] else "  FAILED"), (6, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.65,
                    (0, 0, 0) if r["ok"] else (0, 0, 220), 2); tiles.append(t)
    if not tiles: return None
    while len(tiles) % 4 and len(tiles) > 4: tiles.append(np.full_like(tiles[0], 255))
    cols = min(4, len(tiles)); rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
    rows = [np.hstack([r_, np.full((r_.shape[0], rows[0].shape[1] - r_.shape[1], 3), 255, np.uint8)]) for r_ in rows]
    cv2.imwrite(path, np.vstack(rows)); return path

def finish(res, out):
    """results.json, SHEET.png and plates_dxf.zip for the plates made so far."""
    json.dump(res, open(os.path.join(out, "results.json"), "w"), indent=1)
    sp = sheet(res, os.path.join(out, "SHEET.png"))
    zp = os.path.join(out, "plates_dxf.zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for r in res:
            if r["ok"]: z.write(r["dxf"], os.path.basename(r["dxf"]))
        if sp: z.write(sp, "SHEET.png")
    return sp, zp

def runs_base():
    """Where runs are kept: $LPP_RUNS or ~/lpp_runs."""
    return os.path.abspath(os.environ.get("LPP_RUNS") or os.path.join(os.path.expanduser("~"), "lpp_runs"))

def run_dir(base=None):
    """A permanent, dated folder for one run (default ~/lpp_runs/), never the system temp folder."""
    import datetime
    base = base or runs_base()
    d = os.path.join(base, datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")); os.makedirs(d, exist_ok=True); return d

def convert_all(drawings, out, d=300.0, thk=1.0, spike=2.2, log=print, step=None):
    os.makedirs(out, exist_ok=True); drawings = sorted(drawings); res = []
    for k, f in enumerate(drawings):
        nm = os.path.splitext(os.path.basename(f))[0]
        sub = (lambda fr, msg, k=k, nm=nm: step(k + fr, len(drawings), f"Plate {k + 1} of {len(drawings)} ({nm}): {msg}")) if step else None
        r = convert_one(f, out, d, thk, spike, log=log, sub=sub)
        if r: res.append(r)
    sp, zp = finish(res, out)
    return res, sp, zp

def main(argv=None):
    ap = argparse.ArgumentParser(prog="lpp", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("run", "convert"):
        p = sub.add_parser(c); p.add_argument("input"); p.add_argument("out")
        p.add_argument("--d", type=float, default=300, help="plate diameter, mm (default 300)")
        p.add_argument("--thk", type=float, default=1.0, help="sheet thickness, mm (default 1)")
        p.add_argument("--spike", type=float, default=2.2, help="trim hair/beard bristles thinner than this, mm")
        if c == "run":
            p.add_argument("--styles", default="sten,comic"); p.add_argument("--seeds", default="0,1,2,3")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        sys.path.insert(0, HERE); from draw_api import draw
        try:
            drawings = draw(a.input, os.path.join(a.out, "draw"), a.styles.split(","), [int(s) for s in a.seeds.split(",")])
        except RuntimeError as e:
            sys.exit(f"error: {e}")
    else:
        drawings = [a.input] if os.path.isfile(a.input) else glob.glob(os.path.join(a.input, "*.png")) + glob.glob(os.path.join(a.input, "*.jpg"))
    if not drawings: sys.exit("no drawings to convert")
    res, sp, zp = convert_all(drawings, a.out, a.d, a.thk, a.spike)
    print(f"\n{sum(r['ok'] for r in res)}/{len(res)} plates passed all checks.\nPick from: {sp}\nDXFs: {zp}")

if __name__ == "__main__":
    main()
