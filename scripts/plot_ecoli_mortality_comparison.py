# -*- coding: utf-8 -*-
"""plot_ecoli_mortality_comparison.py — 红比例 (red fraction, %; 操作性代理) 对比图
(a) 过往盖玻片法 3 组 E. coli Control (r1) + 本次 20261218 repeat 1 316L Control (菌种未确认)
(b) 本次 vs Yuhua Quan 论文 抛光不锈钢 (S.S) E. coli 两组系列 (论文单位 CFU/cm², 仅取论文 dead/(live+dead) 比例)
红比例 = pooled red / (green + red) × 100 (同一时间点各视野 green、red 求和); green/red 计数只是操作性代理, 不是已验证的活/死细胞。
输出: <20261218 dataset>/figures/ecoli_mortality_comparison_20261218.png + ecoli_mortality_comparison_values.csv
person 用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/plot_ecoli_mortality_comparison.py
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

# Yuhua Quan thesis S.S control, ×10⁵ CFU/cm²: (live, dead) read from bar charts
YUHUA_DLC = {'1h': (3.0, 3.4), '3h': (2.2, 5.5), '5h': (2.7, 5.6)}
YUHUA_LIPSS = {'1h': (6.5, 2.1), '3h': (5.1, 4.6), '5h': (3.3, 2.7)}


def pooled_red_pct(df, t):
    g = df[df.time == t]
    if len(g) == 0 or g[['live', 'dead']].sum().sum() == 0:
        return np.nan
    return g.dead.sum() / (g.live.sum() + g.dead.sum()) * 100.0


def main():
    d515 = pd.read_csv(P515)
    d515 = d515[(d515.area == 'c') & (d515.repeat == 'repeat1')]
    dA = pd.read_csv(A_RAW)
    dA = dA[(dA.area == 'c') & (dA.repeat == 'repeat 1')]
    dB = pd.read_csv(B_RAW)
    dB = dB[(dB.area == 'c') & (dB.repeat == 'repeat 1')]
    dN = pd.read_csv(NEW_RAW)

    A_times = ['3h', '5h', '7h']
    B_times = ['1h', '3h', '5h', '7h']

    pa = {
        '515 nm coverslip r1': [pooled_red_pct(d515, t) for t in A_times],
        '650 nm Batch A r1': [pooled_red_pct(dA, t) for t in A_times],
        '650 nm Batch B r1': [pooled_red_pct(dB, t) for t in A_times],
        'This run — 316L control (red proxy)': [pooled_red_pct(dN, t) for t in A_times],
    }
    pb = {
        'This run — 316L control (red proxy)': [pooled_red_pct(dN, t) for t in B_times],
        'Yuhua S.S — Fig 7.2–7.4': [YUHUA_DLC[t][1] / sum(YUHUA_DLC[t]) * 100 if t in YUHUA_DLC else np.nan for t in B_times],
        'Yuhua S.S — Fig 7.47–7.49': [YUHUA_LIPSS[t][1] / sum(YUHUA_LIPSS[t]) * 100 if t in YUHUA_LIPSS else np.nan for t in B_times],
    }

    rows = []
    for panel, times, d in [('a_cover_slip_controls', A_times, pa), ('b_vs_yuhua', B_times, pb)]:
        for s, vals in d.items():
            for t, v in zip(times, vals):
                rows.append(dict(panel=panel, series=s, time=t, red_fraction_pct=v))
    out_csv = pd.DataFrame(rows)

    colors_a = ['#9e9e9e', '#ff7f0e', '#9467bd', '#1f77b4']
    colors_b = ['#1f77b4', '#8c564b', '#e377c2']

    fig, axes = plt.subplots(1, 2, figsize=(14.4, 5.6))
    for ax, times, d, colors, title in [
            (axes[0], A_times, pa, colors_a, '(a) Past coverslip controls vs this run — red fraction'),
            (axes[1], B_times, pb, colors_b, '(b) This run vs Yuhua Quan thesis S.S — red fraction')]:
        series = list(d.keys())
        n = len(series)
        x = np.arange(len(times), dtype=float)
        w = 0.8 / n
        for i, s in enumerate(series):
            vals = d[s]
            xs = x - 0.4 + w * (i + 0.5)
            v = [0 if (v is None or not np.isfinite(v)) else v for v in vals]
            ax.bar(xs, v, width=w * 0.92, color=colors[i], edgecolor='black', linewidth=0.5, label=s)
            for xx, vv, raw in zip(xs, v, vals):
                if raw is not None and np.isfinite(raw):
                    ax.text(xx, vv + 1.2, f'{vv:.0f}', ha='center', va='bottom', fontsize=6.6)
            for xx, vv, raw in zip(xs, v, vals):
                if raw is None or not np.isfinite(raw):
                    ax.text(xx, 1.5, 'n/a', ha='center', va='bottom', fontsize=6.5, color='0.45',
                            rotation=90)
        ax.set_xticks(x)
        ax.set_xticklabels(times, fontsize=9)
        ax.set_ylim(0, 100)
        ax.set_ylabel('Red fraction = red / (green + red) × 100, %\n(red = operational dead proxy)', fontsize=8.5)
        ax.set_title(title, fontsize=11)
        ax.legend(fontsize=7.0, loc='upper right', frameon=False)
        ax.set_axisbelow(True)
        ax.yaxis.grid(True, ls=':', lw=0.6, color='0.78')

    foot = ('Red fraction = pooled red / (green + red) × 100 per time point (fields summed); green/red channel '
            'detections are operational proxies, not verified live/dead cell counts; this run species not confirmed · '
            '515 nm coverslip: LIVE-DEAD_515nm-coverslip_20260826 repeat 1 Controls (E. coli), ImageJ 3–500 px\n'
            '650 nm: LIVE-DEAD_650nm-batchA_20261014 & _batchB_20261111, E. coli repeat 1 Control c, ImageJ 15–500 px · '
            'this run: 20261218 repeat 1 316L polished control, clump-split (20–500 px + >500 px Find Maxima p40); '
            '5 fields per bar (7 h: 6)\n'
            '(b) Yuhua Quan PhD thesis (PhD_Thesis_Yuhua_Quan_Final.pdf), S.S control, E. coli, reported in CFU/cm²: '
            'Fig 7.2–7.4 (Si-DLC chapter, N = 10) and Fig 7.47–7.49 (LIPSS chapter, N = 6); dead/(live+dead) ratio '
            'computed from bar heights read from the charts (±0.2×10⁵), error bars not digitised\n'
            'thesis ends at 5 h; this run values same as (a). Unit note: this run bars are red fractions of detection '
            'counts (proxies), not CFU-derived viability.')
    fig.text(0.5, 0.012, foot, ha='center', va='bottom', fontsize=6.6, color='0.3')
    fig.subplots_adjust(left=0.055, right=0.988, top=0.90, bottom=0.29, wspace=0.14)

    out = os.path.join(DS_NEW, 'figures')
    png = os.path.join(out, 'ecoli_mortality_comparison_20261218.png')
    fig.savefig(png, dpi=200)
    for dd in (MIRROR, PERSONAL):
        os.makedirs(dd, exist_ok=True)
        fig.savefig(os.path.join(dd, os.path.basename(png)), dpi=200)
    csv = os.path.join(DS_NEW, 'ecoli_mortality_comparison_values.csv')
    out_csv.to_csv(csv, index=False, encoding='utf-8-sig')
    out_csv.to_csv(os.path.join(MIRROR, os.path.basename(csv)), index=False, encoding='utf-8-sig')
    out_csv.to_csv(os.path.join(PERSONAL, os.path.basename(csv)), index=False, encoding='utf-8-sig')
    print(out_csv.round(1).to_string(index=False))
    print('saved', png)


if __name__ == '__main__':
    main()
