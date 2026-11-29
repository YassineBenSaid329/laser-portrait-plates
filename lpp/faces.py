"""Face box + 5 landmarks with OpenCV YuNet (MIT licence, model shipped in lpp/models).

detect(img) -> {"bbox": (x0, y0, x1, y1), "kps": 5x2 array} or None.
Landmark order (image coordinates): eye on the image left, eye on the image right, nose tip,
mouth corner image-left, mouth corner image-right. Works on photos and on line drawings
(retries with white padding and a light blur, which helps on drawings).
"""
import os
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2, numpy as np
try: cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
except Exception: pass
MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "face_detection_yunet_2023mar.onnx")
_det = None

def _run(img):
    global _det
    h, w = img.shape[:2]
    if _det is None: _det = cv2.FaceDetectorYN.create(MODEL, "", (w, h), 0.5, 0.3, 50)
    _det.setInputSize((w, h)); _, f = _det.detect(img)
    return None if f is None or len(f) == 0 else f[np.argmax(f[:, 2] * f[:, 3])]

def detect(img):
    if img.ndim == 2: img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    H = img.shape[0]
    for pad in (0, 0.3, 0.6):
        for blur in (0, 7):
            P = int(pad * H); x = cv2.copyMakeBorder(img, P, P, P, P, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            s = 768 / max(x.shape[:2]); y = cv2.resize(x, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            if blur: y = cv2.GaussianBlur(y, (blur, blur), 0)
            f = _run(y)
            if f is not None:
                bx, by, bw, bh = f[:4] / s - [P, P, 0, 0]; kps = f[4:14].reshape(5, 2) / s - P
                # YuNet's box is taller than the face box the crop rules were tuned on: keep the chin, trim height
                bh2 = 0.92 * bh
                return {"bbox": (bx, by + bh - bh2, bx + bw, by + bh), "kps": kps}
    return None

def face_crop(img, size=768):
    """Square crop around the head (1.8 x face box), white padding, resized to size x size: the drawing model's input."""
    f = detect(img)
    if f is None: return cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA), False
    x0, y0, x1, y1 = f["bbox"]; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 0.08 * (y1 - y0); side = 1.8 * max(x1 - x0, y1 - y0)
    P = int(side) + 10; pad = cv2.copyMakeBorder(img, P, P, P, P, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    X0, Y0 = int(cx - side / 2) + P, int(cy - side / 2) + P
    return cv2.resize(pad[Y0:Y0 + int(side), X0:X0 + int(side)], (size, size), interpolation=cv2.INTER_LANCZOS4), True
