# -*- coding: utf-8 -*-
"""plot_ecoli_control_comparison.py — E. coli 对照 (Control) 菌数: 过往盖玻片法 3 组 vs 本次 repeat 1 堆叠柱状图

三组过往 (盖玻片法, E. coli, Control 区):
  * 515 nm 盖玻片 — LIVE-DEAD_515nm-coverslip_20260826 repeat1, Control (ImageJ 3–500 px)
  * 650 nm Batch A — LIVE-DEAD_650nm-batchA_20261014, E. coli repeat 1, Control (ImageJ 15–500 px)
  * 650 nm Batch B — LIVE-DEAD_650nm-batchB_20261111, E. coli repeat 1, Control (ImageJ 15–500 px)
本次:
  * 20261218 repeat 1 (fume-hood 20 min, 316L 抛光对照) — clump-split 计数 (20–500 px + >500 px Find Maxima p40)
图: live (绿) + dead (红) 堆叠, 柱 = 每视野均值, 误差棒 = 总菌 SD across fields.
输出: <20261218 dataset>/figures/ecoli_control_comparison_clumpsplit_20261218.png
      <20261218 dataset>/ecoli_control_comparison_values.csv
      personal folder copies
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/plot_ecoli_control_comparison.py
"""
from __future__ import annotations

import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
        'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test')
DS_NEW = os.path.join(BASE, 'LIVE-DEAD_316L-control-fumehood-20min_20261218')
NEW_RAW = os.path.join(DS_NEW, 'imagej_counts_clumpsplit', 'livedead_raw_counts.csv')
P515 = 'E:/LabToolbox/scripts/output/recount_livedead_515/515nm_coverslip/livedead_raw_counts.csv'
A_RAW = os.path.join(BASE, 'LIVE-DEAD_650nm-batchA_20261014', 'imagej_counts_min15', 'E.coli',
                     'livedead_raw_counts.csv')
B_RAW = os.path.join(BASE, 'LIVE-DEAD_650nm-batchB_20261111', 'imagej_counts_min15', 'E.coli',
                     'livedead_raw_counts.csv')
MIRROR = 'E:/LabToolbox/output/ecoli_control_comparison_20261218'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_repeat1_20261218')
TIMES = ['3h', '5h', '7h']
SOURCES = ['515 nm coverslip\nr1 (Aug)', '650 nm Batch A\nr1 (Oct)', '650 nm Batch B\nr1 (Nov)',
           'This run (316L ctrl)\n20261218 r1 (Dec)']
LIVE_C, DEAD_C = '#2ca02c', '#d62728'


def stats_from(df, t):
    g = df[df.time == t]
    return dict(n=len(g), live=g.live.mean(), live_sd=g.live.std(ddof=1),
                dead=g.dead.mean(), dead_sd=g.dead.std(ddof=1), total=g.total.mean(),
                total_sd=g.total.std(ddof=1),
                pooled_red_pct=g.dead.sum() / g.total.sum() * 100 if len(g) else np.nan)


def main():
    d515 = pd.read_csv(P515)
    d515 = d515[(d515.area == 'c') & (d515.repeat == 'repeat1')].copy()
    dA = pd.read_csv(A_RAW)
    dA = dA[(dA.area == 'c') & (dA.repeat == 'repeat 1')].copy()
    dB = pd.read_csv(B_RAW)
    dB = dB[(dB.area == 'c') & (dB.repeat == 'repeat 1')].copy()
    dNew = pd.read_csv(NEW_RAW)[['time', 'field', 'live', 'dead', 'total']].copy()

    sets = [('515nm_coverslip_r1', d515), ('650nm_batchA_r1', dA),
            ('650nm_batchB_r1', dB), ('20261218_r1_clumpsplit', dNew)]

    rows = []
    for si, (name, df) in enumerate(sets):
        for t in TIMES:
            s = stats_from(df, t)
            if s['n'] == 0:
                continue
            species = 'not recorded / unverified' if name.startswith('20261218') else 'E. coli (past set)'
            rows.append(dict(source=name, time=t, species=species,
                             count_note='objects per field; segmentation rule differs by dataset', **s))
    vals = pd.DataFrame(rows)
    cols = ['source', 'time', 'species', 'n', 'live', 'live_sd', 'dead', 'dead_sd', 'total', 'total_sd',
            'pooled_red_pct', 'count_note']
    vals = vals[cols]

    fig, ax = plt.subplots(figsize=(11.5, 4.9))
    xpos = []
    labels = []
    group_centers = []
    gap = 0.22   # gap between time clusters
    width = 0.62
    cursor = 0.0
    for ti, t in enumerate(TIMES):
        start = cursor
        for si in range(len(sets)):
            xpos.append(cursor)
            cursor += 1.0
        group_centers.append((start + cursor - 1.0) / 2.0)
        cursor += gap * 2

    xi = 0
    maxv = 0
    for ti, t in enumerate(TIMES):
        for si, (name, _) in enumerate(sets):
            r = vals[(vals.source == name) & (vals.time == t)]
            x = xpos[xi]
            xi += 1
            if r.empty:
                ax.text(x, 0.015 * 1, 'n/a', ha='center', va='bottom', fontsize=7.5,
                        color='0.45', rotation=90)
                continue
            r = r.iloc[0]
            ax.bar(x, r.live, width=width, color=LIVE_C, edgecolor='black', linewidth=0.6,
                   label='Green detections (SYTO 9) — live proxy' if (ti == 0 and si == 0) else None)
            ax.bar(x, r.dead, width=width, bottom=r.live, color=DEAD_C, edgecolor='black',
                   linewidth=0.6, label='Red detections (PI) — dead proxy' if (ti == 0 and si == 0) else None)
            ax.errorbar(x, r.total, yerr=r.total_sd, fmt='none', ecolor='black',
                        elinewidth=0.8, capsize=2.5)
            maxv = max(maxv, r.total + r.total_sd)

    ax.set_xticks(xpos)
    ax.set_xticklabels([SOURCES[si % len(sets)] for si in range(len(xpos))], fontsize=7.0,
                       rotation=32, ha='right', rotation_mode='anchor')
    for c, t in zip(group_centers, TIMES):
        ax.text(c, maxv * 1.06, {3: '3 h', 5: '5 h', 7: '7 h'}[int(t[:-1])], ha='center',
                va='bottom', fontsize=11.5, fontweight='bold')
    ax.set_ylabel('Detections per field (green + red)\noperational proxies\nspecies unverified (this run)',
                  fontsize=8.5)
    ax.set_ylim(0, maxv * 1.19)
    ax.set_title('Control: green + red detections per field, past coverslip runs (E. coli) vs this run '
                 '(316L control; species unverified)', fontsize=11.0, pad=22)
    ax.legend(fontsize=8, loc='lower center', bbox_to_anchor=(0.5, 1.005), ncol=2, frameon=False)
    ax.set_axisbelow(True)
    ax.yaxis.grid(True, ls=':', lw=0.6, color='0.75')

    foot = ('Data sources & counting rules:\n'
            '515 nm coverslip — LIVE-DEAD_515nm-coverslip_20260826 repeat 1, Control c (5 fields, E. coli); '
            'ImageJ 3–500 px · no 7 h in this set\n'
            '650 nm Batch A — LIVE-DEAD_650nm-batchA_20261014 E. coli repeat 1, Control c (5 fields); '
            'ImageJ 15–500 px · 650 nm Batch B — LIVE-DEAD_650nm-batchB_20261111 E. coli repeat 1, Control c (5 fields); ImageJ 15–500 px\n'
            'This run — 20261218 repeat 1, 316L polished control, fume-hood 20 min staining (3 h / 5 h: 5 fields, 7 h: 6 fields); '
            'clump-split count (20–500 px + >500 px by Find Maxima p40); species not recorded / unverified\n'
            'Bars = mean per field, green + red detections stacked (operational live/dead proxies, not verified cells); '
            'error bars = SD of total per field; n = fields (sub-samples of one coupon); counts from different segmentation rules are not equivalent')
    fig.text(0.5, 0.012, foot, ha='center', va='bottom', fontsize=6.4, color='0.3')
    fig.subplots_adjust(left=0.085, right=0.985, top=0.90, bottom=0.34)

    outdir = os.path.join(DS_NEW, 'figures')
    os.makedirs(outdir, exist_ok=True)
    png = os.path.join(outdir, 'ecoli_control_comparison_clumpsplit_20261218.png')
    fig.savefig(png, dpi=200)
    for d in (MIRROR, PERSONAL):
        os.makedirs(d, exist_ok=True)
        fig.savefig(os.path.join(d, os.path.basename(png)), dpi=200)
    csv = os.path.join(DS_NEW, 'ecoli_control_comparison_values.csv')
    vals.to_csv(csv, index=False, encoding='utf-8-sig')
    vals.to_csv(os.path.join(MIRROR, os.path.basename(csv)), index=False, encoding='utf-8-sig')
    vals.to_csv(os.path.join(PERSONAL, os.path.basename(csv)), index=False, encoding='utf-8-sig')
    print(vals.round(1).to_string(index=False))
    print('saved', png)


if __name__ == '__main__':
    main()
