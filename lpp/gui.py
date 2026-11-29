"""Local web app: upload a face photo (or your own drawings), get every plate on screen, download the DXFs.

  lpp-gui            (or: python -m lpp.gui)   -> opens http://127.0.0.1:7860
The API key typed here stays in memory for that run only; it is never saved.
"""
import os, sys, tempfile, time
import gradio as gr
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from pipeline import convert_all
from draw_api import draw

def _run(photo, drawings, styles, n_seeds, d, thk, key, progress=gr.Progress()):
    out = tempfile.mkdtemp(prefix="lpp_"); logs = []
    log = lambda s: logs.append(s)
    if drawings:
        files = [f if isinstance(f, str) else f.name for f in drawings]
    elif photo:
        if not styles: raise gr.Error("Pick at least one style.")
        progress(0.05, desc="Drawing (FLUX.2 klein via API)...")
        files = draw(photo, os.path.join(out, "draw"), styles, list(range(int(n_seeds))), key=(key or "").strip() or None, log=log)
        if not files: raise gr.Error("No drawing came back: " + " | ".join(logs[-2:]))
    else:
        raise gr.Error("Upload a photo, or your own drawings.")
    progress(0.4, desc=f"Converting {len(files)} drawings to plates...")
    res, sheet, zp = convert_all(files, out, float(d), float(thk), log=log)
    gallery = [(r["preview"], f"{i + 1}. {r['name']}" + ("" if r["ok"] else " (FAILED CHECKS)")) for i, r in enumerate(res)]
    dxfs = [r["dxf"] for r in res if r["ok"]]
    return gallery, [zp] + dxfs, "\n".join(logs)

with gr.Blocks(title="Laser portrait plates") as app:
    gr.Markdown("## Laser portrait plates\nFace photo → line-art drawings → one-piece steel plates (black = steel, white = cut away) → LINE/ARC DXF. "
                "All results are shown; you pick. A CAD designer may touch up the chosen DXF before cutting.")
    with gr.Row():
        with gr.Column(scale=1):
            photo = gr.Image(type="filepath", label="Face photo (plain background works best)")
            styles = gr.CheckboxGroup(["sten", "comic"], value=["sten", "comic"], label="Styles")
            n_seeds = gr.Slider(1, 6, value=4, step=1, label="Drawings per style")
            key = gr.Textbox(type="password", label="OpenRouter API key (kept in memory only; or set OPENROUTER_API_KEY)")
            with gr.Accordion("Already have drawings? (Kaggle / local GPU)", open=False):
                drawings = gr.File(file_count="multiple", file_types=["image"], label="Drawings (skip the API)")
            with gr.Row():
                d = gr.Number(value=300, label="Plate diameter (mm)"); thk = gr.Number(value=1.0, label="Sheet thickness (mm)")
            go = gr.Button("Make plates", variant="primary")
        with gr.Column(scale=2):
            gal = gr.Gallery(label="All plates (unranked)", columns=3, height=640, object_fit="contain")
            files = gr.File(label="Downloads: zip of all passing DXFs + each DXF", file_count="multiple")
            logbox = gr.Textbox(label="Log", lines=6)
    go.click(_run, [photo, drawings, styles, n_seeds, d, thk, key], [gal, files, logbox])

def main():
    app.launch(server_name=os.environ.get("LPP_HOST", "127.0.0.1"), server_port=int(os.environ.get("LPP_PORT", 7860)))

if __name__ == "__main__":
    main()
