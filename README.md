# laser-portrait-plates

**Face photo → line-art drawing → one-piece steel portrait plate → DXF (LINE/ARC only) for a fibre laser.**

![photo to plate](paper/figures/fig1_pipeline.png)

* Ink becomes steel: the plate reads on any wall. One connected piece, nothing drops out.
* DXF R12 in mm, **LINE and ARC only**, few entities, tangent arcs: friendly to shop CNC controllers.
* You get **several plates, shown unranked**: you pick one. A CAD designer may touch it up for a few minutes.
* Drawing model: **FLUX.2 [klein] 4B** (Apache-2.0), through a hosted API, a free Kaggle GPU, or your own GPU.

Read the research paper: [`paper/PAPER.md`](paper/PAPER.md).

## Install

Python 3.10–3.12:

```bash
git clone https://github.com/YassineBenSaid329/laser-portrait-plates
cd laser-portrait-plates
pip install -e ".[gui,potrace]"  # drop gui for the command line only; see Licences about potrace
```

## Use

### Web app

```bash
lpp-gui                           # opens http://127.0.0.1:7860
```

Upload a photo, choose the styles and how many drawings per style, enter your OpenRouter key (kept in memory
only), press **Make plates**. You get every plate on screen and a zip of the DXFs. Already have drawings?
Open *"Already have drawings?"* and upload them instead: no key needed.

### Command line

```bash
export OPENROUTER_API_KEY=sk-or-...        # Windows PowerShell: $env:OPENROUTER_API_KEY="sk-or-..."
lpp run photo.jpg out/ --styles sten,comic --seeds 0,1,2,3 --d 300 --thk 1
```

* `out/SHEET.png`: all plates, unranked (black = steel, white = cut away). Pick one.
* `out/plates/*.dxf`: one DXF per plate that passed every check (failed ones are marked `_FAILED`).
* `out/plates_dxf.zip`: all passing DXFs and the sheet.

Drawings from somewhere else (Kaggle, a local GPU, your own artist):

```bash
lpp convert my_drawings/ out/ --d 300 --thk 1
```

### Free GPU on Kaggle (no API key)

Open [`notebooks/kaggle_draw_and_convert.ipynb`](notebooks/kaggle_draw_and_convert.ipynb) on Kaggle, turn on
*GPU T4 x2* and *Internet*, add your photo as an input, *Run All*. About 2–3 minutes per drawing. Download
`plates.zip` (drawings, plates, DXFs, sheet).

### Your own GPU

FLUX.2 [klein] 4B needs about 13 GB of VRAM (RTX 3090 / 4070 class or better); with CPU offload it also runs
on a 16 GB T4. Run the notebook's cells 3–4 locally to make drawings, then `lpp convert`.

## API key and cost

The hosted drawing step uses [OpenRouter](https://openrouter.ai): about US$0.015 and 4 s per drawing, so a
typical run (4 drawings × 2 styles) costs about US$0.12. **The key is only read from the
`OPENROUTER_API_KEY` environment variable or typed into the app; it is never written to disk.** Never commit
a key; give it a spending limit.

## Options

| option | default | meaning |
|---|---|---|
| `--d` | 300 | plate diameter, mm (frame ring 9 mm) |
| `--thk` | 1.0 | sheet thickness, mm; web ≥ max(1.2, 1.2×thk), hole ≥ max(0.7, 0.7×thk) |
| `--styles` | sten,comic | `sten` (stencil) and/or `comic` (comic ink) |
| `--seeds` | 0,1,2,3 | one drawing per seed and style |
| `--spike` | 2.2 | trim hair/beard bristles thinner than this (mm) |

Holes smaller than the sheet thickness need your laser's small-hole cutting condition.

## How it works

`faces.py` (YuNet, MIT) finds the face; `draw_api.py` asks FLUX.2 [klein] for the drawing; `head.py` keeps
the head, beard and neck; `ink2plate.py` turns ink into steel: removes lash ticks, keeps small curves only when
they have a mirror partner across the face, widens strokes to the minimum web, closes too-narrow slots and joins
every loose stroke by **continuing it from its end** until it touches another line; `arcfit.py` traces the
outline (Potrace) and fits tangent arcs and lines; `verify.py`, `dropcheck.py` and `cutstats.py` check every
DXF. Details and measurements: [the paper](paper/PAPER.md).

## Examples

`examples/`: the author's photo, two drawings (sten, comic) and their DXFs/previews.

## Licences

* Code: MIT ([LICENSE](LICENSE)).
* FLUX.2 [klein] 4B: Apache-2.0 (Black Forest Labs). Hosted use follows the provider's terms.
* YuNet face detector (`lpp/models/`): MIT, OpenCV Zoo ([notice](lpp/models/LICENSE_YUNET.txt)).
* Potrace via `potracer` (GPL-2.0+): an **optional** extra (`[potrace]`), not bundled. With it the outline is
  smoother and the DXF has about 20 % fewer entities (475 vs 597 on the sten example); without it a built-in
  tracer is used and every check still passes.
* The example photo is the author's own and is shared for demonstration only: please don't reuse it.

## Status

Version 1 (November 2026). Research continues: stroke-graph joining, other drawing approaches, more
materials. Issues and ideas are welcome.
