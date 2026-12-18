# -*- coding: utf-8 -*-
"""recount_fumehood20_clumpsplit.py — LIVE-DEAD_316L-control-fumehood-20min_20261218 repeat 1, 双通道 clump-split 计数

把「防粘连(clump-split)」算法应用于 repeat 1 的全部 32 张图 (16 视野, 绿 + 红通道):
  * 阈值 = 通道直方图众数 + 40; 8-连通区域;
  * 3–500 px 的区域各算 1 个对象;
  * >500 px 的区域用 ImageJ Find Maxima (prominence 40) 落在该区域内的亮度峰数代替原来的 "1 个对象"
    (大区域外的峰、小区域内的峰忽略);
  * clump-split 计数 = (3–500 px 区域数) + (落在 >500 px 区域内的峰数)。
  * 同时算 prominence 30 / 50 作敏感性。
live = 绿通道 clump-split; dead = 红通道 clump-split。

输出: <DS>/imagej_counts_clumpsplit/  livedead_raw_counts.csv, livedead_summary.csv
      mirror E:/LabToolbox/output/fumehood20_20261218_clumpsplit/
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/recount_fumehood20_clumpsplit.py
"""
from __future__ import annotations

import argparse
import collections
import os
import re
import shutil
import subprocess
import tempfile

import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
OUT = os.path.join(DS, 'imagej_counts_clumpsplit')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit'
IJ = 'E:/ImageJ/ImageJ'
MACRO = os.path.join(IJ, 'macros', 'livedead_maxima_coords.ijm')
JAVA = os.path.join(IJ, 'jre', 'bin', 'java.exe')
IJAR = os.path.join(IJ, 'ij.jar')
TIMES = [('3h', 3.0, '3'), ('5h', 5.0, '5'), ('7h', 7.0, '7')]
PROMS = [30, 40, 50]
MAIN_PROM = 40
MINPX, MAXPX = 3, 500
BG_OFFSET = 40
AREA_UM2 = 46946.10
K_CM2 = 1e8 / AREA_UM2


def run_coords(directory, out_csv, prom, ch):
    fd, args_path = tempfile.mkstemp(suffix='.txt', prefix='ijfh20cs_')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(directory.replace('\\', '/') + '\n')
        f.write(out_csv.replace('\\', '/') + '\n')
        f.write(f'{prom}\n{ch}\n')
    env = dict(os.environ, JAVA_TOOL_OPTIONS='-Dfile.encoding=UTF-8')
    try:
        p = subprocess.run([JAVA, '-cp', IJAR, 'ij.ImageJ', '-batch', MACRO, args_path],
                           env=env, capture_output=True, text=True, timeout=3600)
    finally:
        try:
            os.unlink(args_path)
        except OSError:
            pass
    pts = collections.defaultdict(list)
    if os.path.exists(out_csv):
        with open(out_csv, encoding='utf-8') as fh:
            for line in fh:
                q = line.strip().split(',')
                if len(q) == 3 and q[0].lower().endswith('.tif'):
                    pts[q[0]].append((float(q[1]), float(q[2])))
    return pts, (p.stdout or '') + (p.stderr or '')


def channel_stats(img):
    """returns dict with bg, thresh, label array, size array, n_small, big ids set"""
    bg = int(np.bincount(img.ravel()).argmax())
    th = bg + BG_OFFSET
    mask = img >= th
    lab, k = ndi.label(mask, structure=np.ones((3, 3)))
    sz = np.bincount(lab.ravel())
    sz[0] = 0
    n_small = int(((sz >= MINPX) & (sz <= MAXPX)).sum())
    big = set(np.nonzero(sz > MAXPX)[0].tolist())
    return dict(bg=bg, th=th, lab=lab, sz=sz, n_small=n_small, big=big,
                n_big=len(big), big_px=int(sz[list(big)].sum()) if big else 0)


def count_in_big(stats, points, shape):
    in_big = 0
    in_fg = 0
    lab = stats['lab']
    big = stats['big']
    for x, y in points:
        yy = min(max(int(round(y)), 0), shape[0] - 1)
        xx = min(max(int(round(x)), 0), shape[1] - 1)
        li = lab[yy, xx]
        if li:
            in_fg += 1
            if li in big:
                in_big += 1
    return in_big, in_fg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repdir', default=os.path.join(DS, 'repeat 1'))
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--mirror', default=MIRROR)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    os.makedirs(a.mirror, exist_ok=True)
    stage = os.path.join(a.mirror, '_staged_cs')
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)

    fields = []
    for tok, t_h, short in TIMES:
        d = os.path.join(a.repdir, tok)
        for f in sorted(os.listdir(d)):
            m = re.match(r'^([gr])(\d+)\.tif$', f, re.I)
            if m:
                ch, num = m.group(1).lower(), int(m.group(2))
                shutil.copy2(os.path.join(d, f), os.path.join(stage, f'{short}-{ch}{num}.tif'))
                fields.append((tok, t_h, short, ch, num))

    coords = {}
    for ch in ('g', 'r'):
        for prom in PROMS:
            tmp = os.path.join(a.mirror, f'_maxcoords_{ch}_{prom}.csv')
            if os.path.exists(tmp):
                os.unlink(tmp)
            coords[(ch, prom)], log = run_coords(stage, tmp, prom, ch)
            npts = sum(len(v) for v in coords[(ch, prom)].values())
            print(f'channel {ch} prominence {prom}: {npts} peaks', flush=True)

    by_field = collections.OrderedDict()
    for tok, t_h, short, ch, num in fields:
        by_field.setdefault((tok, t_h, short, num), {})[ch] = True

    rows = []
    for (tok, t_h, short, num) in by_field:
        g_path = os.path.join(a.repdir, tok, f'g{num}.tif')
        r_path = os.path.join(a.repdir, tok, f'r{num}.tif')
        g_img = tifffile.imread(g_path)[..., 1]
        r_img = tifffile.imread(r_path)[..., 0]
        gs = channel_stats(g_img)
        rs = channel_stats(r_img)
        row = dict(time=tok, time_h=t_h, field=num,
                   g_image=f'{tok}/g{num}.tif', r_image=f'{tok}/r{num}.tif',
                   g_chan='clump-split', r_chan='clump-split',
                   g_bg=gs['bg'], r_bg=rs['bg'], g_thresh=gs['th'], r_thresh=rs['th'],
                   g_small_3_500=gs['n_small'], g_big_gt500=gs['n_big'], g_big_px=gs['big_px'],
                   r_small_3_500=rs['n_small'], r_big_gt500=rs['n_big'], r_big_px=rs['big_px'])
        for prom in PROMS:
            g_in, g_fg = count_in_big(gs, coords[('g', prom)].get(f'{short}-g{num}.tif', []), g_img.shape)
            r_in, r_fg = count_in_big(rs, coords[('r', prom)].get(f'{short}-r{num}.tif', []), r_img.shape)
            row[f'g_maxima_{prom}'] = len(coords[('g', prom)].get(f'{short}-g{num}.tif', []))
            row[f'g_max_in_big_{prom}'] = g_in
            row[f'g_hybrid_{prom}'] = gs['n_small'] + g_in
            row[f'r_maxima_{prom}'] = len(coords[('r', prom)].get(f'{short}-r{num}.tif', []))
            row[f'r_max_in_big_{prom}'] = r_in
            row[f'r_hybrid_{prom}'] = rs['n_small'] + r_in
        row['live'] = row[f'g_hybrid_{MAIN_PROM}']
        row['dead'] = row[f'r_hybrid_{MAIN_PROM}']
        row['total'] = row['live'] + row['dead']
        row['dead_fraction'] = row['dead'] / row['total'] if row['total'] else np.nan
        row['viability_pct'] = row['live'] / row['total'] * 100 if row['total'] else np.nan
        rows.append(row)

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(a.out, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')
    df.to_csv(os.path.join(a.mirror, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')

    srows = []
    for tok, t_h, short in TIMES:
        g = df[df.time == tok]
        srows.append(dict(time=tok, time_h=t_h, n_fields=len(g),
                          live_mean=g.live.mean(), live_sd=g.live.std(ddof=1),
                          dead_mean=g.dead.mean(), dead_sd=g.dead.std(ddof=1),
                          total_mean=g.total.mean(), total_sd=g.total.std(ddof=1),
                          live_cm2_mean=g.live.mean() * K_CM2, live_cm2_sd=g.live.std(ddof=1) * K_CM2,
                          dead_cm2_mean=g.dead.mean() * K_CM2, dead_cm2_sd=g.dead.std(ddof=1) * K_CM2,
                          total_cm2_mean=g.total.mean() * K_CM2, total_cm2_sd=g.total.std(ddof=1) * K_CM2,
                          dead_fraction_pooled=g.dead.sum() / g.total.sum(),
                          dead_fraction_fieldmean=g.dead_fraction.mean(),
                          dead_fraction_sd=g.dead_fraction.std(ddof=1),
                          viability_pct_pooled=g.live.sum() / g.total.sum() * 100,
                          viability_pct_fieldmean=g.viability_pct.mean(),
                          viability_pct_sd=g.viability_pct.std(ddof=1)))
    summ = pd.DataFrame(srows)
    summ.to_csv(os.path.join(a.out, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')
    summ.to_csv(os.path.join(a.mirror, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')
    shutil.rmtree(stage, ignore_errors=True)

    pd.set_option('display.width', 250)
    print(summ[['time', 'n_fields', 'live_mean', 'dead_mean', 'total_mean',
                'dead_fraction_pooled', 'viability_pct_pooled']].to_string(index=False))
    print(df[['time', 'field', 'g_small_3_500', 'g_max_in_big_40', 'live',
              'r_small_3_500', 'r_max_in_big_40', 'dead', 'dead_fraction']].to_string(index=False))
    for tok, _, _ in TIMES:
        g = df[df.time == tok]
        print(tok, 'live p30/p40/p50 =', int(g.g_hybrid_30.sum()), int(g.g_hybrid_40.sum()),
              int(g.g_hybrid_50.sum()), '| dead p30/p40/p50 =', int(g.r_hybrid_30.sum()),
              int(g.r_hybrid_40.sum()), int(g.r_hybrid_50.sum()))


if __name__ == '__main__':
    main()
