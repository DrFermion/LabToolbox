# -*- coding: utf-8 -*-
"""make_fumehood20_repeat2_qc_pdf.py — QC overlay figures for ALL fields of repeat 2
(18 fields x green/red = 36 pages) plus a cover/summary page, all in one PDF.

Per page: left = full field with overlays, right = 1:1 crop of the densest 360x360 tile.
  blue outline   : counted 20–500 px region (1 object each)
  big region outline colour: green = resolved (Option 1 primary), orange = dense_aggregate, red = artifact, grey = uncertain
  cyan +         : legacy Find Maxima p40 peak inside a >500 px region (diagnostic only; not primary count)
Excluded fields (fumehood20_repeat2_exclusions_20261221.csv) are shown but marked EXCLUDED.

Output:
  <DS>/figures/qc_repeat2_20261221/fumehood20_repeat2_all_fields_QC_20261221.pdf
  <DS>/figures/qc_repeat2_20261221/qc_repeat2_<time>_f<field>_<green|red>.png (36 files)
  personal folder copies

Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/make_fumehood20_repeat2_qc_pdf.py
"""
from __future__ import annotations

import os
import shutil
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common

import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
MIR2 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2'
OUT = os.path.join(DS, 'figures', 'qc_repeat2_20261221')
PERSONAL_ROOT = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
                 'LIVE-DEAD_fumehood20_repeat2_20261221')
PERSONAL = os.path.join(PERSONAL_ROOT, 'qc_repeat2_20261221')
PDF_NAME = 'fumehood20_repeat2_all_fields_QC_20261221.pdf'
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(PERSONAL, exist_ok=True)
    raw = pd.read_csv(os.path.join(DS, 'imagej_counts_clumpsplit_repeat2', 'livedead_raw_counts.csv'))
    ex_path = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
    excl = common.load_exclusions(ex_path, expected=common.EXPECTED_EXCLUSIONS)
    ANN = common.load_big_region_annotations()
    ANN_MAP = common.big_component_annotation_map(ANN)

    coords = {}
    for ch in ('g', 'r'):
        expected = common.expected_image_keys(raw, ch)
        pts, counts = common.load_saved_peaks(MIR2, ch, 40, expected, shape=common.IMG_SHAPE)
        coords[ch] = {k: list(v) for k, v in pts.items()}

    pdf_path = os.path.join(OUT, PDF_NAME)
    with PdfPages(pdf_path) as pdf:
        # ---------------- cover / summary page
        fig = plt.figure(figsize=(17.5, 8.6))
        fig.text(0.04, 0.95, 'repeat 2 — counting QC overlays for all fields (18 fields x 2 channels)',
                 fontsize=20, weight='bold', va='top')
        fig.text(0.04, 0.905,
                 '316L polished control · LIVE/DEAD, fume-hood 20 min staining · acquired 21 Dec 2026\n'
                 'rule: threshold = channel histogram mode + 40; 8-connected regions; 20–500 px region = 1 object;\n'
                 'region >500 px classified by frozen DeepSeek Flash vision consensus (3 independent calls; Option 1 resolved-only: '
                 'resolved A/F regions contribute median resolved_count; dense_aggregate / artifact / uncertain contribute 0).\n'
                 'green = SYTO 9 detections (live proxy), red = PI detections (dead proxy); cyan + = legacy Find Maxima p40 peaks (diagnostic only)',
                 fontsize=10.0, va='top', linespacing=1.35)
        legend = [Line2D([0], [0], color='#3d7dff', lw=1.5, label='blue outline: counted region 20–500 px = 1 object'),
                  Line2D([0], [0], color='#00a651', lw=2.0, label='green outline: >500 px resolved (A/F consensus, primary)'),
                  Line2D([0], [0], color='#ff9a00', lw=2.0, label='orange outline: >500 px dense_aggregate (contributes 0)'),
                  Line2D([0], [0], color='#e00000', lw=2.0, label='red outline: >500 px artifact (contributes 0)'),
                  Line2D([0], [0], color='#808080', lw=1.6, label='grey outline: >500 px uncertain (contributes 0)'),
                  Line2D([0], [0], marker='+', color='#00c8ff', lw=0, ms=10, mew=1.8,
                         label='cyan +: legacy Find Maxima p40 peak inside >500 px region (diagnostic)'),
                  Line2D([0], [0], marker='x', color='#555555', lw=0, ms=9, mew=2.0,
                         label='grey x in bar chart: field excluded from primary selected-field statistics')]
        fig.legend(handles=legend, loc='upper left', bbox_to_anchor=(0.04, 0.825), fontsize=10.5,
                   frameon=False, ncol=2)
        desc = ('Each page: left = full field (1392 x 1040 px); right = 1:1 crop of the 360 x 360 px tile with the '
                'largest number of 20–500 px region centroids (60 px grid search; same overlays). '
                'Display stretch = 0 to max(60, 99.7th percentile) grey levels of that channel.\n'
                'Object counts printed in the page title come from livedead_raw_counts.csv (repeat 2, all 18 fields).\n'
                'Excluded fields (3 h field 3 and 5 h field 6; fumehood20_repeat2_exclusions_20261221.csv) are shown '
                'for QC only and are marked EXCLUDED; they are excluded from the primary selected-field summaries, bars '
                'and tests. The report all-field table and the channel-overlap diagnostic use all 18 fields; the '
                'restored-field test uses the 5 h rows only (5 R1 vs 6 R2 fields after restoring 5 h field 6).')
        fig.text(0.04, 0.72, '\n'.join(textwrap.fill(t, width=118) for t in desc.split('\n')),
                 fontsize=10.5, va='top', linespacing=1.3)
        # summary table of per-field counts
        lines = ['time  fld  green = small + big-primary (dense/artifact/uncertain)   red = small + big-primary (d/a/u)   total   excl']
        for t in ORDER:
            g = raw[raw.time == t].sort_values('field')
            for _, r in g.iterrows():
                mark = 'EXCLUDED' if (str(r.time), int(r.field)) in excl else ''
                def _bds(ch):
                    pref = ch
                    return (f"{int(r[pref + '_big_dense_n'])}/{int(r[pref + '_big_artifact_n'])}/{int(r[pref + '_big_uncertain_n'])}")
                lines.append(
                    f"{LAB[t]:>3}  {int(r.field):>3}   {int(r.live):>4} = {int(r.g_small_20_500):>4} + "
                    f"{int(r.g_big_resolved):>3} ({_bds('g')})   "
                    f"{int(r.dead):>4} = {int(r.r_small_20_500):>4} + {int(r.r_big_resolved):>3} "
                    f"({_bds('r')})   {int(r.total):>4}   {mark}")
        fig.text(0.04, 0.52, '\n'.join(lines), fontsize=10.2, family='monospace', va='top')
        pdf.savefig(fig)
        plt.close(fig)

        # ---------------- one page per field-channel
        page = 0
        for t in ORDER:
            fields = sorted(raw[raw.time == t].field.astype(int).tolist())
            for field in fields:
                r = raw[(raw.time == t) & (raw.field == field)].iloc[0]
                for ch in ('g', 'r'):
                    col = f'{ch}{field}.tif'
                    img = tifffile.imread(os.path.join(DS, 'repeat 2', t, col))[..., 1 if ch == 'g' else 0]
                    bg = int(np.bincount(img.ravel()).argmax())
                    mask = img >= bg + 40
                    lab, k = ndi.label(mask, structure=np.ones((3, 3)))
                    sz = np.bincount(lab.ravel())
                    sz[0] = 0
                    small_ids = np.nonzero((sz >= 20) & (sz <= 500))[0]
                    big_ids = np.nonzero(sz > 500)[0]
                    big_set = set(big_ids.tolist())
                    small_mask = np.isin(lab, small_ids)
                    big_mask = np.isin(lab, big_ids)
                    H, W = img.shape
                    key = f'{t[0]}-{ch}{field}.tif'
                    if key not in coords[ch]:
                        raise KeyError(f'saved p40 peaks missing for image {key}')
                    pks_in = []
                    for x, y in coords[ch][key]:
                        if not (np.isfinite(x) and np.isfinite(y)):
                            raise ValueError(f'non-finite peak coordinate: ({x}, {y})')
                        xi, yi = int(round(x)), int(round(y))
                        if not (0 <= xi < W and 0 <= yi < H):
                            raise ValueError(f'peak coordinate out of bounds ({W}x{H}): ({x}, {y})')
                        if lab[yi, xi] in big_set:
                            pks_in.append((x, y))
                    n_small = int(len(small_ids))
                    n_big = int(len(big_ids))
                    ann_by_label = {labv: av for (rk, tt, ff, cc, labv), av in ANN_MAP.items()
                                    if rk == 'repeat2' and tt == t and ff == int(field) and cc == ch}
                    if set(int(x) for x in big_ids) != set(int(k) for k in ann_by_label):
                        raise ValueError(f'QC annotation coverage mismatch {t} f{field} {ch}')
                    n_big_primary = int(sum(int(av['primary_contribution']) for av in ann_by_label.values()))
                    n_obj = n_small + n_big_primary
                    sup_masks = {}
                    for sup, _col in (('resolved', '#00a651'), ('dense_aggregate', '#ff9a00'),
                                      ('artifact', '#e00000'), ('uncertain', '#808080')):
                        ids = [labv for labv in big_ids if str(ann_by_label[int(labv)]['consensus_superclass']) == sup]
                        sup_masks[sup] = np.isin(lab, ids) if ids else None
                    ch_name = 'green / SYTO 9 detections (live proxy)' if ch == 'g' else 'red / PI detections (dead proxy)'
                    is_ex = (str(t), int(field)) in excl

                    tile = 360
                    cents = ndi.center_of_mass(small_mask, lab, small_ids) if len(small_ids) else []
                    xs = np.array([c[1] for c in cents]) if len(cents) else np.array([])
                    ys = np.array([c[0] for c in cents]) if len(cents) else np.array([])
                    best = (0, H // 2 - tile // 2, W // 2 - tile // 2)
                    if len(xs):
                        for y0 in range(0, H - tile, 60):
                            for x0 in range(0, W - tile, 60):
                                n = int(((xs >= x0) & (xs < x0 + tile) & (ys >= y0) & (ys < y0 + tile)).sum())
                                if n > best[0]:
                                    best = (n, y0, x0)
                    _, y0, x0 = best
                    vm = max(60.0, float(np.percentile(img, 99.7)))

                    fig, (ax1, ax2) = plt.subplots(
                        1, 2, figsize=(17.5, 8.6),
                        gridspec_kw=dict(width_ratios=[1.38, 1.0], wspace=0.06))
                    for ax, sl, ttl in ((ax1, (slice(None), slice(None)), 'full field'),
                                        (ax2, (slice(y0, y0 + tile), slice(x0, x0 + tile)),
                                         f'crop x={x0}-{x0 + tile}, y={y0}-{y0 + tile} (1:1)')):
                        sub = img[sl]
                        sm = small_mask[sl]
                        bm = big_mask[sl]
                        ax.imshow(sub, cmap='gray', vmin=0, vmax=vm, interpolation='nearest')
                        if sm.any():
                            ax.contour(sm.astype(float), levels=[0.5], colors=['#3d7dff'], linewidths=0.55)
                        if bm.any():
                            for sup, colr in (('resolved', '#00a651'), ('dense_aggregate', '#ff9a00'),
                                              ('artifact', '#e00000'), ('uncertain', '#808080')):
                                smask = sup_masks[sup]
                                if smask is not None:
                                    ssl = smask[sl]
                                    if ssl.any():
                                        ax.contour(ssl.astype(float), levels=[0.5], colors=[colr], linewidths=1.1)
                        ys0 = 0 if sl[0].start is None else sl[0].start
                        xs0 = 0 if sl[1].start is None else sl[1].start
                        ystop = sl[0].stop if sl[0].stop is not None else H
                        xstop = sl[1].stop if sl[1].stop is not None else W
                        pts = [(p[0] - xs0, p[1] - ys0) for p in pks_in
                               if xs0 <= p[0] < xstop and ys0 <= p[1] < ystop]
                        if pts:
                            ax.plot([p[0] for p in pts], [p[1] for p in pts], '+',
                                    color='#00e5ff', ms=5.0, mew=0.9)
                        ax.set_xticks([])
                        ax.set_yticks([])
                        ax.set_title(ttl, fontsize=10.5)
                    title_main = f"repeat 2 · {LAB[t]} field {field} · {ch_name}"
                    n_res = sum(1 for av in ann_by_label.values() if str(av['consensus_superclass']) == 'resolved')
                    n_dense = sum(1 for av in ann_by_label.values() if str(av['consensus_superclass']) == 'dense_aggregate')
                    n_art = sum(1 for av in ann_by_label.values() if str(av['consensus_superclass']) == 'artifact')
                    n_unc = sum(1 for av in ann_by_label.values() if str(av['consensus_superclass']) == 'uncertain')
                    title_cnt = (f"{n_small} (20–500 px) + {n_big_primary} resolved from {n_big} big regions "
                                 f"[A/F {n_res} | E {n_dense} | art {n_art} | unc {n_unc}] = {n_obj} counted "
                                 f"(legacy p40 peaks in big {len(pks_in)})")
                    if is_ex:
                        title = (title_main + "\n" + title_cnt + "\n"
                                 "*** EXCLUDED FIELD — shown for QC only; outside primary selected-field statistics ***")
                        fs_title, top_ax = 10.5, 0.84
                    else:
                        title = title_main + "\n" + title_cnt
                        fs_title, top_ax = 11.0, 0.885
                    fig.suptitle(title, fontsize=fs_title, color=('#b00000' if is_ex else 'black'))
                    leg = [Line2D([0], [0], color='#3d7dff', lw=1.2, label='20–500 px region = 1 object'),
                           Line2D([0], [0], color='#00a651', lw=1.6, label='>500 px resolved (A/F, primary)'),
                           Line2D([0], [0], color='#ff9a00', lw=1.6, label='>500 px dense_aggregate (0)'),
                           Line2D([0], [0], color='#e00000', lw=1.6, label='>500 px artifact (0)'),
                           Line2D([0], [0], color='#808080', lw=1.4, label='>500 px uncertain (0)'),
                           Line2D([0], [0], marker='+', color='#00e5ff', lw=0, ms=9, mew=1.4,
                                  label='legacy p40 peak (diagnostic)')]
                    fig.legend(handles=leg, loc='lower center', ncol=6, fontsize=8.5, frameon=False,
                               bbox_to_anchor=(0.5, 0.005))
                    fig.text(0.5, 0.052,
                             f'repeat 2 raw image, {ch} channel, threshold = mode + 40 (mode {bg}) · display 0–{vm:.0f} grey · '
                             f'raw table: small {int(r.g_small_20_500 if ch == "g" else r.r_small_20_500)}, '
                             f'big primary {int(r.g_big_resolved if ch == "g" else r.r_big_resolved)}, '
                             f'legacy p40 peaks in big {int(r.g_max_in_big_40 if ch == "g" else r.r_max_in_big_40)}, '
                             f'big regions {int(r.g_big_gt500 if ch == "g" else r.r_big_gt500)}',
                             ha='center', va='bottom', fontsize=8.5, color='0.3')
                    fig.subplots_adjust(left=0.01, right=0.995, top=top_ax, bottom=0.115)
                    png_name = f'qc_repeat2_{t}_f{field}_{"green" if ch == "g" else "red"}.png'
                    fig.savefig(os.path.join(OUT, png_name), dpi=150)
                    fig.savefig(os.path.join(PERSONAL, png_name), dpi=150)
                    pdf.savefig(fig)
                    plt.close(fig)
                    page += 1
        print(f'PDF pages: {page + 1} -> {pdf_path}')

    for d in (PERSONAL, os.path.join(PERSONAL_ROOT, 'figures', 'qc_repeat2_20261221'),
              os.path.join(MIR2, 'figures', 'qc_repeat2_20261221')):
        os.makedirs(d, exist_ok=True)
        shutil.copy2(pdf_path, os.path.join(d, PDF_NAME))
    shutil.copy2(pdf_path, os.path.join(MIR2, PDF_NAME))
    print('copied QC PDF to', PERSONAL, '|', os.path.join(PERSONAL_ROOT, 'figures', 'qc_repeat2_20261221'),
          '|', os.path.join(MIR2, 'figures', 'qc_repeat2_20261221'))


if __name__ == '__main__':
    main()
