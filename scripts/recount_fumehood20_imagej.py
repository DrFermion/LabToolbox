# -*- coding: utf-8 -*-
"""recount_fumehood20_imagej.py — LIVE-DEAD_316L-control-fumehood-20min_20261218 (316L 对照, repeat 1) LIVE/DEAD 计数

数据集: 共享夹 Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218/repeat 1
        32 张 tif, 结构 repeat 1/<时间点>h/g{n}.tif 与 r{n}.tif (3h 5 对, 5h 5 对, 7h 6 对)。
        仅 316L 抛光不锈钢对照样品; 流程 = rinse 后直接加染剂 → 通风橱 20 min → 直接镜检 (无风干对比)。
        文件名为 g1.tif / r1.tif (不带 -g/-r 后缀), 计数前先复制到暂存目录改名为 <t>-g<n>.tif / <t>-r<n>.tif,
        让 ImageJ 宏的通道规则 (文件名含 -g → 绿通道) 生效。

计数引擎: ImageJ 1.54 headless + 宏 count_livedead.ijm (自适应阈值 = 背景众数 + 40,
          Analyze Particles size = 15-500 px — 2026-11-05 主人定口径)。QC 图 (每粒子蓝圈+编号) 一并输出。

输出: <DS>/imagej_counts/          (livedead_raw_counts.csv, livedead_summary.csv, qc/)
      E:/LabToolbox/output/fumehood20_20261218/  (镜像)

用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/recount_fumehood20_imagej.py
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
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
OUT = os.path.join(DS, 'imagej_counts')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218'
IJ = 'E:/ImageJ/ImageJ'
MACRO = os.path.join(IJ, 'macros', 'count_livedead.ijm')
JAVA = os.path.join(IJ, 'jre', 'bin', 'java.exe')
IJAR = os.path.join(IJ, 'ij.jar')
MINPX, MAXPX = 15, 500
AREA_UM2 = 46946.10
K_CM2 = 1e8 / AREA_UM2

TIMES = [('3h', 3.0, '3'), ('5h', 5.0, '5'), ('7h', 7.0, '7')]


def run_imagej(directory, out_csv, qc_dir, minpx=MINPX, maxpx=MAXPX, circ='0.00-1.00'):
    fd, args_path = tempfile.mkstemp(suffix='.txt', prefix='ijfh20_')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(directory.replace('\\', '/') + '\n')
        f.write(out_csv.replace('\\', '/') + '\n')
        f.write(qc_dir.replace('\\', '/') + '\n')
        f.write(f'{minpx}\n{maxpx}\n{circ}\n')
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
    ap.add_argument('--minpx', type=int, default=MINPX)
    ap.add_argument('--out', default='')
    ap.add_argument('--mirror', default='')
    ap.add_argument('--circ', default='0.00-1.00')
    args = ap.parse_args()
    if not args.out:
        args.out = OUT if args.minpx == MINPX else os.path.join(DS, 'imagej_counts_min%d' % args.minpx)
    if not args.mirror:
        args.mirror = MIRROR if args.minpx == MINPX else MIRROR + '_min%d' % args.minpx
    print('counting: minpx=%d  circularity=%s  out=%s' % (args.minpx, args.circ, args.out), flush=True)
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.mirror, exist_ok=True)
    qc_dir = os.path.join(args.out, 'qc')
    os.makedirs(qc_dir, exist_ok=True)
    stage = os.path.join(args.mirror, '_staged_ascii')
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)

    pairs = {}
    for tok, t_h, short in TIMES:
        d = os.path.join(args.repdir, tok)
        if not os.path.isdir(d):
            print('MISSING time folder:', d)
            continue
        for f in sorted(os.listdir(d)):
            m = re.match(r'^([gr])(\d+)\.tif$', f, re.I)
            if not m:
                if f.lower().endswith('.tif'):
                    print('SKIP (unparsed):', tok, f)
                continue
            ch, num = m.group(1).lower(), int(m.group(2))
            pairs.setdefault((short, num), {})[ch] = os.path.join(d, f)
            # staged copy with -g / -r suffix so the ImageJ macro picks the right channel
            shutil.copy2(os.path.join(d, f),
                         os.path.join(stage, f'{short}-{ch}{num}.tif'))

    all_staged = sorted(f for f in os.listdir(stage) if f.lower().endswith('.tif'))
    print(f'{len(all_staged)} staged tif -> {len(pairs)} field pairs')

    raw_csv = os.path.join(args.mirror, '_imagej_out.csv')
    if os.path.exists(raw_csv):
        os.unlink(raw_csv)
    rows, log = run_imagej(stage, raw_csv, qc_dir, minpx=args.minpx, circ=args.circ)
    print(log.strip()[-800:])
    ct = {r['filename']: r for r in rows}
    print(f'ImageJ returned {len(rows)} image rows')
    missing = [f for f in all_staged if f not in ct]
    if missing:
        print('MISSING from ImageJ output:', missing)

    recs = []
    for (short, num), ch in sorted(pairs.items(), key=lambda kv: ([t[2] for t in TIMES].index(kv[0][0]), kv[0][1])):
        tok, t_h = next((t[0], t[1]) for t in TIMES if t[2] == short)
        g, r = ch.get('g'), ch.get('r')
        if not (g and r):
            print(f'UNPAIRED {short}-{num}: {ch}')
        gs, rs = f'{short}-g{num}.tif', f'{short}-r{num}.tif'
        cg, cr = ct.get(gs), ct.get(rs)
        live = cg['count'] if cg else np.nan
        dead = cr['count'] if cr else np.nan
        tot = live + dead
        recs.append(dict(time=tok, time_h=t_h, field=num,
                         g_image=(os.path.relpath(g, args.repdir).replace('\\', '/') if g else ''),
                         r_image=(os.path.relpath(r, args.repdir).replace('\\', '/') if r else ''),
                         g_chan=cg['chan_used'] if cg else '',
                         r_chan=cr['chan_used'] if cr else '',
                         g_bg=cg['bg'] if cg else np.nan, r_bg=cr['bg'] if cr else np.nan,
                         g_thresh=cg['thresh'] if cg else np.nan, r_thresh=cr['thresh'] if cr else np.nan,
                         live=live, dead=dead, total=tot,
                         dead_fraction=(dead / tot if tot and tot > 0 else np.nan),
                         viability_pct=(live / tot * 100 if tot and tot > 0 else np.nan)))
    df = pd.DataFrame(recs)
    df.to_csv(os.path.join(args.out, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')

    srows = []
    for tok, t_h, short in TIMES:
        g = df[df.time == tok].dropna(subset=['live', 'dead'])
        if g.empty:
            continue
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
    summ.to_csv(os.path.join(args.out, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')

    for f in ('livedead_raw_counts.csv', 'livedead_summary.csv'):
        shutil.copy2(os.path.join(args.out, f), os.path.join(args.mirror, f))
    shutil.rmtree(stage, ignore_errors=True)

    pd.set_option('display.width', 250)
    print(summ[['time', 'n_fields', 'live_mean', 'dead_mean', 'total_mean',
                'dead_fraction_pooled', 'dead_fraction_sd', 'viability_pct_pooled']].to_string(index=False))
    print(df[['time', 'field', 'live', 'dead', 'total', 'dead_fraction',
              'g_chan', 'r_chan', 'g_bg', 'r_bg', 'g_thresh', 'r_thresh']].to_string(index=False))


if __name__ == '__main__':
    main()
