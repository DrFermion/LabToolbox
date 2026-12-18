# -*- coding: utf-8 -*-
"""plot_fumehood20.py — LIVE-DEAD_316L-control-fumehood-20min_20261218 (316L 对照, repeat 1): 活/死密度 + 死亡率图

输入: <dataset>/imagej_counts/livedead_raw_counts.csv
输出: <dataset>/figures/fumehood20_repeat1.png (+ 镜像 E:/LabToolbox/output/fumehood20_20261218/)
"""
from __future__ import annotations

import argparse
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
RAW = os.path.join(DS, 'imagej_counts', 'livedead_raw_counts.csv')
FIGDIR = os.path.join(DS, 'figures')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218'
ORDER = ['3h', '5h', '7h']
XLAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
K_CM2 = 1e8 / 46946.10
LIVE_C, DEAD_C = '#2ca02c', '#d62728'
BAR_C = '#1f77b4'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ic-dir', default=os.path.join(DS, 'imagej_counts'))
    ap.add_argument('--outdir', default=FIGDIR)
    ap.add_argument('--mirror', default=MIRROR)
    ap.add_argument('--suffix', default='')
    ap.add_argument('--minpx', type=int, default=15)
    ap.add_argument('--method', default='components', choices=['components', 'clumpsplit'])
    a = ap.parse_args()
    if a.method == 'clumpsplit':
        part_txt = f'particles {a.minpx}–500 px; regions >500 px split by Find Maxima (prominence 40)'
    else:
        part_txt = f'particles {a.minpx}–500 px'
    raw_path = os.path.join(a.ic_dir, 'livedead_raw_counts.csv')
    df = pd.read_csv(raw_path)
    os.makedirs(a.outdir, exist_ok=True)
    os.makedirs(a.mirror, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.6),
                                   gridspec_kw=dict(wspace=0.28))
    x = np.arange(len(ORDER))

    # ---------------- panel A: stacked densities (live + dead), pooled viability above
    live_m, dead_m, live_sd, dead_sd, viab = [], [], [], [], []
    for t in ORDER:
        g = df[df.time == t]
        live_m.append(g.live.mean() * K_CM2)
        dead_m.append(g.dead.mean() * K_CM2)
        live_sd.append(g.live.std(ddof=1) * K_CM2)
        dead_sd.append(g.dead.std(ddof=1) * K_CM2)
        viab.append(g.live.sum() / g.total.sum() * 100)
    live_m, dead_m = np.array(live_m), np.array(dead_m)
    ax1.bar(x, live_m, width=0.62, color=LIVE_C, edgecolor='black', linewidth=0.6,
            label='Live (SYTO 9)')
    ax1.bar(x, dead_m, width=0.62, bottom=live_m, color=DEAD_C, edgecolor='black',
            linewidth=0.6, label='Dead / membrane-compromised (PI)')
    tot = live_m + dead_m
    err = np.sqrt(np.array(live_sd) ** 2 + np.array(dead_sd) ** 2)
    fieldmax = [df[df.time == t].total.max() * K_CM2 for t in ORDER]
    top = np.maximum(tot + err, fieldmax)
    ax1.errorbar(x, tot, yerr=err, fmt='none', ecolor='black', elinewidth=0.9, capsize=3)
    ylim_top = top.max() * 1.22
    for i, (t, v) in enumerate(zip(tot, viab)):
        ax1.text(i, top[i] + ylim_top * 0.03, f'{v:.0f}%', ha='center', va='bottom',
                 fontsize=9)
        g = df[df.time == ORDER[i]]
        ax1.plot(np.full(len(g), i) + np.linspace(-0.18, 0.18, len(g)),
                 g.total * K_CM2, marker='o', ms=3.2, mfc='none', mec='black',
                 mew=0.7, ls='none')
    ax1.set_xticks(x)
    ax1.set_xticklabels([XLAB[t] for t in ORDER], fontsize=9)
    ax1.set_ylabel('Bacteria (cells cm$^{-2}$)')
    ax1.set_ylim(0, ylim_top)
    ax1.set_title('Live + dead density, pooled viability on top', fontsize=10.5)
    ax1.legend(fontsize=8, loc='upper right', frameon=False)
    ax1.set_axisbelow(True)
    ax1.yaxis.grid(True, ls=':', lw=0.6, color='0.75')
    ax1.ticklabel_format(axis='y', style='sci', scilimits=(0, 0))

    # ---------------- panel B: dead fraction (mortality), field-level dots
    for i, t in enumerate(ORDER):
        g = df[df.time == t]
        vf = g.dead_fraction.values * 100
        ax2.bar(i, vf.mean(), width=0.62, color=BAR_C, edgecolor='black', linewidth=0.6,
                alpha=0.85)
        ax2.errorbar(i, vf.mean(), yerr=vf.std(ddof=1), fmt='none', ecolor='black',
                     elinewidth=0.9, capsize=3)
        jit = np.linspace(-0.16, 0.16, len(vf))
        ax2.plot(i + jit, vf, marker='o', ms=3.6, mfc='white', mec='black', mew=0.7,
                 ls='none')
        top_b = max(vf.max(), vf.mean() + vf.std(ddof=1)) + 4.0
        ax2.text(i, top_b, f'pooled\n{100 * g.dead.sum() / g.total.sum():.1f}%',
                 ha='center', va='bottom', fontsize=7.6)
    ax2.set_xticks(x)
    ax2.set_xticklabels([XLAB[t] for t in ORDER], fontsize=9)
    ax2.set_ylabel('Mortality, dead fraction (%)')
    ax2.set_ylim(0, 66)
    ax2.set_title('Dead fraction (bar = field mean, dots = fields)', fontsize=10.5)
    ax2.set_axisbelow(True)
    ax2.yaxis.grid(True, ls=':', lw=0.6, color='0.75')

    if a.method == 'clumpsplit':
        foot = ('316L polished control, fume-hood 20 min staining, repeat 1 (18 Dec 2026) · ImageJ 1.54, '
                'threshold = background mode + 40\n'
                f'particles {a.minpx}–500 px; regions >500 px split by Find Maxima (prominence 40) · '
                '×40 field 46 946.10 µm² · error bars = SD across fields\n'
                'one coupon per time point, n = fields (sub-samples of one coupon)')
        fig.text(0.5, 0.015, foot, ha='center', va='bottom', fontsize=7.4, color='0.35')
        fig.subplots_adjust(left=0.075, right=0.985, top=0.90, bottom=0.23)
    else:
        fig.text(0.5, 0.015,
                 '316L polished control, fume-hood 20 min staining, repeat 1 (18 Dec 2026) · ImageJ 1.54, '
                 f'threshold = background mode + 40, {part_txt}, ×40 field 46 946.10 µm²\n'
                 'error bars = SD across fields · one coupon per time point, n = fields (sub-samples of one coupon)',
                 ha='center', va='bottom', fontsize=7.4, color='0.35')
        fig.subplots_adjust(left=0.075, right=0.985, top=0.90, bottom=0.22)
    out = os.path.join(a.outdir, 'fumehood20_repeat1' + a.suffix + '.png')
    fig.savefig(out, dpi=200)
    fig.savefig(os.path.join(a.mirror, 'fumehood20_repeat1' + a.suffix + '.png'), dpi=200)
    print('saved', out)


if __name__ == '__main__':
    main()
