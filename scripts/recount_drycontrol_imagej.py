# -*- coding: utf-8 -*-
"""recount_drycontrol_imagej.py — LIVE-DEAD_316L-control-wet-vs-air-dried_20261216 (316L 对照, repeat 1) LIVE/DEAD 计数

数据集: 共享夹 Live_Dead Bacteria Test/LIVE-DEAD_316L-control-wet-vs-air-dried_20261216/repeat 1
        58 张 tif (等型号: <cond>-<g|r><n>.tif), 湿法 vs 完全风干 (dry) 两条流程,
        仅 316L 抛光不锈钢对照样品。文件名里的时间 = 接触时间 (h): 3 / 3.5 / 5 / 7,
        后缀 dry = 完全风干流程; 5 组有一张红通道漏写成 "5h-r1.tif" (按 5h 第 1 视野配对)。

计数引擎: ImageJ 1.54 headless + 宏 count_livedead.ijm (自适应阈值 = 背景众数 + 40,
          Analyze Particles size = 15-500 px — 2026-11-05 主人定口径)。
          QC 图 (每粒子蓝圈+编号) 一并输出。

输出: <DS>/imagej_counts/            (livedead_raw_counts.csv, livedead_summary.csv, qc/)
      E:/LabToolbox/output/drycontrol_20261216/  (镜像)

用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/recount_drycontrol_imagej.py
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import shutil
import subprocess
import tempfile

import numpy as np
import pandas as pd

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-wet-vs-air-dried_20261216')
OUT = os.path.join(DS, 'imagej_counts')
MIRROR = 'E:/LabToolbox/output/drycontrol_20261216'
IJ = 'E:/ImageJ/ImageJ'
MACRO = os.path.join(IJ, 'macros', 'count_livedead.ijm')
JAVA = os.path.join(IJ, 'jre', 'bin', 'java.exe')
IJAR = os.path.join(IJ, 'ij.jar')
MINPX, MAXPX = 15, 500
AREA_UM2 = 46946.10
K_CM2 = 1e8 / AREA_UM2

# cond token -> (contact time h, protocol)
CONDS = {
    '3':      (3.0, 'wet'),
    '3.5':    (3.5, 'wet'),
    '3.5dry': (3.5, 'dry'),
    '5':      (5.0, 'wet'),
    '5h':     (5.0, 'wet'),
    '5hdry':  (5.0, 'dry'),
    '7h':     (7.0, 'wet'),
}
COND_ORDER = ['3', '3.5', '3.5dry', '5', '5hdry', '7h']
COND_LABEL = {
    '3': '3 h wet', '3.5': '3.5 h wet', '3.5dry': '3.5 h dry',
    '5': '5 h wet', '5hdry': '5 h dry', '7h': '7 h wet',
}


def parse_name(fn: str):
    m = re.match(r'^([0-9.]+(?:h)?(?:dry)?)-([gr])(\d+)\.tif$', fn, re.I)
    if not m:
        return None
    cond, ch, num = m.group(1).lower(), m.group(2).lower(), int(m.group(3))
    if cond not in CONDS:
        raise ValueError(f'unrecognised condition token in {fn}')
    canon = {'5h': '5'}.get(cond, cond)
    if cond == '5hdry':
        canon = '5hdry'
    return canon, ch, num


def run_imagej(directory, out_csv, qc_dir, minpx=MINPX, maxpx=MAXPX):
    fd, args_path = tempfile.mkstemp(suffix='.txt', prefix='ijdry_')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(directory.replace('\\', '/') + '\n')
        f.write(out_csv.replace('\\', '/') + '\n')
        f.write(qc_dir.replace('\\', '/') + '\n')
        f.write(f'{minpx}\n{maxpx}\n')
    env = dict(os.environ, JAVA_TOOL_OPTIONS='-Dfile.encoding=UTF-8')
    try:
        p = subprocess.run([JAVA, '-cp', IJAR, 'ij.ImageJ', '-batch', MACRO, args_path],
                           env=env, capture_output=True, text=True, timeout=3600)
    finally:
        try:
            os.unlink(args_path)
        except OSError:
            pass
    rows = []
    with open(out_csv, encoding='utf-8') as fh:
        for row in csv.DictReader(fh):
            fn = (row.get('filename') or '').strip()
            if fn.lower().endswith('.tif'):
                rows.append(dict(filename=fn, chan_used=row.get('chan_used'),
                                 bg=int(float(row['bg'])), thresh=int(float(row['thresh'])),
                                 count=int(float(row['count']))))
    return rows, (p.stdout or '') + (p.stderr or '')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repdir', default=os.path.join(DS, 'repeat 1'))
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--mirror', default=MIRROR)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    qc_dir = os.path.join(args.out, 'qc')
    os.makedirs(qc_dir, exist_ok=True)
    os.makedirs(args.mirror, exist_ok=True)

    files = sorted(f for f in os.listdir(args.repdir) if f.lower().endswith('.tif'))
    pairs = {}
    for f in files:
        parsed = parse_name(f)
        if parsed is None:
            print('SKIP (unparsed):', f)
            continue
        cond, ch, num = parsed
        pairs.setdefault((cond, num), {})[ch] = f
    print(f'{len(files)} tif -> {len(pairs)} field pairs')

    raw_csv = os.path.join(args.mirror, '_imagej_out.csv')
    rows, log = run_imagej(args.repdir, raw_csv, qc_dir)
    print(log.strip()[-800:])
    ct = {r['filename']: r for r in rows}
    print(f'ImageJ returned {len(rows)} image rows')
    missing = [f for f in files if f not in ct]
    if missing:
        print('MISSING from ImageJ output:', missing)

    recs = []
    for (cond, num), ch in sorted(pairs.items(), key=lambda kv: (COND_ORDER.index(kv[0][0]), kv[0][1])):
        g, r = ch.get('g'), ch.get('r')
        if not (g and r):
            print(f'UNPAIRED {cond} #{num}: {ch}')
        live = ct[g]['count'] if g and g in ct else np.nan
        dead = ct[r]['count'] if r and r in ct else np.nan
        tot = live + dead
        recs.append(dict(condition=cond, label=COND_LABEL[cond], time_h=CONDS[cond][0],
                         protocol=CONDS[cond][1], field=num,
                         g_image=g or '', r_image=r or '',
                         g_chan=ct[g]['chan_used'] if g and g in ct else '',
                         r_chan=ct[r]['chan_used'] if r and r in ct else '',
                         g_bg=ct[g]['bg'] if g and g in ct else np.nan,
                         r_bg=ct[r]['bg'] if r and r in ct else np.nan,
                         g_thresh=ct[g]['thresh'] if g and g in ct else np.nan,
                         r_thresh=ct[r]['thresh'] if r and r in ct else np.nan,
                         live=live, dead=dead, total=tot,
                         dead_fraction=(dead / tot if tot and tot > 0 else np.nan),
                         viability_pct=(live / tot * 100 if tot and tot > 0 else np.nan)))
    df = pd.DataFrame(recs)
    df.to_csv(os.path.join(args.out, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')

    # ---- condition summary (field = replicate here: one coupon, no sub-sample averaging possible)
    srows = []
    for cond in COND_ORDER:
        g = df[df.condition == cond].dropna(subset=['live', 'dead'])
        if g.empty:
            continue
        srows.append(dict(
            condition=cond, label=COND_LABEL[cond], time_h=CONDS[cond][0],
            protocol=CONDS[cond][1], n_fields=len(g),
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
    summ.to_csv(os.path.join(args.out, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')

    # ---- mirror
    for f in ('livedead_raw_counts.csv', 'livedead_summary.csv'):
        shutil.copy2(os.path.join(args.out, f), os.path.join(args.mirror, f))

    pd.set_option('display.width', 250)
    print(summ[['label', 'n_fields', 'live_mean', 'dead_mean', 'total_mean',
                'dead_fraction_pooled', 'dead_fraction_sd', 'viability_pct_pooled']].to_string(index=False))
    print(df[['condition', 'field', 'live', 'dead', 'total', 'dead_fraction',
              'g_chan', 'r_chan', 'g_bg', 'r_bg', 'g_thresh', 'r_thresh']].to_string(index=False))


if __name__ == '__main__':
    main()
