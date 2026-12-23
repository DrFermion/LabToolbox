# -*- coding: utf-8 -*-
"""plot_ecoli_ss_vs_yuhua.py — 本次 20261218 repeat 1 316L 对照 vs Yuhua Quan 博士论文 抛光不锈钢 (S.S) E. coli 结果

两类量测单位不同，分列左右轴，不换算也不等同：
  * This run: 20261218 repeat 1, 316L 抛光对照, fume-hood 20 min 染色, clump-split 计数 (20–500 px + >500 px Find Maxima p40);
    单位 = detections cm⁻² (绿色 + 红色通道计数, live/dead 只是操作性代理; 不是 CFU; 菌种未确认)
    3h n=5, 5h n=5, 7h n=6 fields; 每视野均值 × K 换算
  * Yuhua Quan thesis (PhD_Thesis_Yuhua_Quan_Final.pdf) S.S 对照, E. coli, LIVE/DEAD (Image-Pro Plus 计数),
    论文报告单位 CFU/cm²; 从柱状图读出的柱高 (均值, 近似 ±0.2×10⁵):
    Fig 7.2–7.4 (Si-DLC 章, N=10, error bars 2×SE):  1h L3.0 D3.4 / 3h L2.2 D5.5 / 5h L2.7 D5.6
    Fig 7.47–7.49 (LIPSS 章, N=6, error bars 2×SD): 1h L6.5 D2.1 / 3h L5.1 D4.6 / 5h L3.3 D2.7
输出: <20261218 dataset>/figures/ecoli_control_vs_yuhua_20261218.png + ecoli_control_vs_yuhua_values.csv
      personal + mirror copies
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/plot_ecoli_ss_vs_yuhua.py
"""
from __future__ import annotations

import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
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
K = 1e8 / AREA_UM2 / 1e5   # objects per field -> ×10⁵ per cm² (units stated per row)
NEW_SRC = 'This run (316L control, detections cm⁻², Dec 2026)'
UNIT_NEW = '×10⁵ detections cm⁻² (green + red; operational proxies; not CFU)'
UNIT_YUHUA = '×10⁵ CFU cm⁻² (reported in thesis; E. coli)'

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
    d = d[d.time.isin(TIMES)]
    rows = []
    for t in TIMES:
        g = d[d.time == t]
        if len(g):
            rows.append(dict(source=NEW_SRC, time=t, n=len(g),
                             live=g.live.mean() * K, dead=g.dead.mean() * K,
                             live_sd=g.live.std(ddof=1) * K, dead_sd=g.dead.std(ddof=1) * K,
                             total=g.total.mean() * K, total_sd=g.total.std(ddof=1) * K,
                             unit=UNIT_NEW, axis='left (this run)',
                             species='not recorded / unverified',
                             note='mean per field ± SD (total); detections, not CFU'))
        else:
            rows.append(dict(source=NEW_SRC, time=t, n=0,
                             live=np.nan, dead=np.nan, live_sd=np.nan, dead_sd=np.nan,
                             total=np.nan, total_sd=np.nan, unit=UNIT_NEW,
                             axis='left (this run)', species='not recorded / unverified',
                             note='not measured'))
    for src, dd in YUHUA.items():
        for t in TIMES:
            if t in dd:
                l, de = dd[t]
                rows.append(dict(source=src, time=t, n=np.nan, live=l, dead=de,
                                 live_sd=np.nan, dead_sd=np.nan, total=l + de, total_sd=np.nan,
                                 unit=UNIT_YUHUA, axis='right (thesis CFU)',
                                 species='E. coli (thesis)', note='bar heights read from thesis figures (±0.2)'))
            else:
                rows.append(dict(source=src, time=t, n=0, live=np.nan, dead=np.nan,
                                 live_sd=np.nan, dead_sd=np.nan, total=np.nan, total_sd=np.nan,
                                 unit=UNIT_YUHUA, axis='right (thesis CFU)',
                                 species='E. coli (thesis)', note='not measured'))
    vals = pd.DataFrame(rows)

    sources = [NEW_SRC] + list(YUHUA.keys())
    short = ['This run\n316L control\ndetections cm⁻²',
             'Yuhua S.S\nFig 7.2–7.4\nCFU cm⁻² (reported)',
             'Yuhua S.S\nFig 7.47–7.49\nCFU cm⁻² (reported)']

    fig, axL = plt.subplots(figsize=(12.4, 5.8))
    axR = axL.twinx()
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
    maxL = 0.0
    maxR = 0.0
    leg = {'g': False, 'r': False}
    for t in TIMES:
        for si, s in enumerate(sources):
            r = vals[(vals.source == s) & (vals.time == t)].iloc[0]
            ax = axL if si == 0 else axR
            x = xs[xi]
            xi += 1
            ymax = maxL if si == 0 else maxR
            if not np.isfinite(r.total) or r.total <= 0:
                ax.text(x, (0.03 if si == 0 else 0.03), 'n/a', transform=ax.get_xaxis_transform(),
                        ha='center', va='bottom', fontsize=7.2, color='0.5', rotation=90)
                continue
            ax.bar(x, r.live, width=width, color=LIVE_C, edgecolor='black', linewidth=0.6,
                   label=('Green detections (SYTO 9) — live proxy' if si == 0 and not leg['g'] else None))
            if si == 0:
                leg['g'] = True
            ax.bar(x, r.dead, width=width, bottom=r.live, color=DEAD_C, edgecolor='black',
                   linewidth=0.6, label=('Red detections (PI) — dead proxy' if si == 0 and not leg['r'] else None))
            if si == 0:
                leg['r'] = True
            if np.isfinite(r.total_sd):
                ax.errorbar(x, r.total, yerr=r.total_sd, fmt='none', ecolor='black',
                            elinewidth=0.8, capsize=2.5)
            top = r.total + (r.total_sd if np.isfinite(r.total_sd) else 0)
            if si == 0:
                maxL = max(maxL, top)
            else:
                maxR = max(maxR, top)

    axL.set_ylim(0, maxL * 1.20)
    axR.set_ylim(0, maxR * 1.20)
    axL.set_xticks(xs)
    axL.set_xticklabels([short[i % len(sources)] for i in range(len(xs))], fontsize=6.9,
                        rotation=30, ha='right', rotation_mode='anchor')
    for c, t in zip(gcs, TIMES):
        axL.text(c, 1.01, t, transform=axL.get_xaxis_transform(), ha='center', va='bottom',
                 fontsize=10.5, fontweight='bold')
    axL.set_ylabel('Left axis — this run: ×10⁵ detections cm⁻²\n(green + red; operational proxies)', fontsize=9.5)
    axR.set_ylabel('Right axis — Yuhua thesis: ×10⁵ CFU cm⁻²\n(as reported; E. coli)', fontsize=9.5)
    fig.suptitle('316L polished control: this run (detections cm⁻²) vs Yuhua Quan thesis S.S control '
                 '(reported CFU cm⁻²)', fontsize=10.5, y=0.985)
    h1, l1 = axL.get_legend_handles_labels()
    h2 = [plt.Line2D([], [], linestyle='none', label='Right-axis bars: Yuhua reported CFU cm⁻² (E. coli)')]
    fig.legend(h1 + h2, l1 + [h2[0].get_label()], fontsize=7.2, loc='upper center',
               bbox_to_anchor=(0.5, 0.953), ncol=3, frameon=False, handlelength=1.6, columnspacing=1.2)
    axL.set_axisbelow(True)
    axL.yaxis.grid(True, ls=':', lw=0.6, color='0.75')

    foot = ('This run — 20261218 repeat 1, 316L polished control, fume-hood 20 min staining, clump-split count '
            '(20–500 px + >500 px by Find Maxima p40); 3 h / 5 h: 5 fields, 7 h: 6 fields; 46 946.10 µm²;\n'
            'mean per field ± SD (total); units = detections cm⁻² (green + red fluorescence detections, '
            'operational live/dead proxies; not CFU; species not confirmed in this dataset).\n'
            'Yuhua Quan PhD thesis (PhD_Thesis_Yuhua_Quan_Final.pdf), S.S control, E. coli, LIVE/DEAD, reported '
            'as CFU/cm² — Fig 7.2–7.4 (N = 10, 2×SE) and Fig 7.47–7.49 (N = 6, 2×SD);\n'
            'bar heights read from the charts (±0.2×10⁵), error bars not digitised; 7 h not measured in the '
            'thesis. The left axis (detections cm⁻²) and right axis (CFU cm⁻², E. coli) are different '
            'quantities and are not equivalent.')
    fig.text(0.5, 0.012, foot, ha='center', va='bottom', fontsize=6.2, color='0.3')
    fig.subplots_adjust(left=0.10, right=0.90, top=0.80, bottom=0.35)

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
