"""Local web app in the LIT design: upload a face photo (or your own drawings), see every plate, download the DXFs.

  lpp-gui            (or: python -m lpp.gui)   -> opens http://127.0.0.1:7860
The API key typed here stays in memory for that run only; it is never saved.
"""
import os, sys, base64, shutil, inspect
import gradio as gr
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from pipeline import convert_one, finish, run_dir, runs_base
from draw_api import draw
import sponsor

LOGO = "data:image/png;base64," + base64.b64encode(open(os.path.join(HERE, sponsor.LOGO), "rb").read()).decode()
SP_NAME = f"{sponsor.NAME} ({sponsor.SHORT})"
SP_LINK = (f'<a href="{sponsor.URL}" target="_blank" rel="noopener">{SP_NAME}</a>' if sponsor.URL else f"<b>{SP_NAME}</b>")
FB = getattr(sponsor, "FACEBOOK", None)
FB_ICON = ('<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" style="vertical-align:-3px"><path fill="currentColor" '
           'd="M22 12a10 10 0 1 0-11.56 9.88v-6.99H7.9V12h2.54V9.8c0-2.5 1.49-3.89 3.78-3.89 1.09 0 2.24.2 2.24.2v2.46h-1.26c-1.24 '
           '0-1.63.77-1.63 1.56V12h2.78l-.44 2.89h-2.34v6.99A10 10 0 0 0 22 12z"/></svg>')
FB_LINK = (f'<a href="{FB}" target="_blank" rel="noopener" aria-label="{sponsor.SHORT} on Facebook">{FB_ICON} Facebook</a>' if FB else "")

# LIT design tokens (same as the LIT platform: colours from the logo, IBM Plex, light surfaces)
CSS = """
:root, .dark { --lit-bg:#EEF0F3; --lit-surface:#FFFFFF; --lit-surface-2:#F6F7F9; --lit-ink:#16191D; --lit-ink-2:#3D434C;
  --lit-muted:#4F5763; --lit-line:#E3E6EA; --lit-border:#C9CED5; --lit-accent:#B5541F; --lit-accent-deep:#8E3F14;
  --lit-copper:#CC6C38; --lit-tint:#FBEFE7; --lit-dark:#1D2126; }
.gradio-container { background: var(--lit-bg) !important; max-width: 1280px !important; margin-inline: auto !important; color: var(--lit-ink);
  font-family: 'IBM Plex Sans', 'IBM Plex Sans Arabic', system-ui, sans-serif !important; }
footer { display: none !important; }
.lit-html, .lit-html > .html-container, .lit-html .prose { padding: 0 !important; }
.lit-top { position: relative; overflow: hidden; background: var(--lit-surface); border: 1px solid var(--lit-line); border-radius: 12px;
  padding: 10px 18px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
.lit-brand { display: flex; align-items: center; gap: 12px; } .lit-brand img { height: 44px; width: auto; }
.lit-brand b { display: block; font-size: 16px; color: var(--lit-ink); } .lit-brand span { font-size: 12.5px; color: var(--lit-muted); }
.lit-sponsor { text-decoration: none; display: flex; align-items: center; gap: 8px; border: 1px solid var(--lit-border); border-radius: 999px; padding: 4px 12px 4px 6px;
  font-size: 13px; color: var(--lit-ink-2); background: var(--lit-surface-2); }
.lit-sponsor img { height: 26px; width: auto; } .lit-sponsor em { font-style: normal; color: var(--lit-muted); }
.lit-sponsor:hover { border-color: var(--lit-accent); } .lit-sponsor b { color: var(--lit-ink); }
.lit-sponsor a, .lit-foot a { color: var(--lit-accent); text-decoration: none; font-weight: 600; } .lit-sponsor a:hover, .lit-foot a:hover { color: var(--lit-accent-deep); }
.lit-kerf { position: absolute; left: 0; bottom: 0; height: 2px; width: 100%; background: var(--lit-copper); transform-origin: left;
  animation: litdraw 1.2s cubic-bezier(.2,.7,.2,1) both; }
@keyframes litdraw { from { transform: scaleX(0) } to { transform: scaleX(1) } }
body.lit-busy .lit-kerf { animation: litkerf 1.6s linear infinite; }
@keyframes litkerf { 0% { transform: scaleX(0) } 80% { transform: scaleX(1) } 100% { transform: scaleX(1); opacity: .25 } }
.lit-status { display: none; align-items: center; gap: 8px; font-size: 13px; color: var(--lit-accent-deep); font-weight: 600; }
body.lit-busy .lit-status { display: inline-flex; }
.lit-spin { width: 14px; height: 14px; border-radius: 50%; border: 2px solid var(--lit-border); border-top-color: var(--lit-accent); animation: litspin 1s linear infinite; }
@keyframes litspin { to { transform: rotate(360deg) } }
.lit-enter { animation: litfade .35s ease-out both; } @keyframes litfade { from { opacity: 0; transform: translateY(4px) } to { opacity: 1; transform: none } }
@media (prefers-reduced-motion: reduce) { .lit-kerf, body.lit-busy .lit-kerf, .lit-spin, .lit-enter { animation: none !important; } }
.lit-hero { background: var(--lit-surface); border-radius: 12px; padding: clamp(18px, 3vw, 32px); }
.lit-eyebrow { font-size: 13px; letter-spacing: .08em; text-transform: uppercase; color: var(--lit-accent); font-weight: 600; }
.lit-hero h1 { font-size: clamp(26px, 3.4vw, 40px); line-height: 1.1; margin: 6px 0 8px; color: var(--lit-ink); text-wrap: balance; }
.lit-hero p { margin: 0; color: var(--lit-muted); font-size: 16px; max-width: 70ch; }
.lit-steps { display: flex; flex-wrap: wrap; gap: 6px; list-style: none; padding: 0; margin: 14px 0 0; }
.lit-steps li { display: flex; align-items: center; gap: 8px; padding: 6px 12px 6px 6px; border-radius: 999px; background: var(--lit-surface-2); color: var(--lit-ink-2); font-size: 14px; }
.lit-steps li b { width: 24px; height: 24px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; background: var(--lit-accent); color: #fff; font-size: 12px; }
.lit-card { background: var(--lit-surface) !important; border-radius: 10px !important; border: 0 !important; padding: 16px !important; }
.lit-card .progress-text, .lit-card .progress-level-inner { font-family: 'IBM Plex Sans', system-ui, sans-serif !important; font-size: 14px; color: var(--lit-ink-2); }
.lit-legend { font-size: 13px; color: var(--lit-muted); } .lit-legend i { display: inline-block; width: 12px; height: 12px; border-radius: 3px; vertical-align: -1px; margin: 0 4px 0 10px; border: 1px solid var(--lit-border); }
.lit-foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 10px; padding: 14px; color: var(--lit-muted); font-size: 13px; }
.lit-foot img { height: 34px; width: auto; }
.lit-foot a { display: inline-flex; align-items: center; gap: 6px; } .lit-foot svg { display: inline-block; flex: none; }
.lit-card input[type=text], .lit-card input[type=password], .lit-card textarea {
  border: 1px solid var(--lit-border) !important; border-radius: 6px !important; min-height: 42px; padding: 8px 10px !important; background: #fff !important; }
.lit-num input[type=number] { border: 1px solid var(--lit-border) !important; border-radius: 6px !important; min-height: 42px; padding: 8px 10px !important; }
.lit-card input:focus, .lit-card textarea:focus { outline: 2px solid var(--lit-accent) !important; outline-offset: 1px; border-color: var(--lit-accent) !important; }
"""

def _theme():
    t = gr.themes.Base(font=[gr.themes.GoogleFont("IBM Plex Sans"), "system-ui", "sans-serif"],
                       font_mono=[gr.themes.GoogleFont("IBM Plex Mono"), "ui-monospace", "monospace"], radius_size="md")
    return t.set(
        body_background_fill="#EEF0F3", body_text_color="#16191D", body_text_color_subdued="#4F5763",
        background_fill_primary="#FFFFFF", background_fill_secondary="#F6F7F9", block_background_fill="#FFFFFF",
        block_border_color="#E3E6EA", border_color_primary="#C9CED5", block_label_text_color="#3D434C", block_title_text_color="#16191D",
        input_background_fill="#FFFFFF", input_border_color="#C9CED5", input_border_color_focus="#B5541F",
        color_accent="#B5541F", color_accent_soft="#FBEFE7", checkbox_background_color_selected="#B5541F",
        checkbox_border_color_selected="#B5541F", slider_color="#B5541F", loader_color="#B5541F",
        button_primary_background_fill="#B5541F", button_primary_background_fill_hover="#8E3F14",
        button_primary_border_color="#B5541F", button_primary_text_color="#FFFFFF",
        button_secondary_background_fill="#FFFFFF", button_secondary_border_color="#C9CED5", button_secondary_text_color="#16191D",
        link_text_color="#B5541F", link_text_color_hover="#8E3F14")

TOP = f"""<div class="lit-top lit-enter"><div class="lit-brand"><img src="{LOGO}" alt="{SP_NAME}">
<div><b>Laser portrait plates</b><span>Face photo → one-piece steel plate → DXF</span></div></div>
<span class="lit-status" role="status" aria-live="polite"><span class="lit-spin"></span>Making plates…</span>
<a class="lit-sponsor" href="{sponsor.URL or '#'}" target="_blank" rel="noopener"><img src="{LOGO}" alt=""><span><em>Official sponsor</em> · <b>{SP_NAME}</b></span></a>
<div class="lit-kerf"></div></div>"""
HERO = """<div class="lit-hero lit-enter"><span class="lit-eyebrow">LIT · Portrait plates</span>
<h1>From a face photo to a steel portrait you can cut today</h1>
<p>Every result is a single connected plate with LINE and ARC only, checked before you see it. All plates are shown, unranked: you pick one.
A CAD designer may touch it up for a few minutes before cutting.</p>
<ol class="lit-steps"><li><b>1</b>Photo</li><li><b>2</b>Drawings</li><li><b>3</b>Steel plates</li><li><b>4</b>Pick &amp; download DXF</li></ol></div>"""
FOOT = f"""<div class="lit-foot"><img src="{LOGO}" alt="{SP_NAME}"><span>Official sponsor: {SP_LINK}</span>
<span>·</span>{FB_LINK}<span>·</span><a href="https://github.com/YassineBenSaid329/laser-portrait-plates" target="_blank" rel="noopener">Source &amp; paper (MIT)</a></div>"""

BUSY_ON = """(...a) => { const w = window; clearTimeout(w.__litOff); w.__litT0 = null;
  w.__litOn = setTimeout(() => { document.body.classList.add('lit-busy'); w.__litT0 = Date.now(); }, 300); return a; }"""
BUSY_OFF = """() => { const w = window; clearTimeout(w.__litOn);
  if (w.__litT0 === null || w.__litT0 === undefined) return;
  const left = Math.max(0, 600 - (Date.now() - w.__litT0));
  w.__litOff = setTimeout(() => document.body.classList.remove('lit-busy'), left); }"""

def _run(photo, drawings, styles, n_seeds, d, thk, key, progress=gr.Progress()):
    """Generator: results appear on screen as soon as they exist; everything is written to a permanent run folder."""
    out = run_dir(); logs = [f"Saving everything to {out}"]
    log = lambda s: logs.append(s)
    view = lambda items, files=None: (items, files or [], "\n".join(logs))
    if drawings:
        files = []
        os.makedirs(os.path.join(out, "draw"), exist_ok=True)
        for f in drawings:                                   # keep a copy of the given drawings with the run
            src = f if isinstance(f, str) else f.name; dst = os.path.join(out, "draw", os.path.basename(src))
            shutil.copy(src, dst); files.append(dst)
    elif photo:
        if not styles: raise gr.Error("Pick at least one style.")
        if not ((key or "").strip() or os.environ.get("OPENROUTER_API_KEY")):
            raise gr.Error("Enter your OpenRouter API key (or set OPENROUTER_API_KEY), or upload your own drawings.")
        files = []; seeds = list(range(int(n_seeds))); total = len(styles) * len(seeds); k = 0
        progress(0.02, desc="Sending the photo to the drawing model…")
        for st in styles:                                    # one drawing at a time so each one shows (and is saved) at once
            for sd in seeds:
                progress(0.02 + 0.48 * k / total, desc=f"Drawing {k + 1} of {total} ({st}, seed {sd})")
                try:
                    files += draw(photo, os.path.join(out, "draw"), [st], [sd], key=(key or "").strip() or None, log=log)
                except RuntimeError as e:
                    raise gr.Error(str(e))
                k += 1
                yield view([(f, "drawing: " + os.path.splitext(os.path.basename(f))[0]) for f in files])
        if not files: raise gr.Error("No drawing came back: " + " | ".join(logs[-2:]))
    else:
        raise gr.Error("Upload a photo, or your own drawings.")
    base, span = (0.5, 0.48) if not drawings else (0.02, 0.96)
    res, files = [], sorted(files)
    yield view([(g, "drawing (plate coming): " + os.path.splitext(os.path.basename(g))[0]) for g in files])
    for k, f in enumerate(files):
        nm = os.path.splitext(os.path.basename(f))[0]
        sub = lambda fr, msg, k=k, nm=nm: progress(base + span * (k + fr) / len(files), desc=f"Plate {k + 1} of {len(files)} ({nm}): {msg}")
        r = convert_one(f, out, float(d), float(thk), log=log, sub=sub)
        if r: res.append(r)
        done = {os.path.splitext(os.path.basename(x["dxf"]))[0].split("_D")[0] for x in res}
        items = [(x["preview"], f"{i + 1}. {x['name']}" + ("" if x["ok"] else " (FAILED CHECKS)")) for i, x in enumerate(res)]
        items += [(g, "drawing (plate coming): " + os.path.splitext(os.path.basename(g))[0]) for g in files[k + 1:]]
        yield view(items, [x["dxf"] for x in res if x["ok"]])
    progress(0.99, desc="Packing the DXFs…")
    sheet_png, zp = finish(res, out)
    log(f"Done: {sum(r['ok'] for r in res)}/{len(res)} plates passed. Folder: {out}")
    yield view([(x["preview"], f"{i + 1}. {x['name']}" + ("" if x["ok"] else " (FAILED CHECKS)")) for i, x in enumerate(res)],
               [zp] + [x["dxf"] for x in res if x["ok"]])

with gr.Blocks(title="Laser portrait plates · LIT") as app:
    gr.HTML(TOP, elem_classes="lit-html"); gr.HTML(HERO, elem_classes="lit-html")
    with gr.Row(equal_height=False):
        with gr.Column(scale=1, elem_classes="lit-card"):
            photo = gr.Image(type="filepath", label="Face photo (plain background works best)")
            styles = gr.CheckboxGroup(["sten", "comic"], value=["sten", "comic"], label="Styles")
            n_seeds = gr.Slider(1, 6, value=4, step=1, label="Drawings per style")
            key = gr.Textbox(type="password", label="OpenRouter API key", info="Kept in memory for this run only. Or set OPENROUTER_API_KEY.")
            with gr.Accordion("Already have drawings? (Kaggle / local GPU)", open=False):
                drawings = gr.File(file_count="multiple", file_types=["image"], label="Drawings (no API key needed)")
            with gr.Row():
                d = gr.Number(value=300, label="Plate diameter (mm)", elem_classes="lit-num"); thk = gr.Number(value=1.0, label="Sheet thickness (mm)", elem_classes="lit-num")
            go = gr.Button("Make plates", variant="primary", size="lg")
        with gr.Column(scale=2, elem_classes="lit-card"):
            gr.HTML('<div class="lit-legend">All plates, unranked<i style="background:#16191D"></i>steel<i style="background:#fff"></i>cut away</div>')
            gal = gr.Gallery(show_label=False, columns=3, height=640, object_fit="contain")
            files = gr.File(label="Downloads: zip of all passing DXFs + each DXF", file_count="multiple")
            logbox = gr.Textbox(label="Log", lines=6)
    gr.HTML(FOOT, elem_classes="lit-html")
    # lock the button while running (no double runs), one progress bar on the gallery, busy state with delay + minimum time
    ev = go.click(lambda: gr.update(interactive=False, value="Making plates…"), None, go, js=BUSY_ON, queue=False)
    ev = ev.then(_run, [photo, drawings, styles, n_seeds, d, thk, key], [gal, files, logbox], show_progress_on=[gal])
    reset = lambda: gr.update(interactive=True, value="Make plates")
    ev.success(reset, None, go, js=BUSY_OFF, queue=False)            # finished
    ev.failure(reset, None, go, js=BUSY_OFF, queue=False)            # error (e.g. no photo): never leave the app looking stuck

def main():
    os.makedirs(runs_base(), exist_ok=True)
    kw = dict(server_name=os.environ.get("LPP_HOST", "127.0.0.1"), server_port=int(os.environ.get("LPP_PORT", 7860)),
              allowed_paths=[runs_base()])      # results live in ~/lpp_runs, outside Gradio's default folders
    lp = inspect.signature(app.launch).parameters
    if "theme" in lp: kw.update(theme=_theme(), css=CSS)                 # Gradio 6+
    else: app.theme, app.css = _theme(), CSS                            # Gradio 4/5
    if "favicon_path" in lp: kw["favicon_path"] = os.path.join(HERE, sponsor.LOGO)
    app.launch(**kw)

if __name__ == "__main__":
    main()
