# -*- coding: utf-8 -*-
"""make_fumehood20_5_100_qc.py — per-field raw-vs-annotated QC for the 2026-12-22 5–100 px rule.

For every field and both channels:
  * raw grayscale panel (contrast for display only) side by side with annotated panel;
  * annotated panel: 5–100 px auto components tinted blue; >100 px regions outlined by vision class
    (resolved green, dense orange, artifact red, uncertain gray); vision-AI counted marker points
    (deterministic local-maxima positions; count = primary contribution) as cyan dots.
Outputs:
  <DS>/qc_5_100_vision_20261222/fields/<repeat>_<time>_f<field>_QC.png
  <DS>/qc_5_100_vision_20261222/fumehood20_5_100_vision_QC_20261222.pdf  (one page per field)
  <DS>/fumehood20_5_100_vision_field_counts_20261222.csv
  mirror E:/LabToolbox/output/fumehood20_5_100_vision_qc_20261222/
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import cv2
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common

DS = common.DS_ROOT
ANN = os.path.join(DS, 'fumehood20_vision_gt100_20261222',
                   'fumehood20_vision_gt100_annotations_20261222_art100_500.csv')
IC1 = os.path.join(DS, 'imagej_counts_5_100_vision', 'livedead_raw_counts.csv')
IC2 = os.path.join(DS, 'imagej_counts_5_100_vision_repeat2', 'livedead_raw_counts.csv')
QC_DIR = os.path.join(DS, 'qc_5_100_vision_20261222')
MIRROR = 'E:/LabToolbox/output/fumehood20_5_100_vision_qc_20261222'
MINPX, MAXPX, OFFSET = 5, 100, 40
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
CLASS_COL = {'resolved': '#00e676', 'dense_aggregate': '#ffab00', 'artifact': '#ff5252', 'uncertain': '#9e9e9e'}


def read_channel(path, ch):
    a = tifffile.imread(path)
    if a.ndim == 2:
        c = a
    else:
        pref = 1 if ch == 'g' else 0
        scores = [int(a[..., i].max()) for i in range(a.shape[-1])]
        c = a[..., pref] if (pref < a.shape[-1] and scores[pref] > 0) else a[..., int(np.argmax(scores))]
    return np.ascontiguousarray(c.astype(np.uint8))


def main():
    ann = pd.read_csv(ANN, keep_default_na=False)
    amap = {}
    for _, r in ann.iterrows():
        k = (str(r['repeat']), str(r['time']), int(r['field']), str(r['channel']), int(r['label']))
        amap[k] = r
    raw = {}
    repdirs = {'repeat1': 'repeat 1', 'repeat2': 'repeat 2'}
    for rep_key, rep_dir, ic in (('repeat1', 'repeat 1', IC1), ('repeat2', 'repeat 2', IC2)):
        d = pd.read_csv(ic)
        for _, r in d.iterrows():
            d.at[_, 'repeat_key'] = rep_key
            d.at[_, 'repeat'] = f'Repeat {rep_key[-1]}'
        raw[rep_key] = d
    os.makedirs(os.path.join(QC_DIR, 'fields'), exist_ok=True)
    os.makedirs(MIRROR, exist_ok=True)
    pdf_path = os.path.join(QC_DIR, 'fumehood20_5_100_vision_QC_20261222.pdf')
    summary_rows = []
    with PdfPages(pdf_path) as pdf:
        for rep_key in ('repeat1', 'repeat2'):
            d = raw[rep_key]
            for t in ORDER:
                for _, row in d[d.time == t].sort_values('field').iterrows():
                    fld = int(row['field'])
                    panels = {}
                    for ch in ('g', 'r'):
                        img_path = os.path.join(DS, repdirs[rep_key], row['g_image' if ch == 'g' else 'r_image'])
                        c = read_channel(img_path, ch)
                        mode = int(np.bincount(c.ravel(), minlength=256).argmax())
                        lab, n = ndi.label(c >= mode + OFFSET, structure=np.ones((3, 3), dtype=int))
                        areas = np.bincount(lab.ravel(), minlength=n + 1)
                        small_ids = [i for i in range(1, n + 1) if MINPX <= areas[i] <= MAXPX]
                        big_ids = [i for i in range(1, n + 1) if areas[i] > MAXPX]
                        small_mask = np.isin(lab, small_ids)
                        # big overlays + markers + summaries
                        rgba = np.zeros((c.shape[0], c.shape[1], 4), np.float32)
                        # tint small auto components blue translucent
                        rgba[small_mask, 0] = 0.25; rgba[small_mask, 1] = 0.60; rgba[small_mask, 2] = 1.0; rgba[small_mask, 3] = 0.28
                        markers = []
                        prim_total = 0
                        res_regions = 0
                        for bi in big_ids:
                            k = (rep_key, t, fld, ch, int(bi))
                            if k not in amap:
                                raise KeyError(f'missing annotation {k}')
                            ra = amap[k]
                            if int(ra['area_px']) != int(areas[bi]):
                                raise ValueError(f'area mismatch {k}')
                            sup = str(ra['consensus_superclass'])
                            p = int(ra['primary_contribution'])
                            prim_total += p
                            if p > 0:
                                res_regions += 1
                            mk = json.loads(str(ra['marker_points_json'])) if str(ra['marker_points_json']).strip() else []
                            markers.extend(mk)
                            # draw individual big-region contour onto RGBA overlay (colored by class)
                            comp = (lab == bi).astype(np.uint8)
                            cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                            col = CLASS_COL.get(sup, '#9e9e9e')
                            colrgb = tuple(int(col[i:i+2], 16) for i in (1, 3, 5))
                            lay = np.zeros((c.shape[0], c.shape[1], 3), np.uint8)
                            cv2.drawContours(lay, cnts, -1, colrgb[::-1], 1)
                            mask_line = lay.any(axis=2)
                            rgba[mask_line, :3] = lay[mask_line][:, ::-1] / 255.0
                            rgba[mask_line, 3] = 0.95
                        small_n = int(row[f'{ch}_small_{MINPX}_{MAXPX}'])
                        big_n = int(row[f'{ch}_big_gt{MAXPX}'])
                        assert big_n == len(big_ids), (rep_key, t, fld, ch, big_n, len(big_ids))
                        assert prim_total == int(row[f'{ch}_big_primary']), (rep_key, t, fld, ch, prim_total, row[f'{ch}_big_primary'])
                        assert small_n == len(small_ids), (rep_key, t, fld, ch)
                        panels[ch] = dict(c=c, rgba=rgba, markers=markers, small=small_n,
                                          prim=prim_total, big=big_n, resreg=res_regions,
                                          total=small_n + prim_total)
                        summary_rows.append(dict(repeat=f'Repeat {rep_key[-1]}', time=t, field=fld, channel=ch,
                                                 auto_small_5_100=small_n, big_regions_gt100=big_n,
                                                 vision_resolved_regions=res_regions,
                                                 vision_primary_count=prim_total, total=small_n + prim_total))
                    # figure: 2 rows (G/R) x 2 cols (raw/annotated)
                    fig, axes = plt.subplots(2, 2, figsize=(15.2, 9.6))
                    for ri, ch in enumerate(('g', 'r')):
                        pn = panels[ch]
                        c = pn['c']
                        vm = max(60.0, float(np.percentile(c, 99.7)))
                        axr, axa = axes[ri, 0], axes[ri, 1]
                        axr.imshow(c, cmap='gray', vmin=0, vmax=vm, interpolation='nearest')
                        axr.set_title(f"{'Green (SYTO 9)' if ch == 'g' else 'Red (PI)'} — raw", fontsize=10)
                        axa.imshow(c, cmap='gray', vmin=0, vmax=vm, interpolation='nearest')
                        axa.imshow(pn['rgba'], interpolation='nearest')
                        if pn['markers']:
                            mx = [p[0] for p in pn['markers']]
                            my = [p[1] for p in pn['markers']]
                            axa.scatter(mx, my, s=20, c='#00e5ff', edgecolors='black', linewidths=0.55, zorder=6)
                        axa.set_title(f"{'Green' if ch == 'g' else 'Red'} — annotated: 5–100 px auto {pn['small']} + >100 px vision {pn['prim']} = {pn['total']} "
                                      f"({pn['big']} big regions; {pn['resreg']} resolved)", fontsize=8.6)
                        for ax in (axr, axa):
                            ax.set_xticks([]); ax.set_yticks([])
                            for sp in ax.spines.values():
                                sp.set_color('#555'); sp.set_linewidth(0.6)
                    fig.suptitle(f"QC — {rep_key.replace('repeat', 'Repeat ')} · {LAB[t]} · Field {fld}   |   "
                                 f"auto {MINPX}–{MAXPX} px + vision AI >{MAXPX} px", fontsize=13, y=0.985)
                    leg = [Line2D([0], [0], color='#4d9aff', lw=3, label=f'small auto {MINPX}–{MAXPX} px (tinted blue; each = 1)'),
                           Line2D([0], [0], marker='o', color='w', markerfacecolor='#00e5ff', markeredgecolor='black', ms=6,
                                  label='vision AI counted point (count = consensus primary; position = local peak inside region)'),
                           Line2D([0], [0], color='#00e676', lw=2, label='>100 px resolved'),
                           Line2D([0], [0], color='#ffab00', lw=2, label='>100 px dense_aggregate'),
                           Line2D([0], [0], color='#ff5252', lw=2, label='>100 px artifact'),
                           Line2D([0], [0], color='#9e9e9e', lw=2, label='>100 px uncertain')]
                    import textwrap
                    fig.legend(handles=leg, loc='lower center', bbox_to_anchor=(0.5, 0.085), ncol=3, fontsize=7.8, frameon=False)
                    foot = (f'Rule: threshold = channel histogram mode + {OFFSET}, 8-connected. Blue tint = auto {MINPX}–{MAXPX} px '
                            f'(each component = 1); cyan dot = vision AI counted point in a >{MAXPX} px region (count = consensus '
                            'primary; position = local peak inside region; 100–500 px consensus-artifact regions count 1). Display contrast only; operational fluorescence '
                            'detections, not verified cells/CFU.')
                    fig.text(0.5, 0.012, textwrap.fill(foot, 155), ha='center', va='bottom', fontsize=7.3, color='0.35')
                    fig.subplots_adjust(left=0.01, right=0.99, top=0.925, bottom=0.21, wspace=0.025, hspace=0.13)
                    png = os.path.join(QC_DIR, 'fields', f"{rep_key}_{t}_f{fld}_QC.png")
                    fig.savefig(png, dpi=150)
                    pdf.savefig(fig)
                    plt.close(fig)
                    print('QC', png, flush=True)
    summ = pd.DataFrame(summary_rows)
    summ.to_csv(os.path.join(DS, 'fumehood20_5_100_vision_field_counts_20261222.csv'), index=False, encoding='utf-8-sig')
    # copy outputs to mirror
    for fn in os.listdir(QC_DIR):
        src = os.path.join(QC_DIR, fn)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(MIRROR, fn))
    for dname in ('fields',):
        sd = os.path.join(QC_DIR, dname); dd = os.path.join(MIRROR, dname)
        os.makedirs(dd, exist_ok=True)
        for fn in os.listdir(sd):
            shutil.copy2(os.path.join(sd, fn), os.path.join(dd, fn))
    shutil.copy2(os.path.join(DS, 'fumehood20_5_100_vision_field_counts_20261222.csv'),
                 os.path.join(MIRROR, 'fumehood20_5_100_vision_field_counts_20261222.csv'))
    print('PDF', pdf_path, 'pages', len(summary_rows) // 2, flush=True)


if __name__ == '__main__':
    main()
