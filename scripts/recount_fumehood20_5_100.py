# -*- coding: utf-8 -*-
"""recount_fumehood20_5_100.py — new 2026-12-22 counting rule for fumehood20.

Rule:
  threshold = channel histogram mode + 40; 8-connected (scipy.ndimage.label, same as vision package);
  * 5–100 px components: each counts 1 (auto);
  * >100 px components: every component is looked up in the frozen >100 px Flash-vision consensus
    table (fumehood20_vision_gt100_20261222/fumehood20_vision_gt100_annotations_20261222.csv);
    primary = sum of primary_contribution (resolved-only Option 1) for that image/channel.
Writes livedead_raw_counts.csv + livedead_summary.csv under --out and --mirror.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime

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
K_CM2 = 1e8 / 46946.10
ORDER = ['3h', '5h', '7h']
TIMES = [('3h', 3.0, '3h'), ('5h', 5.0, '5h'), ('7h', 7.0, '7h')]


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
    ap.add_argument('--minpx', type=int, default=MINPX)
    ap.add_argument('--maxpx', type=int, default=MAXPX)
    ap.add_argument('--offset', type=int, default=OFFSET)
    a = ap.parse_args()
    base = os.path.basename(os.path.normpath(a.repdir)).lower().replace('_', ' ')
    m = re.search(r'repeat\s*([12])', base)
    if not m:
        raise SystemExit(f'cannot infer repeat 1/2 from {a.repdir}')
    rep_key = 'repeat' + m.group(1)
    ann = pd.read_csv(a.annotations, keep_default_na=False)
    ann_map = {}
    for _, r in ann.iterrows():
        k = (str(r['repeat']), str(r['time']), int(r['field']), str(r['channel']), int(r['label']))
        ann_map[k] = r
    print(f'repeat={rep_key}; annotations={len(ann)}; rule {a.minpx}-{a.maxpx} auto + >{a.maxpx} vision', flush=True)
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
                small = int(((areas >= a.minpx) & (areas <= a.maxpx)).sum())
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
                row[f'{ch}_small_{a.minpx}_{a.maxpx}'] = small
                row[f'{ch}_big_gt{a.maxpx}'] = len(big_ids)
                row[f'{ch}_big_primary'] = prim
                row[f'{ch}_big_resolved_regions'] = resolved_regions
            row['live'] = row[f'g_small_{a.minpx}_{a.maxpx}'] + row['g_big_primary']
            row['dead'] = row[f'r_small_{a.minpx}_{a.maxpx}'] + row['r_big_primary']
            row['total'] = row['live'] + row['dead']
            row['dead_fraction'] = row['dead'] / row['total'] if row['total'] else np.nan
            row['viability_pct'] = row['live'] / row['total'] * 100 if row['total'] else np.nan
            row['count_rule'] = (f'auto {a.minpx}-{a.maxpx} px components (count 1) + '
                                 f'>{a.maxpx} px Flash-vision consensus primary (Option 1 resolved-only; 100-500 px artifact consensus = 1)')
            rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(a.out, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')
    if a.mirror:
        df.to_csv(os.path.join(a.mirror, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')
    sr = []
    for tok, t_h, _ in TIMES:
        g = df[df.time == tok]
        sr.append(dict(time=tok, time_h=t_h, n_fields=len(g),
                       min_small_px=a.minpx, max_small_px=a.maxpx, maxpx=a.maxpx,
                       count_rule=f'{a.minpx}-{a.maxpx} auto + >{a.maxpx} vision (100-500 artifact=1)',
                       population='all fields (no exclusions applied)',
                       live_mean=g.live.mean(), live_sd=g.live.std(ddof=1),
                       dead_mean=g.dead.mean(), dead_sd=g.dead.std(ddof=1),
                       total_mean=g.total.mean(), total_sd=g.total.std(ddof=1),
                       live_cm2_mean=g.live.mean() * K_CM2, live_cm2_sd=g.live.std(ddof=1) * K_CM2,
                       dead_cm2_mean=g.dead.mean() * K_CM2, dead_cm2_sd=g.dead.std(ddof=1) * K_CM2,
                       total_cm2_mean=g.total.mean() * K_CM2, total_cm2_sd=g.total.std(ddof=1) * K_CM2,
                       dead_fraction_pooled=g.dead.sum() / g.total.sum(),
                       viability_pct_pooled=g.live.sum() / g.total.sum() * 100))
    summ = pd.DataFrame(sr)
    summ.to_csv(os.path.join(a.out, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')
    if a.mirror:
        summ.to_csv(os.path.join(a.mirror, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')
    print(summ[['time', 'n_fields', 'live_mean', 'dead_mean', 'total_mean', 'dead_fraction_pooled']].to_string(index=False))
    print('grand totals: live', int(df.live.sum()), 'dead', int(df.dead.sum()), 'total', int(df.total.sum()))


if __name__ == '__main__':
    main()
