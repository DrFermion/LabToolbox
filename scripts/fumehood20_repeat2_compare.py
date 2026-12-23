# -*- coding: utf-8 -*-
"""fumehood20_repeat2_compare.py — LIVE-DEAD_316L-control-fumehood-20min_20261218
repeat 2 recount summary (clump-split, with documented field exclusions) + repeat 1 vs repeat 2 comparison.

Exclusions: fumehood20_repeat2_exclusions_20261221.csv (level=cell rows, time+field; user decision 2026-12-21).
Excluded fields are shown in the figures as grey x, not used in primary selected-field bars / means / SDs / tests
(all-field checks that include them are labelled; overlap diagnostic uses all 18 fields).

Reads:
  <DS>/imagej_counts_clumpsplit/livedead_raw_counts.csv          (repeat 1)
  <DS>/imagej_counts_clumpsplit_repeat2/livedead_raw_counts.csv (repeat 2)
  acquisition_qc.csv from both
Writes:
  <DS>/fumehood20_condition_summary_clumpsplit_repeat2.csv
  <DS>/fumehood20_repeat1_vs_repeat2_comparison.csv
  <DS>/fumehood20_repeat1_vs_repeat2_welch.csv
  <DS>/imagej_counts_clumpsplit_repeat2/verify_region_counts_cv2.csv
  <DS>/figures/fumehood20_repeat1_vs_repeat2_clumpsplit_20261221.png
  mirror copies in E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2/

Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/fumehood20_repeat2_compare.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common  # noqa: E402

import cv2
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
import tifffile
from scipy import stats

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
IC1 = os.path.join(DS, 'imagej_counts_clumpsplit')
IC2 = os.path.join(DS, 'imagej_counts_clumpsplit_repeat2')
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
FIGDIR = os.path.join(DS, 'figures')
MIRROR2 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2'
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
K_CM2 = 1e8 / 46946.10
MINPX = 20  # minimum particle size (px), user decision 2026-12-21
LIVE_C, DEAD_C, BAR_C = '#2ca02c', '#d62728', '#1f77b4'
EXCL_C = '#555555'


EXPECTED_EXCLUSIONS = {('3h', 3), ('5h', 6)}


def load_exclusions() -> set:
    return common.load_exclusions(EXCL_PATH, expected=EXPECTED_EXCLUSIONS)


def keymask(df: pd.DataFrame, excl: set) -> pd.Series:
    return df.apply(lambda r: (str(r['time']).strip(), int(r['field'])) in excl, axis=1)


def condition_summary(df: pd.DataFrame, population: str = 'all fields (no exclusions applied)') -> pd.DataFrame:
    rows = []
    for t in ORDER:
        g = df[df.time == t]
        rows.append(dict(
            time=t, label=LAB[t], time_h=float(g.time_h.iloc[0]), n_fields=len(g),
            min_particle_px=MINPX, population=population,
            live_mean=g.live.mean(), live_sd=g.live.std(ddof=1),
            dead_mean=g.dead.mean(), dead_sd=g.dead.std(ddof=1),
            total_mean=g.total.mean(), total_sd=g.total.std(ddof=1),
            total_density=g.total.mean() * K_CM2, total_density_sd=g.total.std(ddof=1) * K_CM2,
            live_density=g.live.mean() * K_CM2, dead_density=g.dead.mean() * K_CM2,
            pooled_mortality=g.dead.sum() / g.total.sum() * 100,
            field_mort_mean=g.dead_fraction.mean() * 100,
            field_mort_sd=g.dead_fraction.std(ddof=1) * 100,
            pooled_viability=g.live.sum() / g.total.sum() * 100,
            live_min=int(g.live.min()), live_max=int(g.live.max()),
            dead_min=int(g.dead.min()), dead_max=int(g.dead.max()),
            total_min=int(g.total.min()), total_max=int(g.total.max()),
            mort_min=g.dead_fraction.min() * 100, mort_max=g.dead_fraction.max() * 100))
    return pd.DataFrame(rows)


def welch_rows(r1: pd.DataFrame, r2: pd.DataFrame) -> pd.DataFrame:
    rows = []

    def one(scope, a, b, A, B):
        rows.append(dict(scope=scope, pair=f'{a} vs {b}', n_a=len(A), n_b=len(B),
                         p_total=float(stats.ttest_ind(B.total, A.total, equal_var=False).pvalue),
                         p_live=float(stats.ttest_ind(B.live, A.live, equal_var=False).pvalue),
                         p_dead=float(stats.ttest_ind(B.dead, A.dead, equal_var=False).pvalue),
                         p_dead_fraction=float(stats.ttest_ind(B.dead_fraction, A.dead_fraction,
                                                               equal_var=False).pvalue)))
    for scope, df in (('repeat 1', r1), ('repeat 2', r2)):
        for a, b in (('3h', '5h'), ('3h', '7h'), ('5h', '7h')):
            one(scope, a, b, df[df.time == a], df[df.time == b])
    for t in ORDER:
        rows.append(dict(scope='repeat 1 vs repeat 2', pair=f'{t}: repeat 1 vs repeat 2',
                         n_a=int((r1.time == t).sum()), n_b=int((r2.time == t).sum()),
                         p_total=float(stats.ttest_ind(r2[r2.time == t].total, r1[r1.time == t].total,
                                                       equal_var=False).pvalue),
                         p_live=float(stats.ttest_ind(r2[r2.time == t].live, r1[r1.time == t].live,
                                                      equal_var=False).pvalue),
                         p_dead=float(stats.ttest_ind(r2[r2.time == t].dead, r1[r1.time == t].dead,
                                                      equal_var=False).pvalue),
                         p_dead_fraction=float(stats.ttest_ind(r2[r2.time == t].dead_fraction,
                                                               r1[r1.time == t].dead_fraction,
                                                               equal_var=False).pvalue)))
    return pd.DataFrame(rows)


def verify_r2_region_counts(raw2: pd.DataFrame) -> pd.DataFrame:
    return common.verify_region_counts(raw2, os.path.join(DS, 'repeat 2'), MIRROR2, minpx=MINPX)


def draw(c1: pd.DataFrame, c2: pd.DataFrame, r1: pd.DataFrame, r2: pd.DataFrame,
         r2_ex: pd.DataFrame, out_base: str) -> None:
    """r2 = included repeat-2 fields; r2_ex = excluded repeat-2 fields (grey x, not used)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 7.6), gridspec_kw=dict(wspace=0.26))
    x = np.arange(len(ORDER))
    wbar = 0.34
    handles = [mpatches.Patch(facecolor=LIVE_C, edgecolor='black', label='Green-channel detections (SYTO 9) — live proxy'),
               mpatches.Patch(facecolor=DEAD_C, edgecolor='black', label='Red-channel detections (PI) — dead proxy')]
    for i, t in enumerate(ORDER):
        ex_t = r2_ex[r2_ex.time == t]
        for j, (c, df, hatch) in enumerate(((c1, r1, None), (c2, r2, '///'))):
            row = c[c.time == t].iloc[0]
            pos = x[i] + (j - 0.5) * (wbar + 0.05)
            lm, dm = row.live_mean * K_CM2, row.dead_mean * K_CM2
            ax1.bar(pos, lm, width=wbar, color=LIVE_C, edgecolor='black', linewidth=0.6,
                    hatch=hatch, alpha=1.0 if j == 0 else 0.75)
            ax1.bar(pos, dm, width=wbar, bottom=lm, color=DEAD_C, edgecolor='black',
                    linewidth=0.6, hatch=hatch, alpha=1.0 if j == 0 else 0.75)
            tot, err = lm + dm, row.total_sd * K_CM2
            ax1.errorbar(pos, tot, yerr=err, fmt='none', ecolor='black', elinewidth=0.9, capsize=3)
            g = df[df.time == t]
            jit = np.linspace(-0.11, 0.11, len(g))
            ax1.plot(pos + jit, g.total * K_CM2, marker='o', ms=2.6, mfc='none',
                     mec='black', mew=0.6, ls='none')
            top = max(tot + err, g.total.max() * K_CM2)
            if j == 1 and len(ex_t):
                top = max(top, ex_t.total.max() * K_CM2)
            ax1.text(pos, top * 1.035, f'{row.pooled_viability:.0f}%', ha='center',
                     va='bottom', fontsize=7.1)
            # panel B
            vf = g.dead_fraction.values * 100
            ax2.bar(pos, row.field_mort_mean, width=wbar, color=BAR_C, edgecolor='black',
                    linewidth=0.6, alpha=0.85 if j == 0 else 0.55, hatch=hatch)
            ax2.errorbar(pos, row.field_mort_mean, yerr=row.field_mort_sd, fmt='none',
                         ecolor='black', elinewidth=0.9, capsize=3)
            ax2.plot(pos + np.linspace(-0.10, 0.10, len(vf)), vf, marker='o', ms=3.0,
                     mfc='white', mec='black', mew=0.6, ls='none')
            topb = max(vf.max(), row.field_mort_mean + row.field_mort_sd)
            if j == 1 and len(ex_t):
                topb = max(topb, ex_t.dead_fraction.max() * 100)
            topb += 7.0
            ax2.text(pos, topb, f'{row.pooled_mortality:.1f}%', ha='center', va='bottom',
                     fontsize=6.6)
        if len(ex_t):
            pos = x[i] + 0.5 * (wbar + 0.05)   # repeat-2 bar position
            ax1.plot(np.full(len(ex_t), pos), ex_t.total * K_CM2, marker='x', ms=8.0,
                     mew=1.9, color=EXCL_C, ls='none', zorder=6)
            ax2.plot(np.full(len(ex_t), pos), ex_t.dead_fraction.values * 100, marker='x', ms=8.0,
                     mew=1.9, color=EXCL_C, ls='none', zorder=6)

    ax1.set_xticks(x)
    ax1.set_xticklabels([LAB[t] for t in ORDER], fontsize=9)
    ax1.set_ylabel('Detections cm$^{-2}$ (green + red)')
    ax1.set_title('Green + red detection density, pooled green fraction on top', fontsize=10.5)
    ax1.legend(handles=handles, fontsize=7.6, loc='upper left', frameon=False)
    ax1.set_axisbelow(True)
    ax1.yaxis.grid(True, ls=':', lw=0.6, color='0.75')
    ax1.ticklabel_format(axis='y', style='sci', scilimits=(0, 0))
    allmax = max(r1.total.max(), r2.total.max(), (r2_ex.total.max() if len(r2_ex) else 0))
    ax1.set_ylim(0, allmax * K_CM2 * 1.35)

    ax2.set_xticks(x)
    ax2.set_xticklabels([LAB[t] for t in ORDER], fontsize=9)
    ax2.set_ylabel('Red fraction (%) — dead proxy')
    ax2.set_title('Red fraction (bar = field mean, dots = fields)', fontsize=10.5)
    ax2.set_axisbelow(True)
    ax2.yaxis.grid(True, ls=':', lw=0.6, color='0.75')
    fmax = max(r1.dead_fraction.max(), r2.dead_fraction.max(), (r2_ex.dead_fraction.max() if len(r2_ex) else 0))
    ax2.set_ylim(0, max(fmax * 100 * 1.22, 60.0))

    n_ex = len(r2_ex)
    foot_lines = [
        "316L polished control, fume-hood 20 min staining  ·  repeat 1 (18 Dec 2026, 16 fields) vs "
        "repeat 2 (21 Dec 2026, 18 fields; 2 excluded)",
        f"dual-channel clump-split: threshold = background mode + 40  ·  {MINPX}–500 px regions  ·  "
        ">500 px regions split by Find Maxima (prominence 40)  ·  ×40 field 46 946.10 µm²",
        "solid bar = repeat 1  ·  hatched bar = repeat 2  ·  error bars = SD across fields  ·  "
        "dots = individual fields  ·  number above bar = pooled value",
    ]
    if n_ex:
        foot_lines.append("grey × = excluded from primary selected-field bars/stats: 3 h field 3, 5 h field 6 "
                          "·  see fumehood20_repeat2_exclusions_20261221.csv")
    foot_lines.append("repeat 2 exposure varied between images (report §2)")
    foot = chr(10).join(foot_lines)
    fig.text(0.5, 0.012, foot, ha='center', va='bottom', fontsize=7.4, color='0.35', linespacing=1.5)
    fig.subplots_adjust(left=0.075, right=0.985, top=0.93, bottom=0.27)
    out = out_base + '.png'
    fig.savefig(out, dpi=200)
    fig.savefig(os.path.join(MIRROR2, os.path.basename(out)), dpi=200)
    print('saved', out)


def main() -> None:
    r1 = pd.read_csv(os.path.join(IC1, 'livedead_raw_counts.csv'))
    r2_all = pd.read_csv(os.path.join(IC2, 'livedead_raw_counts.csv'))
    common.validate_raw_counts_table(r1, expected_rows=16, minpx=MINPX)
    common.validate_raw_counts_table(r2_all, expected_rows=18, minpx=MINPX)
    excl = load_exclusions()
    mask = keymask(r2_all, excl)
    r2_ex = r2_all[mask].copy()
    r2 = r2_all[~mask].copy()
    print('excluded repeat-2 fields:', [(str(r.time), int(r.field)) for _, r in r2_ex.iterrows()])
    c1 = condition_summary(r1, 'repeat 1: all fields (no exclusions applied)')
    c2 = condition_summary(r2, 'repeat 2: selected fields (post hoc exclusions applied)')
    c2_all = condition_summary(r2_all, 'repeat 2: all fields (before exclusions)')
    c2_all.to_csv(os.path.join(DS, 'fumehood20_condition_summary_clumpsplit_repeat2_allfields.csv'),
                  index=False, encoding='utf-8-sig')
    c2_all.to_csv(os.path.join(MIRROR2, 'fumehood20_condition_summary_clumpsplit_repeat2_allfields.csv'),
                  index=False, encoding='utf-8-sig')

    os.makedirs(MIRROR2, exist_ok=True)
    c2.to_csv(os.path.join(DS, 'fumehood20_condition_summary_clumpsplit_repeat2.csv'), index=False,
              encoding='utf-8-sig')
    c2.to_csv(os.path.join(MIRROR2, 'fumehood20_condition_summary_clumpsplit_repeat2.csv'),
              index=False, encoding='utf-8-sig')

    comp = pd.DataFrame({'time': ORDER})
    num_cols = [c for c in c1.columns if c not in ('time', 'label', 'population')]
    for col in num_cols:
        comp[f'{col}_r1'] = c1[col].values
        comp[f'{col}_r2'] = c2[col].values
    comp['population_r1'] = c1.population.values
    comp['population_r2'] = c2.population.values
    comp['delta_total_density_pct'] = (c2.total_density.values / c1.total_density.values - 1) * 100
    comp['delta_pooled_mortality_pp'] = c2.pooled_mortality.values - c1.pooled_mortality.values
    comp['delta_pooled_viability_pp'] = c2.pooled_viability.values - c1.pooled_viability.values
    comp.to_csv(os.path.join(DS, 'fumehood20_repeat1_vs_repeat2_comparison.csv'), index=False,
                encoding='utf-8-sig')
    comp.to_csv(os.path.join(MIRROR2, 'fumehood20_repeat1_vs_repeat2_comparison.csv'), index=False,
                encoding='utf-8-sig')

    w = welch_rows(r1, r2)
    w.to_csv(os.path.join(DS, 'fumehood20_repeat1_vs_repeat2_welch.csv'), index=False,
             encoding='utf-8-sig')
    w.to_csv(os.path.join(MIRROR2, 'fumehood20_repeat1_vs_repeat2_welch.csv'), index=False,
             encoding='utf-8-sig')

    v = verify_r2_region_counts(r2_all)
    v.to_csv(os.path.join(IC2, 'verify_region_counts_cv2.csv'), index=False, encoding='utf-8-sig')
    v.to_csv(os.path.join(MIRROR2, 'verify_region_counts_cv2.csv'), index=False, encoding='utf-8-sig')
    # strict validation (unique expected keys, exact True, integral ref==cv2==raw small-region count)
    v_checked = common.check_verification(os.path.join(IC2, 'verify_region_counts_cv2.csv'), r2_all,
                                          minpx=MINPX, expected_rows=36)
    print('region-count crosscheck:', int(v_checked.match.sum()), '/', len(v_checked), 'match')

    draw(c1, c2, r1, r2, r2_ex,
         os.path.join(FIGDIR, 'fumehood20_repeat1_vs_repeat2_clumpsplit_20261221'))
    pd.set_option('display.width', 260)
    print(c2[['time', 'n_fields', 'live_mean', 'dead_mean', 'total_mean', 'total_density',
              'pooled_mortality', 'field_mort_mean', 'field_mort_sd']].round(3).to_string(index=False))
    print(comp[['time', 'total_density_r1', 'total_density_r2', 'delta_total_density_pct',
                'pooled_mortality_r1', 'pooled_mortality_r2', 'delta_pooled_mortality_pp']].round(2).to_string(index=False))
    print(w.round(4).to_string(index=False))


if __name__ == '__main__':
    main()
