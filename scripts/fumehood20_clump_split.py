# -*- coding: utf-8 -*-
"""fumehood20_clump_split.py — 连片(大对象)的绿通道分峰计数: 3–500 px 连通域 + 对 >500 px 大对象用 Find Maxima 峰数代替

为什么: 连通域计数 (Analyze Particles 3–500 px) 把连成片的大对象 (>500 px) 排除或当 1 个,
7 h 绿通道有 60–70 % 的前景像素落在 >500 px 对象里 (主要是连片/光晕连成一片的菌群)。
做法 (ImageJ 原生):
  1) 连通域 (阈值 bg+40, 8-连通): 3–500 px 的对象各算 1 个 (= 现行计数)。
  2) 对 >500 px 的每个大对象, 用 ImageJ Find Maxima (prominence) 找亮度峰,
     落在该大对象内的峰数代替 "1 个对象"。
  3) 小对象(3–500 px)不加峰数 → 不受 Find Maxima 噪声峰/一菌多峰影响。
输出: <DS>/imagej_counts_min3/clump_split_counts.csv (+ mirror + 个人夹)
      <DS>/imagej_counts_min3/clump_split_summary.csv

用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/fumehood20_clump_split.py
"""
from __future__ import annotations

import argparse
import collections
import csv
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
OUT = os.path.join(DS, 'imagej_counts_min3')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218_min3'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_repeat1_20261218')
IJ = 'E:/ImageJ/ImageJ'
MACRO = os.path.join(IJ, 'macros', 'livedead_maxima_coords.ijm')
JAVA = os.path.join(IJ, 'jre', 'bin', 'java.exe')
IJAR = os.path.join(IJ, 'ij.jar')
TIMES = [('3h', '3'), ('5h', '5'), ('7h', '7')]
PROMS = [30, 40, 50]
MINPX, MAXPX = 3, 500
BG_OFFSET = 40


def run_coords(directory, out_csv, prom):
    fd, args_path = tempfile.mkstemp(suffix='.txt', prefix='ijfh20cs_')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(directory.replace('\\', '/') + '\n')
        f.write(out_csv.replace('\\', '/') + '\n')
        f.write(f'{prom}\n')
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repdir', default=os.path.join(DS, 'repeat 1'))
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--mirror', default=MIRROR)
    a = ap.parse_args()
    os.makedirs(a.mirror, exist_ok=True)
    stage = os.path.join(a.mirror, '_staged_split')
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)

    fields = []
    for tok, short in TIMES:
        d = os.path.join(a.repdir, tok)
        for f in sorted(os.listdir(d)):
            m = re.match(r'^g(\d+)\.tif$', f, re.I)
            if m:
                fields.append((tok, short, int(m.group(1)), os.path.join(d, f)))
                shutil.copy2(os.path.join(d, f), os.path.join(stage, f'{short}-g{m.group(1)}.tif'))

    coords = {}
    for prom in PROMS:
        tmp = os.path.join(a.mirror, f'_maxcoords_{prom}.csv')
        if os.path.exists(tmp):
            os.unlink(tmp)
        coords[prom], log = run_coords(stage, tmp, prom)
        print(f'prominence {prom}: {sum(len(v) for v in coords[prom].values())} peaks', flush=True)

    rows = []
    for tok, short, num, fp in fields:
        a_img = tifffile.imread(fp)[..., 1]
        bg = int(np.bincount(a_img.ravel()).argmax())
        mask = a_img >= (bg + BG_OFFSET)
        lab, k = ndi.label(mask, structure=np.ones((3, 3)))
        sz = np.bincount(lab.ravel())
        sz[0] = 0
        n_small = int(((sz >= MINPX) & (sz <= MAXPX)).sum())
        big = set(np.nonzero(sz > MAXPX)[0].tolist())
        row = dict(time=tok, field=num, g_image=f'{tok}/g{num}.tif',
                   n_small_3_500=n_small, n_big_gt500=len(big),
                   big_px=int(sz[list(big)].sum()) if big else 0)
        for prom in PROMS:
            P = coords[prom].get(f'{short}-g{num}.tif', [])
            in_fg = in_big = 0
            for x, y in P:
                yy = min(max(int(round(y)), 0), a_img.shape[0] - 1)
                xx = min(max(int(round(x)), 0), a_img.shape[1] - 1)
                li = lab[yy, xx]
                if li:
                    in_fg += 1
                    if li in big:
                        in_big += 1
            row[f'maxima_p{prom}'] = len(P)
            row[f'in_big_p{prom}'] = in_big
            row[f'hybrid_p{prom}'] = n_small + in_big
        rows.append(row)

    df = pd.DataFrame(rows)
    cols = ['time', 'field', 'g_image', 'n_small_3_500', 'n_big_gt500', 'big_px']
    for prom in PROMS:
        cols += [f'maxima_p{prom}', f'in_big_p{prom}', f'hybrid_p{prom}']
    df = df[cols]
    out_csv = os.path.join(a.out, 'clump_split_counts.csv')
    df.to_csv(out_csv, index=False, encoding='utf-8-sig')
    df.to_csv(os.path.join(a.mirror, 'clump_split_counts.csv'), index=False, encoding='utf-8-sig')
    os.makedirs(PERSONAL, exist_ok=True)
    df.to_csv(os.path.join(PERSONAL, 'clump_split_counts.csv'), index=False, encoding='utf-8-sig')
    shutil.rmtree(stage, ignore_errors=True)

    s = []
    for tok, _ in TIMES:
        g = df[df.time == tok]
        s.append(dict(time=tok, n_fields=len(g), n_small_3_500=int(g.n_small_3_500.sum()),
                      n_big_gt500=int(g.n_big_gt500.sum()), big_px=int(g.big_px.sum()),
                      hybrid_p30=int(g.hybrid_p30.sum()), hybrid_p40=int(g.hybrid_p40.sum()),
                      hybrid_p50=int(g.hybrid_p50.sum()),
                      maxima_all_p40=int(g.maxima_p40.sum()),
                      increase_pct=(g.hybrid_p40.sum() / g.n_small_3_500.sum() - 1) * 100))
    summ = pd.DataFrame(s)
    summ.to_csv(os.path.join(a.out, 'clump_split_summary.csv'), index=False, encoding='utf-8-sig')
    summ.to_csv(os.path.join(a.mirror, 'clump_split_summary.csv'), index=False, encoding='utf-8-sig')
    summ.to_csv(os.path.join(PERSONAL, 'clump_split_summary.csv'), index=False, encoding='utf-8-sig')

    pd.set_option('display.width', 260)
    print(df.to_string(index=False))
    print()
    print(summ.to_string(index=False))


if __name__ == '__main__':
    main()
