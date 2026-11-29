"""Keep only head + beard + neck of a drawing (everything below the neck becomes white) and crop around the head.

usage: python head.py IN.png OUT.png [--below 0.6] [--zoom 1.6]
"""
import os, sys, argparse, cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from faces import detect

def head_only(img, below=0.6, zoom=1.6):
    H, W = img.shape[:2]; f = detect(img)
    if f is None: return img, False
    x0, y0, x1, y1 = f["bbox"]; fh, fw = y1 - y0, x1 - x0
    cut = int(min(H - 1, y1 + below * fh))
    mask = np.zeros((H, W), np.uint8); mask[cut:] = 255
    cx = int((x0 + x1) / 2); nw = int(0.42 * fw)
    cv2.ellipse(mask, (cx, cut), (nw, int(0.12 * fh)), 0, 0, 180, 0, -1)
    out = img.copy(); out[mask > 0] = 255
    cv2.ellipse(out, (cx, cut), (nw, int(0.12 * fh)), 0, 0, 180, (0, 0, 0), max(3, int(0.012 * W)))
    if zoom > 0:
        side = int(zoom * fh); cy = int(y0 + 0.30 * fh)
        pad = cv2.copyMakeBorder(out, side, side, side, side, cv2.BORDER_CONSTANT, value=(255, 255, 255))
        X0, Y0 = cx - side // 2 + side, cy - side // 2 + side
        out = cv2.resize(pad[Y0:Y0 + side, X0:X0 + side], (W, W), interpolation=cv2.INTER_CUBIC)
    return out, True

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--below", type=float, default=0.6); ap.add_argument("--zoom", type=float, default=1.6)
    a = ap.parse_args(); out, ok = head_only(cv2.imread(a.inp), a.below, a.zoom)
    cv2.imwrite(a.out, out); print("ok" if ok else "no face found; copied as is")
