# -*- coding: utf-8 -*-
"""recount_fumehood20_5_100_astra.py — 2026-12-22 ASTRA-screened counting rule for fumehood20.

Rule:
  threshold = channel histogram mode + 40; 8-connected scipy.ndimage.label (same label definition as vision package);
  * 5–100 px components: only those classified `high_confidence_candidate` by the ASTRA feature screen count 1
    (contrast_mean >= 30, snr_mean >= 5, contrast_max >= 40, solidity_px >= 0.75, aspect_ratio <= 3.5);
    `probable_background_artifact` and `ambiguous_review` components count 0;
  * >100 px components: frozen >100 px Flash-vision consensus primary (Option 1 resolved-only;
    100–500 px consensus-artifact = 1), unchanged.
Writes livedead_raw_counts.csv + livedead_summary.csv under --out and --mirror.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common

DS = common.DS_ROOT
MINPX = 5
MAXPX = 100
OFFSET = 40
ANNOT = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
         'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
         'LIVE-DEAD_316L-control-fumehood-20min_20261218/'
         'fumehood20_vision_gt100_20261222/fumehood20_vision_gt100_annotations_20261222_art100_500.csv')
FEATURES = 'E:/LabToolbox/output/fumehood20_astra_screen_20261222/all_small_object_features_v3.csv'
K_CM2 = 1e8 / 46946.10
TIMES = [('3h', 3.0, '3h'), ('5h', 5.0, '5h'), ('7h', 7.0, '7h')]
RULE_TEXT = ('ASTRA-screened 5-100 px: high-confidence candidate only (contrast_mean>=30, snr_mean>=5, '
             'contrast_max>=40, solidity_px>=0.75, aspect_ratio<=3.5) + >100 px Flash-vision consensus primary '
             '(Option 1 resolved-only; 100-500 px artifact consensus = 1)')


def read_channel(path, ch):
    a = tifffile.imread(path)
    if a.ndim == 2:
        c = a
    else:
        pref = 1 if ch == 'g' else 0
        scores = [int(a[..., i].max()) for i in range(a.shape[-1])]
        c = a[..., pref] if (pref < a.shape[-1] and scores[pref] > 0) else a[..., int(np.argmax(scores))]
    if c.dtype != np.uint8:
        mx = float(c.max())
        c = np.clip(c.astype(np.float32) * (255.0 / mx), 0, 255).astype(np.uint8) if mx > 0 else np.zeros_like(c, np.uint8)
    return np.ascontiguousarray(c)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repdir', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--mirror', default='')
    ap.add_argument('--annotations', default=ANNOT)
    ap.add_argument('--features', default=FEATURES)
    ap.add_argument('--minpx', type=int, default=MINPX)
    ap.add_argument('--maxpx', type=int, default=MAXPX)
    ap.add_argument('--offset', type=int, default=OFFSET)
    a = ap.parse_args()
    base = os.path.basename(os.path.normpath(a.repdir)).lower().replace('_', ' ')
    m = re.search(r'repeat\s*([123])', base)
    if not m:
        raise SystemExit(f'cannot infer repeat 1/2/3 from {a.repdir}')
    rep_key = 'repeat' + m.group(1)
    ann = pd.read_csv(a.annotations, keep_default_na=False)
    ann_map = {}
    for _, r in ann.iterrows():
        k = (str(r['repeat']), str(r['time']), int(r['field']), str(r['channel']), int(r['label']))
        ann_map[k] = r
    feat = pd.read_csv(a.features)
    feat = feat[feat.repeat_key == rep_key]
    fmap = {}
    for _, r in feat.iterrows():
        k = (str(r['time']), int(r['field']), str(r['channel']), int(r['label']))
        fmap[k] = r
    print(f'repeat={rep_key}; annotations={len(ann)}; feature rows={len(feat)}; rule 5-100 ASTRA screen + >100 vision', flush=True)
    os.makedirs(a.out, exist_ok=True)
    if a.mirror:
        os.makedirs(a.mirror, exist_ok=True)
    rows = []
    fields = []
    for tok, t_h, short in TIMES:
        d = os.path.join(a.repdir, tok)
        for fn in sorted(os.listdir(d)):
            mm = re.match(r'^([gr])(\d+)\.tif{1,2}$', fn, re.I)
            if mm:
                num = int(mm.group(2))
                if num not in fields:
                    fields.append(num)
    for tok, t_h, short in TIMES:
        for num in sorted(fields):
            g_path = os.path.join(a.repdir, tok, f'g{num}.tif')
            r_path = os.path.join(a.repdir, tok, f'r{num}.tif')
            if not (os.path.exists(g_path) and os.path.exists(r_path)):
                continue
            row = dict(time=tok, time_h=t_h, field=num,
                       g_image=f'{tok}/g{num}.tif', r_image=f'{tok}/r{num}.tif')
            for ch, path in (('g', g_path), ('r', r_path)):
                c = read_channel(path, ch)
                mode = int(np.bincount(c.ravel(), minlength=256).argmax())
                th = mode + a.offset
                lab, n = ndi.label(c >= th, structure=np.ones((3, 3), dtype=int))
                areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
                small_ids = np.where((areas >= a.minpx) & (areas <= a.maxpx))[0] + 1
                small_ids = small_ids.tolist()
                # verify and classify each 5-100 component from frozen feature table
                n_hc = n_art = n_amb = 0
                for i in small_ids:
                    k = (tok, int(num), ch, int(i))
                    if k not in fmap:
                        raise KeyError(f'missing ASTRA feature row: {k}')
                    fr = fmap[k]
                    if int(fr['area']) != int(areas[i - 1]):
                        raise ValueError(f'area mismatch {rep_key} {k}: feat {fr["area"]} vs image {areas[i-1]}')
                    cat = str(fr['screen_category'])
                    if cat == 'high_confidence_candidate': n_hc += 1
                    elif cat == 'probable_background_artifact': n_art += 1
                    elif cat == 'ambiguous_review': n_amb += 1
                    else: raise ValueError(f'unknown screen category {cat}')
                if n_hc + n_art + n_amb != len(small_ids):
                    raise AssertionError('screen category sum mismatch')
                big_ids = [i + 1 for i in range(len(areas)) if areas[i] > a.maxpx]
                prim = 0
                resolved_regions = 0
                for i in big_ids:
                    k = (rep_key, tok, num, ch, int(i))
                    if k not in ann_map:
                        raise KeyError(f'missing >{a.maxpx} px vision annotation: {k}')
                    ra = ann_map[k]
                    if int(ra['area_px']) != int(areas[i - 1]):
                        raise ValueError(f'area mismatch {k}: annotation {ra["area_px"]} vs image {areas[i-1]}')
                    p = int(ra['primary_contribution'])
                    prim += p
                    if p > 0:
                        resolved_regions += 1
                row[f'{ch}_bg'] = mode
                row[f'{ch}_thresh'] = th
                row[f'{ch}_small_{a.minpx}_{a.maxpx}'] = n_hc
                row[f'{ch}_small_original'] = len(small_ids)
                row[f'{ch}_small_probable_artifact'] = n_art
                row[f'{ch}_small_ambiguous'] = n_amb
                row[f'{ch}_big_gt{a.maxpx}'] = len(big_ids)
                row[f'{ch}_big_primary'] = prim
                row[f'{ch}_big_resolved_regions'] = resolved_regions
            row['live'] = row[f'g_small_{a.minpx}_{a.maxpx}'] + row['g_big_primary']
            row['dead'] = row[f'r_small_{a.minpx}_{a.maxpx}'] + row['r_big_primary']
            row['total'] = row['live'] + row['dead']
            row['dead_fraction'] = row['dead'] / row['total'] if row['total'] else np.nan
            row['viability_pct'] = row['live'] / row['total'] * 100 if row['total'] else np.nan
            row['count_rule'] = RULE_TEXT
            rows.append(row)
    df = pd.DataFrame(rows)
    for d in [a.out] + ([a.mirror] if a.mirror else []):
        df.to_csv(os.path.join(d, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')
        sr = []
        for tok, t_h, _ in TIMES:
            g = df[df.time == tok]
            sr.append(dict(time=tok, time_h=t_h, n_fields=len(g),
                           min_small_px=a.minpx, max_small_px=a.maxpx, maxpx=a.maxpx,
                           count_rule=RULE_TEXT, population='all fields (no exclusions applied)',
                           live_mean=g.live.mean(), live_sd=g.live.std(ddof=1),
                           dead_mean=g.dead.mean(), dead_sd=g.dead.std(ddof=1),
                           total_mean=g.total.mean(), total_sd=g.total.std(ddof=1),
                           live_cm2_mean=g.live.mean() * K_CM2, live_cm2_sd=g.live.std(ddof=1) * K_CM2,
                           dead_cm2_mean=g.dead.mean() * K_CM2, dead_cm2_sd=g.dead.std(ddof=1) * K_CM2,
                           total_cm2_mean=g.total.mean() * K_CM2, total_cm2_sd=g.total.std(ddof=1) * K_CM2,
                           dead_fraction_pooled=g.dead.sum() / g.total.sum(),
                           viability_pct_pooled=g.live.sum() / g.total.sum() * 100))
        pd.DataFrame(sr).to_csv(os.path.join(d, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')
    print(pd.DataFrame(sr)[['time', 'n_fields', 'live_mean', 'dead_mean', 'total_mean', 'dead_fraction_pooled']].to_string(index=False))
    print('grand totals: live', int(df.live.sum()), 'dead', int(df.dead.sum()), 'total', int(df.total.sum()))
    print('small original/screened:', int(df.filter(like='_small_original').sum().sum()), '/',
          int(df.filter(regex=r'^[gr]_small_\d+_\d+$').sum().sum()))


if __name__ == '__main__':
    main()
