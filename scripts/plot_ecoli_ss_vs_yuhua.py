# -*- coding: utf-8 -*-
"""plot_ecoli_ss_vs_yuhua.py — 本次 20261218 repeat 1 对照 vs Yuhua Quan 博士论文 抛光不锈钢 (S.S) 上 E. coli 结果

本次: 20261218 repeat 1, 316L 抛光对照, fume-hood 20 min 染色, clump-split 计数; 每视野均值 × K_CM2
      (live=绿, dead=红; 3h n=5, 5h n=5, 7h n=6 fields)
Yuhua Quan thesis (PhD_Thesis_Yuhua_Quan_Final.pdf) S.S 对照, E. coli, LIVE/DEAD (Image-Pro Plus 计数, 单位 CFU/cm²),
  从论文柱状图读出的柱高 (均值, 近似 ±0.2×10⁵):
    Fig 7.2–7.4 (Si-DLC 章, N=10, error bars 2×SE):  1h L3.0 D3.4 / 3h L2.2 D5.5 / 5h L2.7 D5.6
    Fig 7.47–7.49 (LIPSS 章, N=6, error bars 2×SD): 1h L6.5 D2.1 / 3h L5.1 D4.6 / 5h L3.3 D2.7
  1h L6.5×10⁵ etc (×10⁵ CFU/cm²)
输出: <20261218 dataset>/figures/ecoli_control_vs_yuhua_20261218.png + ecoli_control_vs_yuhua_values.csv
      personal + mirror copies
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/plot_ecoli_ss_vs_yuhua.py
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
MIRROR = 'E:/LabToolbox/output/ecoli_control_comparison_20261218'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_repeat1_20261218')
AREA_UM2 = 46946.10
K = 1e8 / AREA_UM2 / 1e5   # objects per field -> ×10⁵ cells/cm²

# Yuhua Quan thesis S.S control values, ×10⁵ CFU/cm² (digitised bar heights from figures)
YUHUA = {
    'Yuhua S.S — Fig 7.2–7.4 (N = 10)': {
        '1h': (3.0, 3.4), '3h': (2.2, 5.5), '5h': (2.7, 5.6)},
    'Yuhua S.S — Fig 7.47–7.49 (N = 6)': {
        '1h': (6.5, 2.1), '3h': (5.1, 4.6), '5h': (3.3, 2.7)},
}
TIMES = ['1h', '3h', '5h', '7h']
LIVE_C, DEAD_C = '#2ca02c', '#d62728'


def main():
    d = pd.read_csv(NEW_RAW)
    rows = []
    for t in TIMES:
        g = d[d.time == t]
        if len(g):
            rows.append(dict(source='This run (Dec 2026, clump-split)', time=t, n=len(g),
                             live=g.live.mean() * K, dead=g.dead.mean() * K,
                             live_sd=g.live.std(ddof=1) * K, dead_sd=g.dead.std(ddof=1) * K,
                             total=g.total.mean() * K, total_sd=g.total.std(ddof=1) * K,
                             note='mean per field ± SD (total)'))
        else:
            rows.append(dict(source='This run (Dec 2026, clump-split)', time=t, n=0,
                             live=np.nan, dead=np.nan, live_sd=np.nan, dead_sd=np.nan,
                             total=np.nan, total_sd=np.nan, note='not measured'))
    for src, dd in YUHUA.items():
        for t in TIMES:
            if t in dd:
                l, de = dd[t]
                rows.append(dict(source=src, time=t, n=np.nan, live=l, dead=de,
                                 live_sd=np.nan, dead_sd=np.nan, total=l + de, total_sd=np.nan,
                                 note='bar heights read from thesis figures (±0.2)'))
            else:
                rows.append(dict(source=src, time=t, n=0, live=np.nan, dead=np.nan,
                                 live_sd=np.nan, dead_sd=np.nan, total=np.nan, total_sd=np.nan,
                                 note='not measured'))
    vals = pd.DataFrame(rows)

    sources = ['This run (Dec 2026, clump-split)'] + list(YUHUA.keys())
    short = ['This run\n(Dec 2026)', 'Yuhua S.S\nFig 7.2–7.4', 'Yuhua S.S\nFig 7.47–7.49']

    fig, ax = plt.subplots(figsize=(11.5, 4.9))
    width = 0.62
    gap = 0.5
    cursor = 0.0
    xs, gcs = [], []
    for t in TIMES:
        start = cursor
        for s in sources:
            xs.append(cursor)
            cursor += 1.0
        gcs.append((start + cursor - 1) / 2.0)
        cursor += gap
    xi = 0
    maxv = 0
    leg = {'live': False, 'dead': False}
    for ti, t in enumerate(TIMES):
        for si, s in enumerate(sources):
            r = vals[(vals.source == s) & (vals.time == t)].iloc[0]
            x = xs[xi]
            xi += 1
            if not np.isfinite(r.total) or r.total <= 0:
                ax.text(x, 0.6, 'n/a', ha='center', va='bottom', fontsize=7.2, color='0.5',
                        rotation=90)
                continue
            ax.bar(x, r.live, width=width, color=LIVE_C, edgecolor='black', linewidth=0.6,
                   label='Live' if not leg['live'] else None)
            leg['live'] = True
            ax.bar(x, r.dead, width=width, bottom=r.live, color=DEAD_C, edgecolor='black',
                   linewidth=0.6, label='Dead' if not leg['dead'] else None)
            leg['dead'] = True
            if np.isfinite(r.total_sd):
                ax.errorbar(x, r.total, yerr=r.total_sd, fmt='none', ecolor='black',
                            elinewidth=0.8, capsize=2.5)
            maxv = max(maxv, r.total + (r.total_sd if np.isfinite(r.total_sd) else 0))

    ax.set_xticks(xs)
    ax.set_xticklabels([short[i % len(sources)] for i in range(len(xs))], fontsize=6.9,
                       rotation=30, ha='right', rotation_mode='anchor')
    for c, t in zip(gcs, TIMES):
        ax.text(c, maxv * 1.06, t, ha='center', va='bottom', fontsize=11.5, fontweight='bold')
    ax.set_ylabel('E. coli on polished stainless steel\n(×10⁵ cells cm⁻², live + dead)')
    ax.set_ylim(0, maxv * 1.20)
    ax.set_title('E. coli on polished stainless steel: this run vs Yuhua Quan thesis S.S control',
                 fontsize=11.5, pad=22)
    ax.legend(fontsize=8, loc='lower center', bbox_to_anchor=(0.5, 1.005), ncol=2, frameon=False)
    ax.set_axisbelow(True)
    ax.yaxis.grid(True, ls=':', lw=0.6, color='0.75')

    foot = ('Data sources: This run — 20261218 repeat 1, 316L polished control, fume-hood 20 min staining, '
            'clump-split count; mean per field ± SD (total)\n'
            '3 h / 5 h: 5 fields, 7 h: 6 fields; 46 946.10 µm² · Yuhua Quan PhD thesis '
            '(PhD_Thesis_Yuhua_Quan_Final.pdf), S.S control, E. coli, LIVE/DEAD,\n'
            'reported as CFU/cm² — Fig 7.2–7.4 (Si-DLC chapter, N = 10, 2×SE) and Fig 7.47–7.49 '
            '(LIPSS chapter, N = 6, 2×SD); bar heights read from the thesis charts (±0.2×10⁵),\n'
            'thesis error bars not digitised; 7 h not measured in the thesis · Stacked live (green) + dead (red) = total; '
            'cells cm⁻² here = CFU cm⁻² as labelled in the thesis.')
    fig.text(0.5, 0.012, foot, ha='center', va='bottom', fontsize=6.3, color='0.3')
    fig.subplots_adjust(left=0.10, right=0.985, top=0.89, bottom=0.335)

    out = os.path.join(DS_NEW, 'figures')
    png = os.path.join(out, 'ecoli_control_vs_yuhua_20261218.png')
    fig.savefig(png, dpi=200)
    for dd in (MIRROR, PERSONAL):
        os.makedirs(dd, exist_ok=True)
        fig.savefig(os.path.join(dd, os.path.basename(png)), dpi=200)
    csv = os.path.join(DS_NEW, 'ecoli_control_vs_yuhua_values.csv')
    vals.to_csv(csv, index=False, encoding='utf-8-sig')
    vals.to_csv(os.path.join(MIRROR, os.path.basename(csv)), index=False, encoding='utf-8-sig')
    vals.to_csv(os.path.join(PERSONAL, os.path.basename(csv)), index=False, encoding='utf-8-sig')
    print(vals.round(2).to_string(index=False))
    print('saved', png)


if __name__ == '__main__':
    main()
