# -*- coding: utf-8 -*-
"""plot_fumehood20.py — LIVE-DEAD_316L-control-fumehood-20min_20261218 (316L 对照, repeat 1): 活/死密度 + 死亡率图

输入: <dataset>/imagej_counts/livedead_raw_counts.csv
输出: <dataset>/figures/fumehood20_repeat1.png (+ 镜像 E:/LabToolbox/output/fumehood20_20261218/)
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common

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
    ap.add_argument('--minpx', type=int, default=20)
    ap.add_argument('--method', default='clumpsplit', choices=['components', 'clumpsplit'])
    ap.add_argument('--rep-label', default='repeat 1')
    ap.add_argument('--date-label', default='18 Dec 2026')
    ap.add_argument('--out-prefix', default='fumehood20_repeat1')
    ap.add_argument('--exclusions', default='')
    a = ap.parse_args()
    if a.method == 'clumpsplit':
        part_txt = f'particles {a.minpx}–500 px; regions >500 px visually reviewed (Flash vision consensus; resolved objects only)'
    else:
        part_txt = f'particles {a.minpx}–500 px'
    raw_path = os.path.join(a.ic_dir, 'livedead_raw_counts.csv')
    df_all = pd.read_csv(raw_path)
    is_repeat2 = ('repeat 2' in a.rep_label.lower()
                  or 'repeat2' in os.path.basename(os.path.normpath(a.ic_dir)).lower())
    common.validate_raw_counts_table(df_all, expected_rows=(18 if is_repeat2 else 16), minpx=a.minpx)
    ex_path = a.exclusions
    if not ex_path and is_repeat2:
        ex_path = os.path.join(os.path.dirname(os.path.normpath(a.ic_dir)),
                               'fumehood20_repeat2_exclusions_20261221.csv')
    excl = set()
    if ex_path:
        excl = common.load_exclusions(ex_path, expected=common.EXPECTED_EXCLUSIONS)
    _key = df_all.apply(lambda r: (str(r['time']).strip(), int(r['field'])) in excl, axis=1)
    ex_df = df_all[_key].copy()
    df = df_all[~_key].copy()
    if is_repeat2:
        have_ex = {(str(r['time']).strip(), int(r['field'])) for _, r in ex_df.iterrows()}
        if have_ex != set(common.EXPECTED_EXCLUSIONS) or len(ex_df) != 2:
            raise ValueError(f'R2 primary plot requires both registered exclusion keys; got {sorted(have_ex)}')
        n_per_time = {t: int((df.time == t).sum()) for t in ('3h', '5h', '7h')}
        if n_per_time != {'3h': 4, '5h': 5, '7h': 7}:
            raise ValueError(f'R2 primary plot field counts after exclusions must be 4/5/7, got {n_per_time}')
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
            label='Green-channel detections (SYTO 9) — live proxy')
    ax1.bar(x, dead_m, width=0.62, bottom=live_m, color=DEAD_C, edgecolor='black',
            linewidth=0.6, label='Red-channel detections (PI) — dead proxy')
    tot = live_m + dead_m
    # 2026-12-20 fix: SD of the per-field total (live + dead are paired in the same field);
    # sqrt(SD_live^2 + SD_dead^2) dropped the covariance and mis-sized the error bar.
    err = np.array([df[df.time == t].total.std(ddof=1) * K_CM2 for t in ORDER])
    fieldmax = [max(df[df.time == t].total.max(),
                    ex_df[ex_df.time == t].total.max() if len(ex_df[ex_df.time == t]) else 0) * K_CM2
                for t in ORDER]
    top = np.maximum(tot + err, fieldmax)
    ax1.errorbar(x, tot, yerr=err, fmt='none', ecolor='black', elinewidth=0.9, capsize=3)
    ylim_top = top.max() * 1.30
    for i, (t, v) in enumerate(zip(tot, viab)):
        ax1.text(i, top[i] + ylim_top * 0.03, f'{v:.0f}%', ha='center', va='bottom',
                 fontsize=9)
        g = df[df.time == ORDER[i]]
        ax1.plot(np.full(len(g), i) + np.linspace(-0.18, 0.18, len(g)),
                 g.total * K_CM2, marker='o', ms=3.2, mfc='none', mec='black',
                 mew=0.7, ls='none')
        ext = ex_df[ex_df.time == ORDER[i]]
        if len(ext):
            ax1.plot(np.full(len(ext), i), ext.total * K_CM2, marker='x', ms=8.0, mew=1.9,
                     color='0.33', ls='none', zorder=6)
    ax1.set_xticks(x)
    ax1.set_xticklabels([XLAB[t] for t in ORDER], fontsize=9)
    ax1.set_ylabel('Detections cm$^{-2}$ (green + red)')
    ax1.set_ylim(0, ylim_top)
    ax1.set_title('Green + red detection density, pooled green fraction on top', fontsize=10.5)
    ax1.legend(fontsize=8, loc='upper right', frameon=False)
    ax1.set_axisbelow(True)
    ax1.yaxis.grid(True, ls=':', lw=0.6, color='0.75')
    ax1.ticklabel_format(axis='y', style='sci', scilimits=(0, 0))

    # ---------------- panel B: dead fraction (mortality), field-level dots
    tops_b = []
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
        ext = ex_df[ex_df.time == t]
        if len(ext):
            ax2.plot(np.full(len(ext), i), ext.dead_fraction.values * 100, marker='x', ms=8.0,
                     mew=1.9, color='0.33', ls='none', zorder=6)
            top_b = max(top_b, ext.dead_fraction.max() * 100 + 4.0)
        tops_b.append(top_b)
        ax2.text(i, top_b, f'pooled\n{100 * g.dead.sum() / g.total.sum():.1f}%',
                 ha='center', va='bottom', fontsize=7.6)
    ax2.set_xticks(x)
    ax2.set_xticklabels([XLAB[t] for t in ORDER], fontsize=9)
    ax2.set_ylabel('Red fraction (%) — dead proxy')
    ax2.set_ylim(0, max(max(tops_b) * 1.12, 66.0))
    ax2.set_title('Red fraction (bar = field mean, dots = fields)', fontsize=10.5)
    ax2.set_axisbelow(True)
    ax2.yaxis.grid(True, ls=':', lw=0.6, color='0.75')

    if a.method == 'clumpsplit':
        foot = (f'316L polished control, fume-hood 20 min staining, {a.rep_label} ({a.date_label}) · ImageJ 1.54, '
                'threshold = background mode + 40\n'
                f'particles {a.minpx}–500 px counted once; regions >500 px reviewed by DeepSeek Flash vision '
                '(3-call consensus; resolved objects only, artifacts and unresolved dense aggregates 0) · '
                '×40 field 46 946.10 µm² · error bars = SD across fields\n'
                'one coupon per time point, n = fields (sub-samples of one coupon)')
        if len(ex_df):
            foot = foot + chr(10) + 'grey × = excluded field (shown; not used in primary selected-field bars/stats)'
        fig.text(0.5, 0.015, foot, ha='center', va='bottom', fontsize=7.4, color='0.35')
        fig.subplots_adjust(left=0.075, right=0.985, top=0.90,
                            bottom=0.23 + (0.05 if len(ex_df) else 0.0))
    else:
        fig.text(0.5, 0.015,
                 f'316L polished control, fume-hood 20 min staining, {a.rep_label} ({a.date_label}) · ImageJ 1.54, '
                 f'threshold = background mode + 40, {part_txt}, ×40 field 46 946.10 µm²\n'
                 'error bars = SD across fields · one coupon per time point, n = fields (sub-samples of one coupon)',
                 ha='center', va='bottom', fontsize=7.4, color='0.35')
        fig.subplots_adjust(left=0.075, right=0.985, top=0.90, bottom=0.22)
    out = os.path.join(a.outdir, a.out_prefix + a.suffix + '.png')
    fig.savefig(out, dpi=200)
    fig.savefig(os.path.join(a.mirror, a.out_prefix + a.suffix + '.png'), dpi=200)
    print('saved', out)


if __name__ == '__main__':
    main()
