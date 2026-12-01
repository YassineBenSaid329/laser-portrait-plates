# From Face Photo to One-Piece Steel Portrait: an Automatic Line-Art-to-Laser Pipeline

**Mohamed Yassine Ben Said** — with Claude (Anthropic) as research and engineering assistant
Version 1.0 — November 2026 — code: `laser-portrait-plates` (MIT)
Official sponsor: **[Laser Industriel Tunisien (LIT)](https://laserindustrieltunisien.tn/)**

---

## Abstract

We describe a fully automatic pipeline that turns one face photo into a decorative steel portrait plate,
ready for a fibre laser: a single connected piece of sheet metal whose DXF contains only LINE and ARC
entities. An open image model (FLUX.2 [klein] 4B, Apache-2.0) redraws the photo as bold black-and-white line
art; a conversion stage then makes that drawing manufacturable — the ink becomes the steel, strokes are
widened to the minimum web, slots narrower than the smallest cuttable hole are closed, every loose stroke is
joined to the plate, and the outline is fitted with tangent arcs to keep the controller's entity count low.
The core finding of this version is that **most of the visible "noise" on early plates came from the
conversion, not from the drawing model**: shortest-path bridges started from the middle of strokes, and
short secondary strokes became hard, blunt dashes. Joining loose strokes from their *ends along their own
tangent* (stroke continuation), and keeping secondary strokes only when they have a mirror partner across the
face axis, gives plates that keep the drawing's curves with 3–8 bridges per plate. On a test batch, all 8 of
8 plates passed every check (one piece, closed loops, no drop-outs, LINE/ARC only), with 488–670 entities
and 4.6–5.1 m of cut per Ø300 mm plate. The result is a picking workflow: the tool produces several plates,
shown unranked, a person picks one, and a CAD designer may spend a few minutes touching it up.

![Pipeline](figures/fig1_pipeline.png)
*Figure 1. Photo → FLUX.2 [klein] drawing ("sten" style) → steel plate, Ø300 mm, 1 mm sheet. Black = steel, white = cut away.*

---

## 1. Problem

A portrait plate is cut from one sheet. Three constraints separate it from a printed picture:

1. **One piece.** Every island of metal must be connected to the frame; anything enclosed by a cut
   falls out. In a portrait, eyes, nostrils, eyebrows and loose strokes are all islands.
2. **Minimum feature sizes.** A web of steel narrower than ~1.2× the sheet thickness warps or burns; a
   slot narrower than the kerf cannot be cut. For 1 mm steel we use web ≥ 1.2 mm and hole ≥ 0.7 mm
   (small holes below the sheet thickness need a dedicated small-hole cutting condition on the laser).
3. **Machine-friendly geometry.** The CNC slows down at every junction between entities and runs
   corner control at every corner sharper than a threshold, so the DXF should have few entities,
   no tiny segments and tangent-continuous arcs. Many shop controllers accept only LINE and ARC.

And one human constraint: the plate must still look like the person. We measure likeness as the cosine
similarity between face embeddings (ArcFace) of the photo and of the rendered plate. Calibration: the same
person photographed twice scores 0.87–0.98, unrelated people ≈ 0, and a professional hand-made stencil
against its owner 0.64. We use the score to *study* methods, not to choose for the customer.

## 2. Related work

**Stencil bridges.** Bronson, Rheingans and Olano [1] create stencils for sheet metal by minimising error:
a bridge's cost combines image error, length (L^a with 1 < a < 2), the curvature of the island border
(avoid joining at curved spots) and local variance; islands are joined by a minimum spanning tree and a
bridge's width follows the *smaller* island. Holly [2] designs stencils from strokes, keeping a margin
around each stroke. Kompatscher [3] places bridges that preserve appearance by starting them at contour
ends and following the tangents, never accepting a bridge longer than the smaller shape it joins (maximum
weighted matching).

**Line-art connectivity.** Gap closing in illustration tools extends a dangling stroke end along the
direction of its last few points until it meets another stroke; Yin et al. [4] learn which endpoints a viewer
perceives as connected. Laser-cut "flow-line" wall art is built from lines that run into each other, so a
line that continues until it touches its neighbour reads as intentional.

**Symmetry.** Mitra et al. [5] symmetrise shapes by minimal deformation rather than by copying one half;
drawing-assistance systems place a vertical symmetry axis on a face from landmarks and use the mirror side
when one side lacks edges [6].

**Tracing and models.** Potrace [7] traces bitmaps into smooth Bézier outlines. FLUX.2 [klein] 4B [8] is a
compact rectified-flow image model that supports image editing from a reference image, released under
Apache-2.0. YuNet [9] (MIT) gives a face box and 5 landmarks. ArcFace [10] provides the likeness embeddings.

## 3. Pipeline

```
photo ─► face crop 768 px ─► FLUX.2 [klein] 4B (style prompt, 4 steps, guidance 1.0)
      ─► head only (white below the neck, square crop around the head)
      ─► ink → steel raster (ink2plate) ─► Potrace + LINE/ARC fit (arcfit)
      ─► checks (verify, dropcheck, cutstats) ─► all plates on one sheet, unranked ─► person picks
```

### 3.1 Drawing

The photo is cropped to a square of 1.8× the face box around the head (YuNet), resized to 768 px and sent with
a style prompt. Two styles survived the study: **sten** (stencil: solid black hair and beard, white skin, bold
outlines) and **comic** (high-contrast comic ink). Both prompts ask for the real eye shape, bold even strokes
(never hairline-thin), no hatching, a simple neck and pure white below it. The model runs either on a hosted API
(about 4 s and US$0.015 per drawing) or on a free Kaggle T4 GPU (about 2–3 min per drawing; 1024 px runs out of
memory, so 768 px is used everywhere). With the same settings (768 px, 4 steps, guidance 1.0) the two are
statistically equivalent on our batches: mean plate likeness, comic 0.656 (Kaggle) vs 0.650 (API), sten 0.655
vs 0.652. The API does not reproduce a seed exactly, so individual drawings differ; batches do not.

Earlier versions used dedicated portrait-drawing GANs (QMUPD, APDrawing-style) and photo stencils (face parsing
+ thresholding). They produced generic, cluttered features; the instruction-following editor was the step
change in likeness.

### 3.2 Ink becomes steel

We tried both readings of a drawing. *Line = cut* (ink lines are cut out, held by breaks) loses most of the
face once breaks are added. *Ink = steel* (the drawing itself is the metal) keeps the picture and reads on any
wall; it is the V1 choice. The drawing is scaled to cover the disc so neck and shoulder lines run into the
frame ring (9 mm), blurred by 0.25 mm and thresholded. Then:

1. **Tick removal.** Thin protrusions shorter than 2.5 mm attached to a stroke (eyelashes, bristles) are
   removed; isolated thin bits shorter than 8 mm are dropped. Hair and beard bristles thinner than 2.2 mm are
   trimmed only on large shapes, so long thin lines (face outline, ears) survive.
2. **Symmetry filter** (Section 4.2).
3. **Widening and slot closing.** Strokes are widened to the minimum web (1.2 mm); white slots narrower than
   the minimum hole (0.7 mm) are closed; specks under 2 mm² are dropped.
4. **Stroke continuation** (Section 4.1), then a shortest-path fallback for what is left.
5. A final clearance pass guarantees one piece.

### 3.3 Geometry for the machine

The metal outline is traced with Potrace (smooth Bézier curves) and fitted greedily with tangent arcs and
lines at 0.15 mm tolerance. Compared with fitting the raster contour directly, this halves the entity count
for the same geometry (≈1220 → ≈700 on an early plate) and removes most tiny segments. The frame is two 180°
arcs. Output: DXF R12, millimetres, layers OUTER/INNER, LINE and ARC only.

### 3.4 Checks

Every DXF is checked independently of the code that made it: entity types ⊆ {LINE, ARC}; all loops closed and
valid; exactly one metal piece; no cut loop nested inside another (a loop inside a loop is a piece that would
drop out — the one-piece raster test alone can miss this); plus machine statistics (entities, entities
shorter than 0.5 mm, corners sharper than 30°, cut length). Plates that fail are kept but marked.

## 4. What made the difference

### 4.1 Diagnose the conversion before blaming the model

A designer's verdict on early plates was that the bridges were *forced* and that likeness was lost "more than
the numbers say". Comparing, zone by zone, *drawing | plate | what the conversion changed* (Figure 2) showed
that drawings judged noisy were in fact as clean as drawings judged clean. The conversion created the noise:

* **Short loose strokes became hard dashes.** In the drawing an eye-bag line is thin and tapered; in steel it
  is blunt and as heavy as the eye outline.
* **Bridges from the middle of a stroke.** The shortest white crossing from anywhere on a loose stroke
  produced Y and zig-zag shapes under the eyes.
* **Fusing.** Lashes and close parallel strokes merged into lumps once widened and once narrow slots closed.

Stroke darkness was not a useful signal (those strokes are pure black); stroke width and length were.

![Diagnosis](figures/fig2_conversion_diagnosis.png)
*Figure 2. Eye zone, old conversion. Left: drawing. Middle: plate. Right: grey = added by widening,
red = added bridge, blue = removed.*

**Stroke continuation.** Following [3] and gap-closing practice, each loose piece is now joined from one of
its skeleton *ends*: we march from the end along the end tangent, bending with the end's curvature (radius
≥ 6 mm), or straight, for at most min(8 mm, 0.6 × piece size), and take the shortest path that meets other
metal. The join is drawn at web width and reads as the line carrying on. Only what cannot be joined this way
falls back to a shortest-path bridge, and a thin piece whose bridge would be long compared with the piece is
dropped instead.

### 4.2 Symmetry decides which small curves to keep

Dropping every short secondary stroke gave the cleanest plates but removed curves the designer valued (the
"( )" beside the nose bridge, cheek curves). The designer's rule — *many asymmetric curves are noise; clean
and reduce them while keeping details, and make it roughly symmetric* — became the filter:

1. Face axis from YuNet landmarks: perpendicular to the eye line, through the mean of eye-centre, nose and
   mouth-centre.
2. Only secondary strokes are tested (area < 60 mm², width < 2 mm); main features (eyes, brows, nose, mouth,
   hair, beard) are never changed, because a face's real asymmetry carries likeness [5].
3. Always kept: strokes on the axis (< 6 mm), in the nose zone, or long (≥ 30 mm).
4. Otherwise the stroke's skeleton is mirrored; it is kept if ≥ 40 % of the mirrored points fall within
   2.5 mm of a secondary stroke on the other side (fragments count; large features do not).
5. Two-way rule: a stroke also survives if a stroke on the other side mirrors onto it, so pairs live or die
   together.

![Versions](figures/fig3_conversion_versions.png)
*Figure 3. Same drawings, three conversions. A: shortest-path bridges. C: stroke continuation. D: C + symmetry
filter (V1).*

Bridges per plate fell from 10–19 (A) to 4–10 (D). The likeness score did not separate A, C and D
(0.62–0.64): it is blind to this kind of visual noise, which is why the human stays in the loop.

## 5. Results

**Test batch (V1, Ø300 mm, 1 mm sheet).** Four fresh drawings per style through the hosted API (US$0.12):

| | sten (4) | comic (4) |
|---|---|---|
| plates passing all checks | 4/4 | 4/4 |
| likeness (ArcFace cosine) | 0.607–0.682 | 0.584–0.678 |
| entities per DXF | 488–574 | 578–670 |
| bridges per plate | 3–6 | 5–8 |
| cut length | 4.6–4.9 m | 4.8–5.1 m |

The best sten plate scored 0.682 and the best comic plate 0.678, above the 0.64 of a professional hand-made
stencil. Sten plates are lighter for the machine; comic plates carry more line detail. With the earlier conversion, comparable
steel plates needed about 630 entities and 10–19 bridges.

![Pick sheet](figures/fig4_pick_sheet.png)
*Figure 4. What the person sees: every plate, unranked (sten and comic, 12 plates). Black = steel.*

**Workflow.** Because the automatic scores do not see what a designer sees, V1 shows all plates unranked; the
person picks, and a CAD designer may spend a few minutes touching up the chosen DXF. Generating 4 drawings per
style costs about US$0.12 on the API, or about 20–25 minutes on a free Kaggle GPU.

## 6. Limitations and next steps

* **Strokes that touch a feature.** Under-eye lines drawn right against the lower lid fuse with the eye
  before joining is decided and can still get a fallback bridge. Next: vectorise strokes as centrelines
  first, join on the stroke graph, keep a white margin between near-parallel strokes ([2]) and choose joins
  globally (minimum spanning tree / matching, [1], [3]).
* **Likeness metric.** ArcFace similarity tracks identity, not cleanliness; a perceptual measure of "noise as
  a designer sees it" is open.
* **Prompts must not describe the sitter.** The first public prompts were tuned on one face and named its features
  ("hair and beard", "the same man"): every input, including a child, came back as a bearded man. A second attempt that
  allowed for features ("long hair or a headscarf may fall below the chin", "never add a beard") gave everyone long hair
  and some a beard: naming a feature, even to exclude it, plants it. V1.0.1 prompts describe only the style and ask to keep
  the exact person; they are checked on four different faces before each release.
* **Seeds.** Hosted APIs do not reproduce a seed; the answer is a few drawings per style and a human pick.
* **One machine, one material so far.** Limits are set for 1 mm mild steel on a fibre laser; other
  thicknesses scale the web and hole limits but are not yet validated by cutting tests.
* **Licences.** The drawing model is Apache-2.0 and the face detector MIT. The optional likeness judge uses
  insightface models, which are for non-commercial research only.

## 7. Reproducibility

`lpp run photo.jpg out/` (API) or `lpp convert drawings/ out/` (drawings from Kaggle or a local GPU), or the
web app `lpp-gui`. The Kaggle notebook in `notebooks/` produces drawings and plates on a free GPU without any
API key. All plates in this paper were produced with the released code; the examples folder holds the input
photo (the author's), two drawings and their DXFs.

## Acknowledgements

This work is sponsored by **[Laser Industriel Tunisien (LIT)](https://laserindustrieltunisien.tn/)** (Sousse, Tunisia), whose production constraints (one-piece plates, minimum
webs and holes for thin steel, controller-friendly DXF) shaped the method, and whose designer feedback on early plates led
to the conversion study in Section 4.

## References

1. J. Bronson, P. Rheingans, M. Olano. *Semi-Automatic Stencil Creation through Error Minimization.* NPAR 2008.
2. Y. Igarashi, T. Igarashi. *Holly: A Drawing Editor for Designing Stencils.* IEEE CG&A 30(4), 2010.
3. M. Kompatscher. *Automatic Gradient-Preserving Stencilization of Raster Images.* Bachelor thesis, TU Wien, 2021.
4. J. Yin et al. *Detecting Viewer-Perceived Intended Vector Sketch Connectivity.* ACM TOG (SIGGRAPH) 2022.
5. N. J. Mitra, L. Guibas, M. Pauly. *Symmetrization.* ACM TOG (SIGGRAPH) 2007.
6. Adobe Inc. *Providing drawing assistance using feature detection and semantic labeling.* US Patent 9,495,581.
7. P. Selinger. *Potrace: a polygon-based tracing algorithm.* 2003.
8. Black Forest Labs. *FLUX.2 [klein]: Towards Interactive Visual Intelligence.* 2026 (4B weights, Apache-2.0).
9. W. Wu, H. Peng, S. Yu. *YuNet: A Tiny Millisecond-level Face Detector.* Machine Intelligence Research, 2023.
10. J. Deng, J. Guo, N. Xue, S. Zafeiriou. *ArcFace: Additive Angular Margin Loss for Deep Face Recognition.* CVPR 2019.
