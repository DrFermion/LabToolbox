# -*- coding: utf-8 -*-
"""fumehood20_maxima_counts.py — 连片菌落(绿通道) 的 Find Maxima 计数 (ImageJ), LIVE-DEAD_316L-control-fumehood-20min_20261218 repeat 1

为什么: 连通域计数 (Analyze Particles 3-500 px) 在 7 h 绿通道把连成片的菌算成少数几个大对象/直接排除大对象。
ImageJ Find Maxima 按亮度局部极大值 (prominence) 计峰, 能把连片里一个个菌体分开数 —— 在孤立菌的视野上
其计数与连通域计数一致 (3 h 3-g1: 193 vs 190; 5 h 各视野 -7…+1 %), 连片视野给出更高的计数。

流程: 暂存目录改名 <t>-<ch><n>.tif → ImageJ 宏 count_livedead_maxima.ijm (prominence 30/40/50) → CSV。
输出: <DS>/imagej_counts_min3/livedead_maxima_counts.csv (+ mirror E:/LabToolbox/output/fumehood20_20261218_min3)

用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/fumehood20_maxima_counts.py
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import shutil
import subprocess
import tempfile

import pandas as pd

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
OUT = os.path.join(DS, 'imagej_counts_min3')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218_min3'
IJ = 'E:/ImageJ/ImageJ'
MACRO = os.path.join(IJ, 'macros', 'count_livedead_maxima.ijm')
JAVA = os.path.join(IJ, 'jre', 'bin', 'java.exe')
IJAR = os.path.join(IJ, 'ij.jar')
TIMES = [('3h', '3'), ('5h', '5'), ('7h', '7')]
PROMS = [30, 40, 50]


def run_maxima(directory, out_csv, prom, channel):
    fd, args_path = tempfile.mkstemp(suffix='.txt', prefix='ijfh20max_')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(directory.replace('\\', '/') + '\n')
        f.write(out_csv.replace('\\', '/') + '\n')
        f.write(f'{prom}\n{channel}\n')
    env = dict(os.environ, JAVA_TOOL_OPTIONS='-Dfile.encoding=UTF-8')
    try:
        p = subprocess.run([JAVA, '-cp', IJAR, 'ij.ImageJ', '-batch', MACRO, args_path],
                           env=env, capture_output=True, text=True, timeout=3600)
    finally:
        try:
            os.unlink(args_path)
        except OSError:
            pass
    res = {}
    with open(out_csv, encoding='utf-8') as fh:
        for row in csv.DictReader(fh):
            fn = (row.get('filename') or '').strip()
            if fn.lower().endswith('.tif'):
                res[fn] = int(float(row['peaks']))
    return res, (p.stdout or '') + (p.stderr or '')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repdir', default=os.path.join(DS, 'repeat 1'))
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--mirror', default=MIRROR)
    a = ap.parse_args()
    os.makedirs(a.mirror, exist_ok=True)
    stage = os.path.join(a.mirror, '_staged_maxima')
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)
    pairs = {}
    for tok, short in TIMES:
        d = os.path.join(a.repdir, tok)
        for f in sorted(os.listdir(d)):
            m = re.match(r'^([gr])(\d+)\.tif$', f, re.I)
            if not m:
                continue
            ch, num = m.group(1).lower(), int(m.group(2))
            pairs.setdefault((short, num), {})[ch] = os.path.join(d, f)
            shutil.copy2(os.path.join(d, f), os.path.join(stage, f'{short}-{ch}{num}.tif'))

    res = {}
    for ch in ('g', 'r'):
        for prom in PROMS:
            tmp = os.path.join(a.mirror, f'_max_{ch}_{prom}.csv')
            if os.path.exists(tmp):
                os.unlink(tmp)
            r, log = run_maxima(stage, tmp, prom, ch)
            res[(ch, prom)] = r
            print(f'{ch} prom={prom}: {len(r)} images', flush=True)

    rows = []
    for (short, num), chs in sorted(pairs.items(), key=lambda kv: ([t[1] for t in TIMES].index(kv[0][0]), kv[0][1])):
        tok = next(t[0] for t in TIMES if t[1] == short)
        row = dict(time=tok, field=num,
                   g_image=os.path.relpath(chs.get('g', ''), a.repdir).replace('\\', '/'),
                   r_image=os.path.relpath(chs.get('r', ''), a.repdir).replace('\\', '/'))
        for prom in PROMS:
            row[f'live_p{prom}'] = res[('g', prom)].get(f'{short}-g{num}.tif')
            row[f'dead_p{prom}'] = res[('r', prom)].get(f'{short}-r{num}.tif')
        rows.append(row)
    df = pd.DataFrame(rows)
    out_csv = os.path.join(a.out, 'livedead_maxima_counts.csv')
    df.to_csv(out_csv, index=False, encoding='utf-8-sig')
    df.to_csv(os.path.join(a.mirror, 'livedead_maxima_counts.csv'), index=False, encoding='utf-8-sig')
    shutil.rmtree(stage, ignore_errors=True)

    base = pd.read_csv(os.path.join(a.out, 'livedead_raw_counts.csv'))
    m = df.merge(base[['time', 'field', 'live', 'dead']], on=['time', 'field'])
    print('\nPer-field green: components(3-500) vs maxima p40')
    print(m[['time', 'field', 'live', 'live_p30', 'live_p40', 'live_p50', 'dead']].to_string(index=False))
    print('\nTotals by time point (green live):')
    for t, g in m.groupby('time'):
        print(f'  {t}: components={int(g.live.sum())}  p30={int(g.live_p30.sum())}  p40={int(g.live_p40.sum())}  '
              f'p50={int(g.live_p50.sum())}  ratio(p40/comp)={g.live_p40.sum() / g.live.sum():.2f}')
    print('\nall channels p40 totals (dead too):')
    for t, g in m.groupby('time'):
        dead40 = int(g.dead_p40.sum())
        deadc = int(g.dead.sum())
        print(f'  {t}: red components={deadc} red maxima40={dead40}')


if __name__ == '__main__':
    main()
