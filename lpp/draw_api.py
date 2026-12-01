"""Drawing step through a hosted API: OpenRouter -> FLUX.2 [klein] 4B (Apache-2.0 model). No GPU needed.

The API key is read from the OPENROUTER_API_KEY environment variable (or passed in memory by the GUI).
It is never written to disk or to any log.
"""
import os, json, base64, time, requests
PROMPTS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts.json")))
MODEL = "black-forest-labs/flux.2-klein-4b"

def _save(b64_or_url, path):
    if b64_or_url.startswith("data:"): b64_or_url = b64_or_url.split(",", 1)[1]
    if b64_or_url.startswith("http"): open(path, "wb").write(requests.get(b64_or_url, timeout=120).content)
    else: open(path, "wb").write(base64.b64decode(b64_or_url))

def draw(photo, outdir, styles=("sten", "comic"), seeds=(0, 1, 2, 3), key=None, steps=4, guidance=1.0, log=print, step=None):
    """One drawing per (style, seed). Returns the list of written PNG paths."""
    key = key or os.environ.get("OPENROUTER_API_KEY")
    if not key: raise RuntimeError("No API key: set OPENROUTER_API_KEY, or convert drawings you already have with `lpp convert`.")
    os.makedirs(outdir, exist_ok=True)
    import sys, cv2; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from faces import face_crop
    face, found = face_crop(cv2.imread(photo))
    if not found: log("warning: no face found in the photo; sending it uncropped")
    cv2.imwrite(os.path.join(outdir, "_input_768.jpg"), face, [cv2.IMWRITE_JPEG_QUALITY, 95])
    data_url = "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", face, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()).decode()
    H = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}; out = []
    jobs = [(st, sd) for st in styles for sd in seeds]
    for k, (st, sd) in enumerate(jobs):
            if step: step(k, len(jobs), f"Drawing {k + 1} of {len(jobs)} ({st}, seed {sd})")
            path = os.path.join(outdir, f"{st}_s{sd}.png"); t = time.time()
            # /images keeps the input size ("auto") and accepts the klein sampling settings (4 steps, guidance 1)
            body = {"model": MODEL, "prompt": PROMPTS[st], "n": 1, "seed": int(sd), "aspect_ratio": "auto",
                    "steps": steps, "guidance": guidance, "input_references": [{"type": "image_url", "image_url": {"url": data_url}}]}
            try:
                r = requests.post("https://openrouter.ai/api/v1/images", headers=H, json=body, timeout=300); j = r.json()
                if r.status_code in (401, 403):            # bad, expired or revoked key: stop at once, no point trying the rest
                    msg = str((j.get("error") or {}).get("message") or j.get("message") or "")
                    raise KeyError("OpenRouter rejected the API key (" + (msg or f"HTTP {r.status_code}") + "). "
                                   "Create a new key at openrouter.ai/keys, or use drawings you already have.")
                if r.status_code == 402:
                    raise KeyError("OpenRouter: not enough credit on this key (HTTP 402). Add credit or raise the key's limit.")
                d = (j.get("data") or [{}])[0]; img = d.get("b64_json") or d.get("url")
                if r.status_code != 200 or not img: raise RuntimeError(f"HTTP {r.status_code}: {str(j.get('error', j))[:200]}")
                _save(img, path); out.append(path); log(f"drew {os.path.basename(path)} in {time.time() - t:.1f}s")
            except KeyError as e:
                raise RuntimeError(e.args[0])
            except Exception as e:
                log(f"drawing {st} seed {sd} failed: {e}")
    return out
