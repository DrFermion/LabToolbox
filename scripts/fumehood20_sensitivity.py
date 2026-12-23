# -*- coding: utf-8 -*-
"""fumehood20_sensitivity.py — one-factor sensitivity tables (ASTRA review F5).

For all six groups (repeat 1: 3/5/7 h; repeat 2: 3/5/7 h with the two documented exclusions):
  A. threshold offset sweep 30 / 40 / 50 grey levels (min area 20 px, fixed p40 peak coordinates)
  B. minimum-area sweep 15 / 20 / 25 px (threshold mode + 40, fixed p40 peak coordinates)
  C. prominence sweep 30 / 40 / 50 (from the delivered raw count columns)
  D. pixel area equivalents of 20 and 500 px
Output: <DS>/fumehood20_sensitivity_20261221.csv (long format) + mirror copies + printed checks.
Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/fumehood20_sensitivity.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common

import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
MIR1 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit'
MIR2 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2'
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
AREA_UM2 = 46946.10
W, H = 1392, 1040
PX_AREA = AREA_UM2 / (W * H)


def load_pts(mirror, ch, expected_images, prom=40):
    pts, counts = common.load_saved_peaks(mirror, ch, prom, expected_images,
                                          shape=(H, W))
    return points_dict_to_plain(pts)


def points_dict_to_plain(d):
    return {k: list(v) for k, v in d.items()}


def stats_at(img, off, minpx, pts):
    c = img.astype(np.uint8)
    bg = int(np.bincount(c.ravel()).argmax())
    mask = c >= bg + off
    lab, k = ndi.label(mask, structure=np.ones((3, 3)))
    sz = np.bincount(lab.ravel()); sz[0] = 0
    n_small = int(((sz >= minpx) & (sz <= 500)).sum())
    big = set(np.nonzero(sz > 500)[0].tolist())
    in_big = 0
    Hh, Ww = c.shape
    for x, y in pts:
        if not (np.isfinite(x) and np.isfinite(y)):
            raise ValueError(f'non-finite peak coordinate: ({x}, {y})')
        yy, xx = int(round(y)), int(round(x))
        if not (0 <= yy < Hh and 0 <= xx < Ww):
            raise ValueError(f'peak coordinate out of bounds ({Ww}x{Hh}): ({x}, {y})')
        if lab[yy, xx] in big:
            in_big += 1
    return n_small + in_big


def main():
    excl = {('repeat 2', t, f) for t, f in common.load_exclusions(EXCL_PATH, expected=common.EXPECTED_EXCLUSIONS)}
    recs = []
    raw_by_rep = {}
    for rep, ic, sub, mir in ((1, 'imagej_counts_clumpsplit', 'repeat 1', MIR1),
                              (2, 'imagej_counts_clumpsplit_repeat2', 'repeat 2', MIR2)):
        raw = pd.read_csv(os.path.join(DS, ic, 'livedead_raw_counts.csv'))
        raw_by_rep[rep] = raw
        pts = {ch: load_pts(mir, ch, common.expected_image_keys(raw, ch), 40) for ch in ('g', 'r')}
        for _, r in raw.iterrows():
            rk = f'repeat {rep}'
            if (rk, r.time, int(r.field)) in excl:
                continue
            gi = tifffile.imread(os.path.join(DS, sub, r.g_image))[..., 1]
            ri = tifffile.imread(os.path.join(DS, sub, r.r_image))[..., 0]
            gkey, rkey = f"{r.time[0]}-g{int(r.field)}.tif", f"{r.time[0]}-r{int(r.field)}.tif"
            if gkey not in pts['g'] or rkey not in pts['r']:
                raise KeyError(f'saved peak image missing for {rep} {r.time} field {r.field}')
            gpts, rpts = pts['g'][gkey], pts['r'][rkey]
            # A. threshold offset sweep (min area 20)
            for off in (30, 40, 50):
                g = stats_at(gi, off, 20, gpts)
                d = stats_at(ri, off, 20, rpts)
                recs.append(dict(repeat=rk, time=r.time, field=int(r.field), parameter='threshold_offset',
                                 level=f'+{off}', live=g, dead=d))
            # B. minimum-area sweep (threshold +40)
            for mp in (15, 20, 25):
                g = stats_at(gi, 40, mp, gpts)
                d = stats_at(ri, 40, mp, rpts)
                recs.append(dict(repeat=rk, time=r.time, field=int(r.field), parameter='min_area',
                                 level=f'{mp}px', live=g, dead=d))
            # C. prominence sweep from legacy Find Maxima columns (legacy clump-split only)
            for prom in (30, 40, 50):
                recs.append(dict(repeat=rk, time=r.time, field=int(r.field), parameter='prominence_legacy',
                                 level=f'p{prom}', live=int(r[f'g_hybrid_{prom}']),
                                 dead=int(r[f'r_hybrid_{prom}'])))
            # D. >500 px region rule comparison (Option 1 primary vs legacy / option2 / option3)
            for lev, gcol, rcol in (
                    ('legacy_p40', 'g_hybrid_40', 'r_hybrid_40'),
                    ('option1_resolved_only', 'g_total_resolved', 'r_total_resolved'),
                    ('option2_dense_legacy', 'g_big_option2', 'r_big_option2'),
                    ('option3_gate_legacy', 'g_big_option3', 'r_big_option3')):
                if lev in ('option2_dense_legacy', 'option3_gate_legacy'):
                    g = int(r[f'g_small_20_500']) + int(r[gcol])
                    d = int(r[f'r_small_20_500']) + int(r[rcol])
                else:
                    g = int(r[gcol]); d = int(r[rcol])
                recs.append(dict(repeat=rk, time=r.time, field=int(r.field), parameter='big_region_rule',
                                 level=lev, live=g, dead=d))
    df = pd.DataFrame(recs)
    df['total'] = df.live + df.dead
    g = df.groupby(['repeat', 'parameter', 'level', 'time'], sort=False).agg(
        n_fields=('field', 'nunique'), live_sum=('live', 'sum'), dead_sum=('dead', 'sum'),
        total_sum=('total', 'sum')).reset_index()
    g['pooled_red_pct'] = g.dead_sum / g.total_sum * 100
    g['mean_total_per_field'] = g.total_sum / g.n_fields
    out = os.path.join(DS, 'fumehood20_sensitivity_20261221.csv')
    g.to_csv(out, index=False, encoding='utf-8-sig')
    for m in (MIR1, MIR2):
        g.to_csv(os.path.join(m, 'fumehood20_sensitivity_20261221.csv'), index=False, encoding='utf-8-sig')
    pd.set_option('display.width', 260)
    print(g.round(2).to_string(index=False))
    print('\npx area: 1 px = %.5f µm²; 20 px = %.3f µm²; 500 px = %.3f µm²' % (PX_AREA, 20 * PX_AREA, 500 * PX_AREA))
    # repeat the checks stated in the review
    sub = g[(g.repeat == 'repeat 2') & (g.time == '3h')]
    print('\nR2 3h included-4 fields:')
    for par in ('threshold_offset', 'min_area', 'prominence_legacy', 'big_region_rule'):
        print(par, sub[sub.parameter == par][['level', 'live_sum', 'dead_sum', 'total_sum', 'pooled_red_pct']].round(2).to_string(index=False))
    print('\nthreshold-sweep pooled red range (six groups):')
    print(g[g.parameter == 'threshold_offset'].groupby(['repeat', 'time']).pooled_red_pct.agg(['min', 'max']).round(2).to_string())
    print('\nprominence-legacy pooled red range:')
    print(g[g.parameter == 'prominence_legacy'].groupby(['repeat', 'time']).pooled_red_pct.agg(['min', 'max']).round(2).to_string())
    print('\nbig-region rule comparison totals:')
    print(g[g.parameter == 'big_region_rule'][['repeat', 'time', 'level', 'live_sum', 'dead_sum', 'total_sum', 'pooled_red_pct']].round(2).to_string(index=False))
    print('saved', out)


if __name__ == '__main__':
    main()
