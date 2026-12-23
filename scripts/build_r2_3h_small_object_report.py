# -*- coding: utf-8 -*-
"""build_r2_3h_small_object_report.py — report + example sheets for repeat2 3h 5–100 px screening."""
from __future__ import annotations
import os, shutil, sys
import numpy as np, pandas as pd, tifffile, cv2
from scipy import ndimage as ndi
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fumehood20_combined_outlier_report as oldrep
from md_to_docx import md_to_docx

DS = oldrep.DS
OUT = 'E:/LabToolbox/output/r2_3h_small_object_audit_20261222'
DSOUT = os.path.join(DS, 'r2_3h_small_object_audit_20261222')
MIRROR = 'E:/LabToolbox/output/r2_3h_small_object_audit_20261222'
PERSONAL = 'F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/LIVE-DEAD_r2_3h_small_object_audit_20261222'
STEM = 'r2_3h_small_object_screening_20261222'
FEAT = os.path.join(OUT, 'r2_3h_small_object_features_v3.csv')
SCREEN = os.path.join(OUT, 'r2_3h_small_object_screening.csv')
CAT_COL = {'high_confidence_candidate': '#2e7d32', 'probable_background_artifact': '#c62828', 'ambiguous_review': '#f9a825'}


def readc(p, ch):
    a = tifffile.imread(p)
    pref = 1 if ch == 'g' else 0
    c = a if a.ndim == 2 else (a[..., pref] if a[..., pref].max() > 0 else a[..., int(np.argmax([a[..., i].max() for i in range(a.shape[-1])]))])
    return np.ascontiguousarray(c.astype(np.uint8))


def build_examples(fld, ch, df, out_png):
    c = readc(os.path.join(DS, 'repeat 2', '3h', f'{ch}{fld}.tif'), ch)
    mode = int(np.bincount(c.ravel(), minlength=256).argmax())
    lab, n = ndi.label(c >= mode + 40, structure=np.ones((3, 3), dtype=int))
    objs = ndi.find_objects(lab)
    vmax = max(60.0, float(np.percentile(c, 99.7)))
    cat_order = ['high_confidence_candidate', 'ambiguous_review', 'probable_background_artifact']
    labels = {'high_confidence_candidate': 'High-confidence bacterial candidate', 'ambiguous_review': 'Ambiguous (review)', 'probable_background_artifact': 'Probable background artifact'}
    ncol = 8
    fig, axes = plt.subplots(3, ncol, figsize=(ncol * 1.45, 3 * 1.75))
    axes = np.atleast_2d(axes)
    tile = 36
    for ri, cat in enumerate(cat_order):
        sub = df[df.screen_category == cat]
        if len(sub) > ncol:
            sub = sub.sample(n=ncol, random_state=42)
        for ci in range(ncol):
            ax = axes[ri, ci]; ax.axis('off')
            if ci >= len(sub):
                ax.set_title('—', fontsize=6); continue
            r = sub.iloc[ci]
            sl = objs[int(r.label) - 1]
            cy = int(round(r.cy)); cx = int(round(r.cx))
            y0 = max(0, cy - tile // 2); x0 = max(0, cx - tile // 2)
            crop = c[y0:y0 + tile, x0:x0 + tile]
            ax.imshow(crop, cmap='gray', vmin=0, vmax=vmax, interpolation='nearest')
            m = (lab[sl] == int(r.label)).astype(np.uint8)
            cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in cnts:
                pts = cnt[:, 0, :].astype(float)
                ax.plot(pts[:, 0] + sl[1].start - x0, pts[:, 1] + sl[0].start - y0, color='#00e5ff', lw=0.7)
            ax.set_title(f"#{int(r.label)} A{int(r.area)} I{int(r.meanI)}\nc{int(r.contrast_mean)} s{r.snr_mean:.1f}", fontsize=5.6, pad=1.5, color=CAT_COL[cat])
        axes[ri, 0].text(-0.20, 0.5, labels[cat], transform=axes[ri, 0].transAxes, rotation=90, va='center', ha='right', fontsize=7.2, color=CAT_COL[cat])
    fig.suptitle(f'R2 3h f{fld} {"green" if ch == "g" else "red"} — 5–100 px screening examples (raw display; cyan = component outline)', fontsize=9.5)
    fig.tight_layout(rect=(0.10, 0, 1, 0.93), pad=0.3, h_pad=0.6)
    fig.savefig(out_png, dpi=160)
    plt.close(fig)


def main():
    df = pd.read_csv(OUT + '/r2_3h_small_object_screening.csv' if os.path.exists(OUT + '/r2_3h_small_object_screening.csv') else SCREEN)
    # regenerate screening CSV and ensure columns present
    feat = pd.read_csv(FEAT)
    hc = (feat.contrast_mean >= 30) & (feat.snr_mean >= 5) & (feat.contrast_max >= 40) & (feat.solidity_px >= 0.75) & (feat.aspect_ratio <= 3.5)
    art = (feat.contrast_mean < 20) & (feat.snr_mean < 3)
    feat['screen_category'] = np.where(hc, 'high_confidence_candidate', np.where(art, 'probable_background_artifact', 'ambiguous_review'))
    feat.to_csv(SCREEN, index=False, encoding='utf-8-sig')
    df = feat
    for fld, ch in ((1, 'g'), (4, 'r'), (5, 'r')):
        sub = df[(df.field == fld) & (df.channel == ch)].copy()
        build_examples(fld, ch, sub, os.path.join(OUT, f'examples_f{fld}{ch}_screen.png'))
    # summary table
    tab = pd.crosstab([df.field, df.channel], df.screen_category)
    for col in ('high_confidence_candidate', 'ambiguous_review', 'probable_background_artifact'):
        if col not in tab.columns: tab[col] = 0
    tab = tab.reset_index()
    tab['total'] = tab['high_confidence_candidate'] + tab['ambiguous_review'] + tab['probable_background_artifact']
    tab['hc_pct'] = (tab['high_confidence_candidate'] / tab['total'] * 100).round(1)
    tab.to_csv(os.path.join(OUT, 'r2_3h_small_object_screening_summary.csv'), index=False, encoding='utf-8-sig')
    os.makedirs(DSOUT, exist_ok=True); os.makedirs(PERSONAL, exist_ok=True)
    for fn in os.listdir(OUT):
        if os.path.isfile(os.path.join(OUT, fn)):
            shutil.copy2(os.path.join(OUT, fn), os.path.join(DSOUT, fn))
            shutil.copy2(os.path.join(OUT, fn), os.path.join(PERSONAL, fn))
    # markdown report
    L = []; A = L.append
    A('# Repeat 2 · 3 h — 5–100 px small-object audit and provisional screening')
    A('')
    A('22 December 2026 · ASTRA visual teaching + quantitative feature screening · **preliminary; final counts not changed**')
    A('')
    A('## Problem')
    A('')
    A('The current 2026-12-22 pipeline counts every 5–100 px threshold component (threshold = channel histogram mode + '
      '40, 8-connected) as one bacterium. In repeat 2 · 3 h the small-object counts are high and field-dependent: '
      'field 1 green **310** small objects (foreground 12.2%, median mean intensity 43.4), field 2 green 137, field 5 '
      'green 98, field 4 red 111, field 5 red 204 (foreground 4.3%); field 3 red 305 is already excluded from analysis. '
      'Visual inspection shows many of these are not bacteria: diffuse fluorescent background fragments, near-threshold '
      'granular noise, fragments of larger structures, irregular/streak-like objects, and unresolved/touching clusters.')
    A('')
    A('## What ASTRA taught (11 images inspected)')
    A('')
    A('ASTRA (GPT-6.3 Astra, effort low) inspected the raw overview, raw and contrast-enhanced component montages for '
      'f1 green, f2 green, f4 red and f5 red, plus 7 h reference montages, and read the component-feature CSV. Its '
      'teaching points:')
    A('')
    A('* **Diffuse-background fragments (dominant in f1 green):** the surrounding background is already fluorescent; '
      'the outlined island is only a slightly brighter part of a larger cloud, with no independent boundary and gradual '
      'brightness change. Ignore the cyan outline: if no distinct object can be located without it, the segmentation '
      'alone is weak evidence.')
    A('* **Near-threshold noise:** tiny (often 5–20 px) weak islands with no distinct bright centre, numerous similar '
      'fluctuations nearby; they can look deceptively convincing after contrast stretching, so always check raw display.')
    A('* **Fragments of larger structures:** a small component attached to or beside a brighter mass, or several '
      'components along one continuous feature; thresholding breaks one structure into multiple islands.')
    A('* **Filamentary/irregular structures:** narrow streaks, bent/branched fragments, uneven width; a real rod can be '
      'elongated, but it should have a compact body, consistent width and identifiable boundaries.')
    A('* **Unresolved clusters/touching puncta:** bright objects with two or more intensity centres; the current rule can '
      'overcount background fragments and undercount merged cells simultaneously.')
    A('')
    A('**Convincing bacterial punctum:** round, oval or short rod; distinct bright core; recognisable intensity falloff '
      'around most of the perimeter; often on a darker, relatively uniform background; independently visible in raw '
      'display; spatially distinct from larger structures. Aspect ratio alone performs poorly (median aspect ratio is '
      'about 1.7 in both the problematic f1 green and the cleaner f4 red).')
    A('')
    A('## Features and provisional screening rule')
    A('')
    A('Following ASTRA, segmentation was kept as candidate generation and a second-stage screen was computed per '
      'component: corrected pixel-based solidity (object pixels / filled convex hull pixels), aspect ratio, local ring '
      'median/MAD using the immediate 2–3 px ring, **local mean contrast** (component mean − ring median), **local SNR** '
      '(contrast / max(ring MAD, 3)), peak contrast, top-25% core contrast, Laplacian and gradient sharpness, threshold '
      'persistence at T+10 and T+20, local peak count, and wide-annulus foreground contamination. ASTRA’s starting '
      'criteria were used:')
    A('')
    A('* **High-confidence bacterial candidate:** `contrast_mean ≥ 30` AND `snr_mean ≥ 5` AND `contrast_max ≥ 40` AND '
      '`solidity_px ≥ 0.75` AND `aspect_ratio ≤ 3.5`;')
    A('* **Probable background artifact:** `contrast_mean < 20` AND `snr_mean < 3`;')
    A('* **Ambiguous / review:** everything else. These thresholds are provisional and scale-specific; no human ground '
      'truth labels exist yet.')
    A('')
    A('## Screening results (counts of 5–100 px components)')
    A('')
    A('| Field | Channel | Current small count | High-confidence candidate | Probable background artifact | Ambiguous / review | High-confidence % |')
    A('|---|---|---|---|---|---|---|')
    for _, r in tab.iterrows():
        A(f"| {int(r.field)} | {'Green' if r.channel == 'g' else 'Red'} | {int(r.total)} | "
          f"{int(r.high_confidence_candidate)} | {int(r.probable_background_artifact)} | {int(r.ambiguous_review)} | {r.hc_pct:.1f}% |")
    A('')
    A('* Field 1 green (the most obviously contaminated field) drops from **310** small counts to **18** high-confidence '
      'candidates (5.8%), with **140 (45.2%)** flagged as probable background artifacts and 152 ambiguous. '
      'ASTRA noted 59.7% of f1 green components have local contrast below 20.')
    A('* Field 4 red (visually cleaner puncta) retains **95/111 (85.6%)** high-confidence candidates with **0** '
      'probable background artifacts; field 5 red retains 118/204 (57.8%), with 21 artifacts and 65 ambiguous.')
    A('* Green fields 2 and 5 retain only 52/137 (38.0%) and 24/98 (24.5%) high-confidence candidates — many green '
      'objects are dim/weak; these may include genuine dim bacteria and must not be automatically discarded. '
      'The provisional rule can remove far more green than red objects, which would bias the estimated live fraction; '
      'this is a key reason not to apply it to final counts yet.')
    A('')
    A('## Example screening sheets (raw display; cyan outline = 5–100 px component)')
    A('')
    A('![Field 1 green examples.](examples_f1g_screen.png)')
    A('')
    A('![Field 4 red examples.](examples_f4r_screen.png)')
    A('')
    A('![Field 5 red examples.](examples_f5r_screen.png)')
    A('')
    A('## Limits and next steps')
    A('')
    A('* No human ground-truth labels yet; thresholds were selected from ASTRA’s visual review and feature distributions, '
      'not calibrated on labelled objects. ASTRA recommends labelling a stratified sample of 600–1,000 candidates '
      '(labels: single / cluster / background / fragment / uncertain), double-labelling at least 20%, then comparing '
      'this simple rule with logistic regression or gradient-boosted trees using field-level held-out splits.')
    A('* A 5–10 px component contains very few foreground pixels; whole-image or crop vision models cannot recover missing '
      'optical information and may overinterpret contrast-enhanced noise. ASTRA judged whole-image vision useful for '
      'field-level haze/quality assessment, not individual 5–100 px classification.')
    A('* **No final report counts were changed.** The current report still uses the raw 5–100 px counts (plus automated '
      '>100 px vision and manual review of repeat 2 · 7 h). The screening table, per-component feature CSV and example '
      'sheets are provided so we can validate the rule and decide whether to introduce a second-stage filter.')
    A('')
    md = '\n'.join(L) + '\n'
    md_path = os.path.join(OUT, STEM + '.md')
    with open(md_path, 'w', encoding='utf-8') as fh: fh.write(md)
    docx_path = os.path.join(OUT, STEM + '.docx')
    md_to_docx(md_path, docx_path, title=None)
    pdf_path = os.path.join(OUT, STEM + '.pdf')
    oldrep.to_pdf(docx_path, pdf_path)
    for d in (DSOUT, PERSONAL):
        for p in [md_path, docx_path, pdf_path,
                  os.path.join(OUT, 'examples_f1g_screen.png'), os.path.join(OUT, 'examples_f4r_screen.png'),
                  os.path.join(OUT, 'examples_f5r_screen.png'),
                  os.path.join(OUT, 'r2_3h_small_object_screening.csv'),
                  os.path.join(OUT, 'r2_3h_small_object_features_v3.csv'),
                  os.path.join(OUT, 'r2_3h_small_object_screening_summary.csv'),
                  os.path.join(OUT, 'r2_3h_raw_overview.png')]:
            if os.path.exists(p): shutil.copy2(p, os.path.join(d, os.path.basename(p)))
    print('saved', pdf_path)


if __name__ == '__main__':
    main()
