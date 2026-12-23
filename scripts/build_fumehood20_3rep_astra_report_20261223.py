# -*- coding: utf-8 -*-
"""build_fumehood20_3rep_astra_report_20261223.py — combined repeat 1 + 2 + 3 report
for the fume-hood 20 min 316L polished control dataset (2026-12-23).

Counting rule = 2026-12-22 ASTRA-screened 5–100 px + >100 px Flash-vision consensus
(Option 1 resolved-only; 100–500 px consensus artifact = 1), repeat 2 · 7 h manual review.

Outputs (DS root + figures/):
  fumehood20_3rep_5_100_astra_outlier_trimmed_*_20261223.csv   (fields, summaries, stats)
  figures/fumehood20_3rep_5_100_astra_outlier_trimmed_*_20261223.png (3 per-repeat stacked,
      repeat comparison, overall stacked average, overall overview, repeat-mean summary)
  fumehood20_combined_report_20261223_3repeats_5_100_astra_outlier_trimmed.{md,docx,pdf}
Copies go to the personal folder and the LabToolbox output mirror.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from md_to_docx import md_to_docx  # noqa: E402
import fumehood20_common as common  # noqa: E402

DS = common.DS_ROOT
IC1 = os.path.join(DS, 'imagej_counts_5_100_astra_20261222')
IC2 = os.path.join(DS, 'imagej_counts_5_100_astra_repeat2_manual7h_20261222')
IC3 = os.path.join(DS, 'imagej_counts_5_100_astra_repeat3_20261223')
REPEATS = {'repeat 1': IC1, 'repeat 2': IC2, 'repeat 3': IC3}
REPEATS_ORDER = ['repeat 1', 'repeat 2', 'repeat 3']
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
SCREEN_SUM = 'E:/LabToolbox/output/fumehood20_astra_screen_20261222/all_small_object_screening_summary.csv'
SCREEN_SUM_R3 = 'E:/LabToolbox/output/fumehood20_astra_screen_20261222/all_small_object_screening_summary_repeat3.csv'
FIG = os.path.join(DS, 'figures')
MIRROR = 'E:/LabToolbox/output/fumehood20_combined_3rep_20261223'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_combined_3rep_20261223')
PREFIX = 'fumehood20_3rep_5_100_astra_outlier_trimmed'
STEM = 'fumehood20_combined_report_20261223_3repeats_5_100_astra_outlier_trimmed'
DATE = '20261223'
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
K = 1e8 / 46946.10
RULE_SHORT = ('Counting: 5–100 px = ASTRA-screened high-confidence candidates only; >100 px = Flash-vision '
              'consensus primary; 100–500 px consensus-artifact regions = 1.')
REP_C = {'repeat 1': '#2b6cb0', 'repeat 2': '#c05621', 'repeat 3': '#2f855a'}
REP_MK = {'repeat 1': 'o', 'repeat 2': 's', 'repeat 3': '^'}


def fmt(v, nd=2):
    if pd.isna(v):
        return '—'
    return f'{v:.{nd}f}'


def pfmt(p):
    if pd.isna(p):
        return '—'
    if p < 0.0001:
        return '<0.0001'
    return f'{p:.4f}'


# --------------------------------------------------------------------------- #
# fields and outlier screen
# --------------------------------------------------------------------------- #
def compute_fields(raw, prior):
    """Outlier screen on each repeat x time group (same rule as 2026-12-22 reports)."""
    rows = []
    for rep in REPEATS_ORDER:
        d = raw[rep]
        for t in ORDER:
            g = d[d.time == t].copy().sort_values('field')
            avail = g[~g.field.astype(int).map(lambda f: (rep, t, f) in prior)]
            vals = avail.total.astype(float).to_numpy()
            med = float(np.median(vals))
            mad = float(np.median(np.abs(vals - med)) * 1.4826)
            z = 0.6745 * (vals - med) / mad if mad > 0 else np.zeros_like(vals)
            ratio = vals / med if med > 0 else np.ones_like(vals)
            flags = (ratio < 0.4) | (ratio > 2.5) | (np.abs(z) > 3.5)
            keep_n = len(avail) - int(flags.sum())
            if keep_n < 3:
                order = np.argsort(-np.abs(z))
                flags = np.zeros_like(flags, bool)
                for j in order[:max(0, len(avail) - 3)]:
                    flags[j] = True
            zmap = {int(f): float(z[i]) for i, f in enumerate(avail.field.astype(int))}
            rmap = {int(f): float(ratio[i]) for i, f in enumerate(avail.field.astype(int))}
            fmap = {int(f): bool(flags[i]) for i, f in enumerate(avail.field.astype(int))}
            for _, r in g.iterrows():
                f = int(r.field)
                if (rep, t, f) in prior:
                    st = 'prior exclusion (post hoc, user instruction)'
                elif fmap.get(f, False):
                    st = 'outlier (ASTRA-screened total count outside 0.4–2.5 × median or |modified z| > 3.5)'
                else:
                    st = 'included'
                rows.append(dict(repeat=rep, time=t, field=f, live=int(r.live), dead=int(r.dead),
                                 total=int(r.total), total_density=float(r.total) * K,
                                 red_fraction_pct=(float(r.dead) / r.total * 100 if r.total else np.nan),
                                 group_median_total=med, group_mad_total=mad,
                                 modified_z=zmap.get(f, np.nan), ratio_to_median=rmap.get(f, np.nan),
                                 status=st))
    return pd.DataFrame(rows)


def summarize(fields):
    rows = []
    for rep in REPEATS_ORDER:
        for t in ORDER:
            g = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status == 'included')]
            live = g.live.astype(float)
            dead = g.dead.astype(float)
            total = g.total.astype(float)
            rf = dead / total * 100
            rows.append(dict(repeat=rep, time=t, label=LAB[t], n_fields=len(g),
                             fields=','.join(str(int(x)) for x in g.field),
                             live_mean=live.mean(), live_sd=live.std(ddof=1) if len(g) > 1 else np.nan,
                             dead_mean=dead.mean(), dead_sd=dead.std(ddof=1) if len(g) > 1 else np.nan,
                             total_mean=total.mean(), total_sd=total.std(ddof=1) if len(g) > 1 else np.nan,
                             total_density=total.mean() * K,
                             total_density_sd=(total.std(ddof=1) if len(g) > 1 else np.nan) * K,
                             pooled_red=dead.sum() / total.sum() * 100,
                             field_red_mean=rf.mean(),
                             field_red_sd=rf.std(ddof=1) if len(g) > 1 else np.nan,
                             pooled_viability=live.sum() / total.sum() * 100))
    return pd.DataFrame(rows)


def welch_rows(fields):
    out = []
    for rep in REPEATS_ORDER:
        for a, b in (('3h', '5h'), ('3h', '7h'), ('5h', '7h')):
            A = fields[(fields.repeat == rep) & (fields.time == a) & (fields.status == 'included')]
            B = fields[(fields.repeat == rep) & (fields.time == b) & (fields.status == 'included')]
            row = dict(scope=rep, pair=f'{LAB[a]} vs {LAB[b]}', n_a=len(A), n_b=len(B))
            for col, colname in (('total', 'p_total'), ('live', 'p_live'), ('dead', 'p_dead')):
                row[colname] = float(stats.ttest_ind(B[col].astype(float), A[col].astype(float),
                                                     equal_var=False).pvalue)
            row['p_red_fraction'] = float(stats.ttest_ind((B.dead / B.total).astype(float),
                                                          (A.dead / A.total).astype(float),
                                                          equal_var=False).pvalue)
            out.append(row)
    for a, b in (('repeat 1', 'repeat 2'), ('repeat 1', 'repeat 3'), ('repeat 2', 'repeat 3')):
        for t in ORDER:
            A = fields[(fields.repeat == a) & (fields.time == t) & (fields.status == 'included')]
            B = fields[(fields.repeat == b) & (fields.time == t) & (fields.status == 'included')]
            row = dict(scope=f'{a} vs {b}', pair=LAB[t], n_a=len(A), n_b=len(B))
            for col, colname in (('total', 'p_total'), ('live', 'p_live'), ('dead', 'p_dead')):
                row[colname] = float(stats.ttest_ind(B[col].astype(float), A[col].astype(float),
                                                     equal_var=False).pvalue)
            row['p_red_fraction'] = float(stats.ttest_ind((B.dead / B.total).astype(float),
                                                          (A.dead / A.total).astype(float),
                                                          equal_var=False).pvalue)
            out.append(row)
    return pd.DataFrame(out)


# --------------------------------------------------------------------------- #
# ANOVA family
# --------------------------------------------------------------------------- #
ANOVA_METRICS = [('total', 'Total detections / field'),
                 ('live', 'Green detections / field'),
                 ('dead', 'Red detections / field'),
                 ('red_fraction_pct', 'Red fraction (%)')]


def twoway_anova(fields):
    import statsmodels.formula.api as smf
    from statsmodels.stats.anova import anova_lm
    d0 = fields[fields.status == 'included'].copy()
    rows = []
    for metric, label in ANOVA_METRICS:
        d = d0.copy()
        d['y'] = d[metric].astype(float)
        m = smf.ols('y ~ C(time) * C(repeat)', data=d).fit()
        a = anova_lm(m, typ=2)
        ss_res = float(a.loc['Residual', 'sum_sq'])
        for key, eff in (('C(time)', 'time'), ('C(repeat)', 'repeat'), ('C(time):C(repeat)', 'time × repeat')):
            if key not in a.index:
                continue
            ss = float(a.loc[key, 'sum_sq'])
            rows.append(dict(metric=metric, metric_label=label, effect=eff,
                             ss=ss, df=float(a.loc[key, 'df']), F=float(a.loc[key, 'F']),
                             p=float(a.loc[key, 'PR(>F)']),
                             partial_eta2=(ss / (ss + ss_res)) if (ss + ss_res) > 0 else np.nan))
        rows.append(dict(metric=metric, metric_label=label, effect='residual', ss=ss_res,
                         df=float(a.loc['Residual', 'df']), F=np.nan, p=np.nan, partial_eta2=np.nan))
    return pd.DataFrame(rows)


def oneway_anova(fields):
    from statsmodels.stats.oneway import anova_oneway
    d0 = fields[fields.status == 'included']
    rows = []
    for rep in REPEATS_ORDER:
        for metric, label in ANOVA_METRICS:
            groups = [d0[(d0.repeat == rep) & (d0.time == t)][metric].astype(float).to_numpy()
                      for t in ORDER]
            groups = [g for g in groups if len(g) > 0]
            F, p = stats.f_oneway(*groups)
            k = len(groups)
            n = sum(len(g) for g in groups)
            w = anova_oneway(groups, use_var='unequal')
            kw = stats.kruskal(*groups) if k > 1 else (np.nan, np.nan)
            rows.append(dict(repeat=rep, metric=metric, metric_label=label, n_groups=k, n_obs=n,
                             df_num=k - 1, df_denom=n - k, F=float(F), p=float(p),
                             welch_F=float(w.statistic), welch_df_num=float(w.df_num),
                             welch_df_denom=float(w.df_denom), welch_p=float(w.pvalue),
                             kruskal_H=float(kw[0]), kruskal_p=float(kw[1])))
    return pd.DataFrame(rows)


def tukey_tables(fields):
    from statsmodels.stats.multicomp import pairwise_tukeyhsd
    d0 = fields[fields.status == 'included']
    out = []
    for rep in REPEATS_ORDER:
        for metric in ('total', 'red_fraction_pct'):
            d = d0[d0.repeat == rep]
            if d.time.nunique() < 2:
                continue
            res = pairwise_tukeyhsd(d[metric].astype(float), d['time'])
            tab = pd.DataFrame(res.summary().data[1:], columns=res.summary().data[0])
            for _, r in tab.iterrows():
                out.append(dict(repeat=rep, metric=metric, group1=str(r['group1']), group2=str(r['group2']),
                                meandiff=float(r['meandiff']), p_adj=float(r['p-adj']),
                                lower=float(r['lower']), upper=float(r['upper']),
                                reject=bool(r['reject'])))
    return pd.DataFrame(out)


def repeat_level_tables(fields):
    """Repeat-level means (n = 3 per time point) + one-way ANOVA across time on those means."""
    d0 = fields[fields.status == 'included']
    rows = []
    for rep in REPEATS_ORDER:
        for t in ORDER:
            g = d0[(d0.repeat == rep) & (d0.time == t)]
            rows.append(dict(repeat=rep, time=t, n_fields=len(g),
                             total_density=g.total.mean() * K,
                             green_density=g.live.mean() * K,
                             red_density=g.dead.mean() * K,
                             red_fraction_pct=g.dead.sum() / g.total.sum() * 100))
    rl = pd.DataFrame(rows)
    summ = []
    for t in ORDER:
        g = rl[rl.time == t]
        summ.append(dict(time=t, n_repeats=len(g),
                         density_mean=g.total_density.mean(),
                         density_sd=g.total_density.std(ddof=1),
                         green_mean=g.green_density.mean(), green_sd=g.green_density.std(ddof=1),
                         red_mean=g.red_density.mean(), red_sd=g.red_density.std(ddof=1),
                         red_frac_mean=g.red_fraction_pct.mean(), red_frac_sd=g.red_fraction_pct.std(ddof=1),
                         density_values='; '.join(f'{v:.3f}' for v in g.total_density),
                         red_frac_values='; '.join(f'{v:.2f}' for v in g.red_fraction_pct)))
    summ = pd.DataFrame(summ)
    from statsmodels.stats.oneway import anova_oneway
    an = []
    for col in ('total_density', 'green_density', 'red_density', 'red_fraction_pct'):
        groups = [rl[rl.time == t][col].astype(float).to_numpy() for t in ORDER]
        F, p = stats.f_oneway(*groups)
        w = anova_oneway(groups, use_var='unequal')
        kw = stats.kruskal(*groups)
        an.append(dict(scope='time effect on repeat means (n=3 per time)', metric=col,
                       df_num=2, df_denom=6, F=float(F), p=float(p),
                       welch_F=float(w.statistic), welch_df_denom=float(w.df_denom),
                       welch_p=float(w.pvalue), kruskal_H=float(kw[0]), kruskal_p=float(kw[1])))
    return rl, summ, pd.DataFrame(an)


# --------------------------------------------------------------------------- #
# figures
# --------------------------------------------------------------------------- #
def _mpl():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    return plt


def stacked_repeat_figure(fields, out_png, rep):
    """Per-repeat green + red stacked detection density (outlier-trimmed fields)."""
    plt = _mpl()
    LIVE_C, DEAD_C = '#2ca02c', '#d62728'
    fig, ax = plt.subplots(figsize=(9.4, 5.5))
    x = np.arange(len(ORDER))
    green_m, red_m, err, gfrac, ns = [], [], [], [], []
    dots, exs = [], []
    for j, t in enumerate(ORDER):
        inc = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status == 'included')]
        ex = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status != 'included')]
        green_m.append(inc.live.mean() * K)
        red_m.append(inc.dead.mean() * K)
        err.append(inc.total.std(ddof=1) * K if len(inc) > 1 else 0)
        gfrac.append(inc.live.sum() / inc.total.sum() * 100 if inc.total.sum() else np.nan)
        ns.append(len(inc))
        dots.append((j, inc.total.to_numpy(dtype=float) * K))
        exs.append((j, ex.total.to_numpy(dtype=float) * K))
    green_m = np.array(green_m); red_m = np.array(red_m); err = np.array(err)
    ax.bar(x, green_m / 1e6, width=0.62, color=LIVE_C, edgecolor='black', linewidth=0.6,
           label='Green-channel detections (SYTO 9) — live proxy')
    ax.bar(x, red_m / 1e6, width=0.62, bottom=green_m / 1e6, color=DEAD_C, edgecolor='black',
           linewidth=0.6, label='Red-channel detections (PI) — dead proxy')
    tot = (green_m + red_m) / 1e6
    ax.errorbar(x, tot, yerr=err / 1e6, fmt='none', ecolor='black', elinewidth=0.9, capsize=3)
    for j, vals in dots:
        if len(vals):
            off = np.linspace(-0.15, 0.15, len(vals)) if len(vals) > 1 else np.zeros(1)
            ax.plot(j + off, vals / 1e6, 'o', ms=3.6, mfc='white', mec='black', mew=0.7, ls='none')
    dots_max = np.array([(vals.max() / 1e6 if len(vals) else 0.0) for _, vals in dots])
    top = np.maximum(tot + err / 1e6, dots_max)
    ymax = max(float(np.nanmax(top)) * 1.28, 0.5)
    for j, vals in exs:
        for v in vals / 1e6:
            if v <= ymax * 0.94:
                ax.plot(j, v, 'x', ms=7.5, mew=1.8, color='0.35', ls='none')
            else:
                ax.plot(j, ymax * 0.92, '^', ms=6.5, color='0.45', ls='none')
                if j < len(ORDER) - 1:
                    ax.text(j + 0.16, ymax * 0.92, f'{v:.2f}', fontsize=7, color='0.35', va='center', ha='left')
                else:
                    ax.text(j - 0.16, ymax * 0.92, f'{v:.2f}', fontsize=7, color='0.35', va='center', ha='right')
    for j, (v, nn) in enumerate(zip(gfrac, ns)):
        ax.text(j, min(top[j], ymax * 0.86) + ymax * 0.02, f'{v:.0f}%', ha='center', va='bottom', fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels([f'{LAB[t]}\n(n={ns[i]})' for i, t in enumerate(ORDER)], fontsize=9)
    ax.set_ylabel('Detections cm$^{-2}$ (×10$^6$; green + red)')
    ax.set_ylim(0, ymax)
    ax.set_title(f'{rep.capitalize()} — green + red stacked detection density (obvious outliers removed)',
                 fontsize=10.5)
    foot = ('Bars = field mean density; error bars = SD of field totals; open circles = individual field totals; '
            'grey × = excluded fields (prior exclusion or outlier; not used); grey ▲ = excluded field above the '
            'plotted range (value printed). Percentage above bar = green fraction (pooled).\n'
            + RULE_SHORT + ' One coupon per time point; fields are sub-samples.')
    import textwrap
    foot = chr(10).join(textwrap.fill(line, 84) for line in foot.split(chr(10)))
    fig.text(0.5, 0.015, foot, ha='center', va='bottom', fontsize=7.8, color='0.35')
    fig.subplots_adjust(left=0.085, right=0.985, top=0.90, bottom=0.32)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


def _group_stats(fields, rep, t, metric):
    inc = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status == 'included')]
    ex = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status != 'included')]
    return inc, ex


def repeat_comparison_figure(fields, out_png):
    """One figure: three repeats side by side (total density; red fraction)."""
    plt = _mpl()
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.9), sharex=False)
    x = np.arange(len(ORDER))
    width = 0.26
    scale = {'total_density': 1e6, 'red_fraction_pct': 1.0}
    for col, (metric, ylab, title) in enumerate([
            ('total_density', 'Total detections cm$^{-2}$ (×10$^6$)',
             'Total detections — repeat 1 / 2 / 3 (mean ± SD; circles = fields; × = removed)'),
            ('red_fraction_pct', 'Red fraction (%) — dead proxy',
             'Red fraction — repeat 1 / 2 / 3 (mean ± SD; circles = fields; × = removed)')]):
        ax = axes[col]
        sc = scale[metric]
        vals_by_rep = {}
        inc_top = 0.0
        for rep in REPEATS_ORDER:
            for t in ORDER:
                inc = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status == 'included')]
                vals = inc[metric].to_numpy(dtype=float) / sc
                vals_by_rep[(rep, t)] = vals
                if len(vals):
                    m = float(vals.mean())
                    sd = float(vals.std(ddof=1)) if len(vals) > 1 else 0.0
                    inc_top = max(inc_top, m + sd, float(vals.max()))
        ymax = inc_top * 1.22
        if metric == 'red_fraction_pct':
            ymax = min(100.0, max(ymax, 10.0))
        else:
            ymax = max(ymax, 0.3)
        for i, rep in enumerate(REPEATS_ORDER):
            pos = [j + (i - 1) * width for j in range(len(ORDER))]
            means = [float(vals_by_rep[(rep, t)].mean()) if len(vals_by_rep[(rep, t)]) else np.nan for t in ORDER]
            sds = [float(vals_by_rep[(rep, t)].std(ddof=1)) if len(vals_by_rep[(rep, t)]) > 1 else 0.0
                   for t in ORDER]
            ax.bar(pos, means, width=width * 0.92, color=REP_C[rep], alpha=0.55,
                   edgecolor='black', linewidth=0.5, label=rep)
            ax.errorbar(pos, means, yerr=sds, fmt='none', ecolor='black', capsize=2.5, lw=0.8)
            for j, t in enumerate(ORDER):
                vals = vals_by_rep[(rep, t)]
                if len(vals):
                    jit = np.linspace(-0.07, 0.07, len(vals)) if len(vals) > 1 else np.zeros(1)
                    ax.plot(pos[j] + jit, vals, 'o', ms=2.8, mfc='white', mec='black', mew=0.5, ls='none')
                ex = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status != 'included')]
                exv = ex[metric].to_numpy(dtype=float) / sc
                for v in exv:
                    if v <= ymax * 0.94:
                        ax.plot(pos[j], v, 'x', ms=6.5, mew=1.6, color='0.35', ls='none')
                    else:
                        ax.plot(pos[j], ymax * 0.92, '^', ms=5.5, color='0.45', ls='none')
        ax.set_ylim(0, ymax)
        ax.set_xticks(x); ax.set_xticklabels([LAB[t] for t in ORDER])
        ax.set_ylabel(ylab); ax.set_title(title, fontsize=9.5)
        ax.legend(fontsize=8, frameon=False)
        ax.grid(axis='y', ls=':', lw=0.5, color='0.8'); ax.set_axisbelow(True)
    fig.suptitle('316L polished control, fume-hood 20 min — three-repeat comparison, obvious outliers removed',
                 fontsize=12)
    import textwrap
    foot = textwrap.fill(RULE_SHORT + ' Prior R2 exclusions (3 h field 3, 5 h field 6) + outlier screen in '
                         'Table 1; removed fields shown as grey × (grey ▲ = above the plotted range) but not used.',
                         width=120)
    foot += '\nFields are sub-samples of one coupon per time point per repeat; error bars = SD across fields.'
    fig.text(0.5, 0.015, foot, ha='center', va='bottom', fontsize=8, color='0.3')
    fig.tight_layout(rect=(0, 0.16, 1, 0.92))
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


def _avg_stats(fields):
    """Equal-weight mean of the three repeat group means + SD across repeat means."""
    rows = []
    for j, t in enumerate(ORDER):
        gm, rm, gf = [], [], []
        for rep in REPEATS_ORDER:
            inc = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status == 'included')]
            gm.append(inc.live.mean() * K); rm.append(inc.dead.mean() * K)
            gf.append(inc.live.sum() / inc.total.sum() * 100 if inc.total.sum() else np.nan)
        gm = np.array(gm); rm = np.array(rm)
        rows.append(dict(time=t, n_repeats=len(REPEATS_ORDER),
                         green=gm.mean(), red=rm.mean(), total=(gm + rm).mean(),
                         green_sd=gm.std(ddof=1), red_sd=rm.std(ddof=1),
                         total_sd=(gm + rm).std(ddof=1),
                         green_frac=gm.mean() / (gm.mean() + rm.mean()) * 100 if (gm.mean() + rm.mean()) else np.nan,
                         plot_j=j))
    return rows


def avg_stacked_figure(fields, out_png):
    """Overall: repeat 1+2+3 equal-weight average stacked density (SD across repeat means)."""
    plt = _mpl()
    LIVE_C, DEAD_C = '#2ca02c', '#d62728'
    rows = _avg_stats(fields)
    x = np.arange(len(ORDER))
    gm = np.array([r['green'] for r in rows]) / 1e6
    rm = np.array([r['red'] for r in rows]) / 1e6
    gsd = np.array([r['green_sd'] for r in rows]) / 1e6
    rsd = np.array([r['red_sd'] for r in rows]) / 1e6
    tsd = np.array([r['total_sd'] for r in rows]) / 1e6
    fig, ax = plt.subplots(figsize=(9.4, 5.5))
    ax.bar(x, gm, width=0.62, color=LIVE_C, edgecolor='black', linewidth=0.6,
           label='Green-channel detections (SYTO 9) — live proxy')
    ax.bar(x, rm, width=0.62, bottom=gm, color=DEAD_C, edgecolor='black', linewidth=0.6,
           label='Red-channel detections (PI) — dead proxy')
    ax.errorbar(x, gm + rm, yerr=tsd, fmt='none', ecolor='black', elinewidth=0.9, capsize=3)
    # individual repeat means
    for i, rep in enumerate(REPEATS_ORDER):
        gv, rv = [], []
        for t in ORDER:
            inc = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status == 'included')]
            gv.append(inc.live.mean() * K / 1e6); rv.append(inc.dead.mean() * K / 1e6)
        ax.plot(x + (i - 1) * 0.14, np.array(gv) + np.array(rv), REP_MK[rep], ms=5.5,
                mfc='white', mec=REP_C[rep], mew=1.3, ls='none', label=f'{rep} repeat mean')
    top = gm + rm + tsd
    ymax = max(np.nanmax(top) * 1.28, 0.5)
    for j, r in enumerate(rows):
        ax.text(j, top[j] + ymax * 0.03, f"{r['green_frac']:.0f}%", ha='center', va='bottom', fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels([f'{LAB[t]}\n(3 repeats)' for t in ORDER], fontsize=9)
    ax.set_ylabel('Detections cm$^{-2}$ (×10$^6$; green + red)')
    ax.set_ylim(0, ymax)
    ax.legend(fontsize=7.5, frameon=False, loc='upper left')
    ax.set_title('Repeat 1 + repeat 2 + repeat 3 equal-weight average — green + red stacked detection density',
                 fontsize=10.5)
    foot = ('Bars = equal-weight mean of the three repeat group mean densities; error bars = SD across the three '
            'repeat means (n = 3); markers = individual repeat means; percentage above bar = green fraction of the '
            'average density.\n' + RULE_SHORT + ' One coupon per time point per repeat; fields are sub-samples.')
    import textwrap
    foot = chr(10).join(textwrap.fill(line, 84) for line in foot.split(chr(10)))
    fig.text(0.5, 0.015, foot, ha='center', va='bottom', fontsize=7.8, color='0.35')
    fig.subplots_adjust(left=0.085, right=0.985, top=0.90, bottom=0.32)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


def overall_overview_figure(fields, out_png):
    """4-panel overview: total / green / red density and red fraction — repeat lines + 3-repeat mean."""
    plt = _mpl()
    rl, summ, _ = repeat_level_tables(fields)
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.6))
    x = np.arange(len(ORDER))
    panels = [('total_density', 'Total detections cm$^{-2}$ (×10$^6$)'),
              ('green_density', 'Green-channel detections cm$^{-2}$ (×10$^6$)'),
              ('red_density', 'Red-channel detections cm$^{-2}$ (×10$^6$)'),
              ('red_fraction_pct', 'Red fraction (%)')]
    for ax, (col, ylab) in zip(axes.ravel(), panels):
        for rep in REPEATS_ORDER:
            vals = [rl[(rl.repeat == rep) & (rl.time == t)][col].iloc[0] / (1e6 if col != 'red_fraction_pct' else 1)
                    for t in ORDER]
            ax.plot(x, vals, '-', color=REP_C[rep], marker=REP_MK[rep], ms=5, lw=1.2, alpha=0.85, label=rep)
        m = [summ[summ.time == t][{'total_density': 'density_mean', 'green_density': 'green_mean',
                                    'red_density': 'red_mean', 'red_fraction_pct': 'red_frac_mean'}[col]].iloc[0]
             / (1e6 if col != 'red_fraction_pct' else 1) for t in ORDER]
        s = [summ[summ.time == t][{'total_density': 'density_sd', 'green_density': 'green_sd',
                                    'red_density': 'red_sd', 'red_fraction_pct': 'red_frac_sd'}[col]].iloc[0]
             / (1e6 if col != 'red_fraction_pct' else 1) for t in ORDER]
        ax.errorbar(x, m, yerr=s, fmt='--', color='black', lw=1.6, capsize=4, label='3-repeat mean ± SD')
        ax.set_xticks(x); ax.set_xticklabels([LAB[t] for t in ORDER])
        ax.set_ylabel(ylab); ax.grid(ls=':', lw=0.5, color='0.8'); ax.set_axisbelow(True)
    axes[0, 0].legend(fontsize=7.5, frameon=False)
    fig.suptitle('316L polished control, fume-hood 20 min — overall overview, three repeats (outlier-trimmed fields)',
                 fontsize=12)
    import textwrap
    foot = textwrap.fill(RULE_SHORT + ' Lines = repeat group means; dashed black = equal-weight mean across '
                         'repeats with SD across repeat means (n = 3).', width=120)
    foot += '\nOne coupon per time point per repeat; fields are sub-samples of the coupon.'
    fig.text(0.5, 0.012, foot, ha='center', va='bottom', fontsize=8, color='0.3')
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


def overall_repeat_means_figure(fields, out_png):
    """Repeat-level summary: mean ± SD across the three repeat means, with each repeat shown."""
    plt = _mpl()
    rl, summ, _ = repeat_level_tables(fields)
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.9))
    x = np.arange(len(ORDER))
    for ax, (col, mean_col, sd_col, ylab) in zip(axes, [
            ('total_density', 'density_mean', 'density_sd', 'Total detections cm$^{-2}$ (×10$^6$)'),
            ('red_fraction_pct', 'red_frac_mean', 'red_frac_sd', 'Red fraction (%)')]):
        scale = 1e6 if col == 'total_density' else 1.0
        m = np.array([summ[summ.time == t][mean_col].iloc[0] / scale for t in ORDER])
        s = np.array([summ[summ.time == t][sd_col].iloc[0] / scale for t in ORDER])
        ax.bar(x, m, width=0.55, color='#718096', alpha=0.6, edgecolor='black', linewidth=0.6,
               label='3-repeat mean ± SD')
        ax.errorbar(x, m, yerr=s, fmt='none', ecolor='black', capsize=3.5, lw=1.0)
        for i, rep in enumerate(REPEATS_ORDER):
            vals = np.array([rl[(rl.repeat == rep) & (rl.time == t)][col].iloc[0] / scale for t in ORDER])
            ax.plot(x + (i - 1) * 0.16, vals, REP_MK[rep], ms=6, mfc='white', mec=REP_C[rep],
                    mew=1.3, ls='none', label=rep)
        ax.set_xticks(x); ax.set_xticklabels([LAB[t] for t in ORDER])
        ax.set_ylabel(ylab); ax.grid(axis='y', ls=':', lw=0.5, color='0.8'); ax.set_axisbelow(True)
        ax.legend(fontsize=7.5, frameon=False)
    fig.suptitle('Three-repeat summary (n = 3 repeat means per time point; outlier-trimmed fields)', fontsize=12)
    import textwrap
    foot = textwrap.fill(RULE_SHORT + ' Bars = mean of the three repeat group means; error bars = SD across the '
                         'three repeat means; markers = individual repeats.', width=120)
    foot += '\nOne coupon per time point per repeat; fields are sub-samples of the coupon.'
    fig.text(0.5, 0.015, foot, ha='center', va='bottom', fontsize=8, color='0.3')
    fig.tight_layout(rect=(0, 0.12, 1, 0.92))
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


# --------------------------------------------------------------------------- #
def to_pdf(docx_path, pdf_path):
    import win32com.client as win32
    tmpdir = os.path.join(tempfile.gettempdir(), 'fumehood20_3rep_docx')
    os.makedirs(tmpdir, exist_ok=True)
    td, tp = os.path.join(tmpdir, 'report.docx'), os.path.join(tmpdir, 'report.pdf')
    for p in (td, tp):
        if os.path.exists(p):
            os.remove(p)
    shutil.copy2(docx_path, td)
    word = win32.Dispatch('Word.Application')
    word.Visible = False
    doc = word.Documents.Open(td)
    doc.ExportAsFixedFormat(tp, 17)
    doc.Close(False)
    word.Quit()
    shutil.copy2(tp, pdf_path)


def main():
    raw = {}
    for rep in REPEATS_ORDER:
        d = pd.read_csv(os.path.join(REPEATS[rep], 'livedead_raw_counts.csv'))
        raw[rep] = d
        print(rep, 'raw rows', len(d), 'live', int(d.live.sum()), 'dead', int(d.dead.sum()))
    excl = common.load_exclusions(EXCL_PATH, expected=common.EXPECTED_EXCLUSIONS)
    prior = {('repeat 2', t, f) for t, f in excl}
    fields = compute_fields(raw, prior)
    cond = summarize(fields)
    wel = welch_rows(fields)
    tw = twoway_anova(fields)
    ow = oneway_anova(fields)
    tk = tukey_tables(fields)
    rl, rsumm, ranova = repeat_level_tables(fields)
    untrim = []
    for rep in REPEATS_ORDER:
        for t in ORDER:
            g = raw[rep][raw[rep].time == t]
            if rep == 'repeat 2':
                g = g[~g.field.astype(int).map(lambda f: (rep, t, f) in prior)]
            untrim.append(dict(repeat=rep, time=t, n_fields=len(g),
                               total_density=g.total.mean() * K,
                               total_density_sd=g.total.std(ddof=1) * K,
                               pooled_red=g.dead.sum() / g.total.sum() * 100))
    untrim = pd.DataFrame(untrim)
    removed = fields[fields.status != 'included'].copy()

    os.makedirs(FIG, exist_ok=True)
    for d in (MIRROR, os.path.join(MIRROR, 'figures'), PERSONAL, os.path.join(PERSONAL, 'figures')):
        os.makedirs(d, exist_ok=True)

    csv_paths = {}
    for name, df in [('fields', fields), ('condition_summary', cond), ('welch', wel),
                     ('anova_twoway', tw), ('anova_oneway', ow), ('tukey', tk),
                     ('repeat_level_repeat_means', rl), ('repeat_level_summary', rsumm),
                     ('repeat_level_anova', ranova), ('untrimmed_reference', untrim)]:
        p = os.path.join(DS, f'{PREFIX}_{name}_{DATE}.csv')
        df.to_csv(p, index=False, encoding='utf-8-sig')
        csv_paths[name] = p

    fig_paths = {}
    for rep in REPEATS_ORDER:
        fn = f'{PREFIX}_stacked_repeat{rep[-1]}_{DATE}.png'
        p = os.path.join(FIG, fn)
        stacked_repeat_figure(fields, p, rep)
        fig_paths[f'stacked_{rep}'] = p
    p = os.path.join(FIG, f'{PREFIX}_repeat_comparison_{DATE}.png')
    repeat_comparison_figure(fields, p); fig_paths['comparison'] = p
    p = os.path.join(FIG, f'{PREFIX}_overall_stacked_avg_{DATE}.png')
    avg_stacked_figure(fields, p); fig_paths['overall_stacked_avg'] = p
    p = os.path.join(FIG, f'{PREFIX}_overall_overview_{DATE}.png')
    overall_overview_figure(fields, p); fig_paths['overall_overview'] = p
    p = os.path.join(FIG, f'{PREFIX}_overall_repeat_means_{DATE}.png')
    overall_repeat_means_figure(fields, p); fig_paths['overall_repeat_means'] = p

    # 3-repeat average table
    av = pd.DataFrame(_avg_stats(fields))[['time', 'n_repeats', 'green', 'red', 'total',
                                           'green_sd', 'red_sd', 'total_sd', 'green_frac']]
    av.insert(1, 'label', av.time.map(LAB))
    av_path = os.path.join(DS, f'{PREFIX}_repeat_average_{DATE}.csv')
    av.to_csv(av_path, index=False, encoding='utf-8-sig')
    csv_paths['repeat_average'] = av_path

    # screening summary tables (R3 CSV is separate)
    scr = pd.read_csv(SCREEN_SUM)
    scr['repeat'] = scr.repeat_key.map({'repeat1': 'repeat 1', 'repeat2': 'repeat 2'})
    if os.path.exists(SCREEN_SUM_R3):
        sc3 = pd.read_csv(SCREEN_SUM_R3)
        sc3['repeat'] = sc3.repeat_key.map({'repeat3': 'repeat 3'})
        cols = [c for c in scr.columns if c in sc3.columns]
        scr = pd.concat([scr[cols], sc3[cols]], ignore_index=True)
    gtot = scr.groupby(['repeat', 'time'], as_index=False)[['total_original_small', 'high_confidence_candidate',
                                                             'probable_background_artifact', 'ambiguous_review']].sum()
    gtot['hc_pct'] = (gtot.high_confidence_candidate / gtot.total_original_small * 100).round(1)
    scr_ch = scr.groupby(['repeat', 'time', 'channel'], as_index=False)[
        ['total_original_small', 'high_confidence_candidate', 'probable_background_artifact',
         'ambiguous_review']].sum()
    scr_ch['hc_pct'] = (scr_ch.high_confidence_candidate / scr_ch.total_original_small * 100).round(1)
    scr_all = dict(total=int(scr.total_original_small.sum()), hc=int(scr.high_confidence_candidate.sum()),
                   art=int(scr.probable_background_artifact.sum()), amb=int(scr.ambiguous_review.sum()))

    # ------------------------ report ------------------------
    L = []; A = L.append
    A('# 316L polished control — LIVE/DEAD, fume-hood 20 min staining — combined repeat 1 + repeat 2 + repeat 3 report')
    A('')
    A('## 23 December 2026 — three repeats, ASTRA-screened 5–100 px counts + >100 px vision AI + '
      '100–500 px consensus-artifact regions = 1, obvious-outlier field set')
    A('')
    A('This report combines repeat 1 (18 Dec 2026, 16 fields), repeat 2 (21 Dec 2026, 18 fields) and repeat 3 '
      '(23 Dec 2026, 15 fields, 5 fields per time point). Threshold = channel histogram mode + 40, 8-connected '
      'regions. **5–100 px components** are screened with the ASTRA-consulted second-stage rule and only '
      'high-confidence candidates count 1 (contrast_mean ≥ 30, snr_mean ≥ 5, contrast_max ≥ 40, solidity_px ≥ 0.75, '
      'aspect_ratio ≤ 3.5; probable background artifacts and ambiguous components count 0). Every **>100 px** '
      'component is classified by the frozen DeepSeek Flash vision consensus (3 independent calls per region, '
      'temperature 0, thinking disabled; Option 1 resolved-only; 100–500 px consensus-artifact regions count 1). '
      'Repeat 2 · 7 h counts additionally incorporate the user’s manual review of >100 px regions (31 regions, '
      '188 manual points). Repeat 3 has no manual review.')
    A('')
    A('### 5–100 px ASTRA screening: retained vs excluded components (all three repeats)')
    A('')
    A('| Repeat | Time | Channel | Original 5–100 px | Retained high-confidence | Probable background artifact | Ambiguous (not counted) | Retained (%) |')
    A('|---|---|---|---|---|---|---|---|')
    for _, r in scr_ch.sort_values(['repeat', 'time', 'channel']).iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {'Green' if r.channel == 'g' else 'Red'} | "
          f"{int(r.total_original_small)} | {int(r.high_confidence_candidate)} | {int(r.probable_background_artifact)} | "
          f"{int(r.ambiguous_review)} | {r.hc_pct:.1f}% |")
    A('')
    A('| Repeat | Time | Original 5–100 px (both channels) | Retained high-confidence | Probable background artifact | Ambiguous (not counted) | Retained (%) |')
    A('|---|---|---|---|---|---|---|')
    for _, r in gtot.sort_values(['repeat', 'time']).iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {int(r.total_original_small)} | {int(r.high_confidence_candidate)} | "
          f"{int(r.probable_background_artifact)} | {int(r.ambiguous_review)} | {r.hc_pct:.1f}% |")
    A('')
    A(f"Across all fields (three repeats): {scr_all['total']:,} original 5–100 px components → {scr_all['hc']:,} retained "
      f"({100 * scr_all['hc'] / scr_all['total']:.1f}%), {scr_all['art']:,} probable background artifacts "
      f"({100 * scr_all['art'] / scr_all['total']:.1f}%), {scr_all['amb']:,} ambiguous ({100 * scr_all['amb'] / scr_all['total']:.1f}%). "
      'Retention differs strongly between repeat × time groups (see the repeat 3 rows). The screen is a strict '
      'feature-based classification chosen from a visual consultation, applied without manual ground-truth labels.')
    A('')
    A('### Outlier rule and field set (three repeats)')
    A('')
    A('The two repeat-2 prior exclusions (3 h field 3, 5 h field 6) remain excluded. The median/MAD screen '
      'was run on the ASTRA-screened totals for each repeat × time group: a field is flagged when its total '
      'count is outside 0.4–2.5 × the group median or its modified z-score (median/MAD) exceeds 3.5; if more '
      'fields are flagged than n − 3, the most extreme are removed so that at least three fields remain. '
      'Only total detection count is used for removal (red fraction is not used).')
    A('')
    A('| Repeat | Time | Field | Live | Dead | Total | Red fraction (%) | Group median | Ratio to median | Modified z | Action |')
    A('|---|---|---|---|---|---|---|---|---|---|---|')
    for _, r in removed.sort_values(['repeat', 'time', 'field']).iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {int(r['field'])} | {int(r['live'])} | {int(r['dead'])} | "
          f"{int(r['total'])} | {r.red_fraction_pct:.1f} | {r.group_median_total:.0f} | "
          f"{fmt(r.ratio_to_median, 2)} | {fmt(r.modified_z, 2)} | {r.status} |")
    A('')
    A('Resulting fields per group (all ≥ 3): ' + '; '.join(
        f"{c['repeat']} {LAB[c['time']]}: {int(c.n_fields)} ({c.fields})" for _, c in cond.iterrows()) + '.')
    A('')
    A('### Counts and densities after outlier removal')
    A('')
    A('| Repeat | Time | Fields | Green detections (live proxy) | Red detections (dead proxy) | Total / field | Total density (×10⁶ detections cm⁻²) | Red fraction, pooled (%) | Red fraction, field mean ± SD (pp) |')
    A('|---|---|---|---|---|---|---|---|---|')
    for _, c in cond.iterrows():
        A(f"| {c['repeat']} | {LAB[c['time']]} | {int(c.n_fields)} | {c.live_mean:.1f} ± {c.live_sd:.1f} | "
          f"{c.dead_mean:.1f} ± {c.dead_sd:.1f} | {c.total_mean:.1f} ± {c.total_sd:.1f} | "
          f"{c.total_density / 1e6:.3f} ± {c.total_density_sd / 1e6:.3f} | {c.pooled_red:.2f} | "
          f"{c.field_red_mean:.2f} ± {c.field_red_sd:.2f} |")
    A('')
    A('### Three-repeat equal-weight average (green and red densities ×10⁶ detections cm⁻²)')
    A('')
    A('Equal-weight mean of the three repeat group means at each time point; SD is across the three repeat means (n = 3).')
    A('')
    A('| Time | Green density | Red density | Total density | Red fraction (%) | Green fraction (%) |')
    A('|---|---|---|---|---|---|')
    for _, r in av.iterrows():
        A(f"| {LAB[r['time']]} | {r.green / 1e6:.3f} ± {r.green_sd / 1e6:.3f} | {r.red / 1e6:.3f} ± {r.red_sd / 1e6:.3f} | "
          f"{r.total / 1e6:.3f} ± {r.total_sd / 1e6:.3f} | {100 - r.green_frac:.2f} | {r.green_frac:.2f} |")
    A('')
    A('### Repeat 1, repeat 2, repeat 3 — green + red stacked bar charts (outlier-trimmed fields)')
    A('')
    A('Green = SYTO 9-channel detections (live proxy), red = PI-channel detections (dead proxy); bars are stacked, '
      'error bars are SD of field totals, open circles are individual fields and grey × are excluded fields '
      '(prior exclusion or outlier; not used). Percentage above each bar = green fraction (pooled).')
    A('')
    A('![Figure 1. Repeat 1 — green + red stacked detection density, outlier-trimmed fields.]'
      f'(figures/{os.path.basename(fig_paths["stacked_repeat 1"])})')
    A('')
    A('![Figure 2. Repeat 2 — green + red stacked detection density, outlier-trimmed fields.]'
      f'(figures/{os.path.basename(fig_paths["stacked_repeat 2"])})')
    A('')
    A('![Figure 3. Repeat 3 — green + red stacked detection density, outlier-trimmed fields.]'
      f'(figures/{os.path.basename(fig_paths["stacked_repeat 3"])})')
    A('')
    A('### Three-repeat comparison figure')
    A('')
    A('![Figure 4. Three-repeat comparison after obvious-outlier removal. Left: total detection density; right: red '
      'fraction. Bars = repeat group mean (repeat 1 blue, repeat 2 orange, repeat 3 green); error bars = SD across '
      'fields; open circles = individual fields; grey × = removed fields.](figures/'
      + os.path.basename(fig_paths['comparison']) + ')')
    A('')
    A('### Overall figures (three repeats pooled by equal weight)')
    A('')
    A('![Figure 5. Repeat 1 + repeat 2 + repeat 3 equal-weight average — green + red stacked detection density. '
      'Bars = mean of the three repeat group means; error bars = SD across the three repeat means (n = 3); markers = '
      'individual repeat means.](figures/' + os.path.basename(fig_paths['overall_stacked_avg']) + ')')
    A('')
    A('![Figure 6. Overall overview — total density, green density, red density and red fraction by time point; '
      'coloured lines = repeat group means, dashed black = 3-repeat mean ± SD across repeat means.](figures/'
      + os.path.basename(fig_paths['overall_overview']) + ')')
    A('')
    A('![Figure 7. Three-repeat summary (n = 3 repeat means per time point) — total density and red fraction; bars = '
      'mean of repeat means, error bars = SD across repeat means, markers = individual repeats.](figures/'
      + os.path.basename(fig_paths['overall_repeat_means']) + ')')
    A('')
    A('Effect of removing outliers (untrimmed reference → trimmed):')
    A('')
    A('| Repeat | Time | Untrimmed density (×10⁶) | Trimmed density (×10⁶) | Untrimmed pooled red (%) | Trimmed pooled red (%) |')
    A('|---|---|---|---|---|---|')
    for _, c in cond.iterrows():
        u = untrim[(untrim.repeat == c['repeat']) & (untrim.time == c['time'])].iloc[0]
        A(f"| {c['repeat']} | {LAB[c['time']]} | {u.total_density / 1e6:.3f} | {c.total_density / 1e6:.3f} | "
          f"{u.pooled_red:.2f} | {c.pooled_red:.2f} |")
    A('')
    A('### Two-way ANOVA — field level (time × repeat, Type II sums of squares, included fields only)')
    A('')
    A('Field-level model: value ~ C(time) * C(repeat). Type II ANOVA (unbalanced field counts). F and p are shown for '
      'time, repeat and their interaction; partial η² = SS_effect / (SS_effect + SS_residual).')
    A('')
    A('| Metric | Effect | SS | df | F | p | partial η² |')
    A('|---|---|---|---|---|---|---|')
    for _, r in tw.iterrows():
        A(f"| {r.metric_label} | {r.effect} | {r.ss:.1f} | {r.df:.0f} | {fmt(r.F, 3)} | {pfmt(r.p)} | {fmt(r.partial_eta2, 3)} |")
    A('')
    A('### One-way ANOVA across time — field level, per repeat (classical F, Welch ANOVA, Kruskal–Wallis)')
    A('')
    A('| Repeat | Metric | Groups | N | df | F | p | Welch F | Welch p | Kruskal H | Kruskal p |')
    A('|---|---|---|---|---|---|---|---|---|---|---|')
    for _, r in ow.iterrows():
        A(f"| {r['repeat']} | {r.metric_label} | {int(r.n_groups)} | {int(r.n_obs)} | {int(r.df_num)},{int(r.df_denom)} | "
          f"{fmt(r.F, 3)} | {pfmt(r.p)} | {fmt(r.welch_F, 3)} | {pfmt(r.welch_p)} | {fmt(r.kruskal_H, 3)} | {pfmt(r.kruskal_p)} |")
    A('')
    A('Tukey HSD post hoc (field level, within repeat; adjusted p):')
    A('')
    A('| Repeat | Metric | Pair | Mean difference | p (adjusted) | 95% CI | Reject |')
    A('|---|---|---|---|---|---|---|')
    for _, r in tk.iterrows():
        pc = {'total': 'total detections/field', 'red_fraction_pct': 'red fraction (%)'}[r.metric]
        A(f"| {r['repeat']} | {pc} | {r.group1} vs {r.group2} | {fmt(r.meandiff, 1)} | {pfmt(r.p_adj)} | "
          f"[{fmt(r.lower, 1)}, {fmt(r.upper, 1)}] | {'yes' if r.reject else 'no'} |")
    A('')
    A('### Repeat-level statistics (n = 3 repeat means per time point)')
    A('')
    A('| Time | n repeats | Total density mean ± SD (×10⁶) | Green density mean ± SD (×10⁶) | Red density mean ± SD (×10⁶) | Red fraction mean ± SD (%) |')
    A('|---|---|---|---|---|---|')
    for _, r in rsumm.iterrows():
        A(f"| {LAB[r.time]} | {int(r.n_repeats)} | {r.density_mean / 1e6:.3f} ± {r.density_sd / 1e6:.3f} | "
          f"{r.green_mean / 1e6:.3f} ± {r.green_sd / 1e6:.3f} | {r.red_mean / 1e6:.3f} ± {r.red_sd / 1e6:.3f} | "
          f"{r.red_frac_mean:.2f} ± {r.red_frac_sd:.2f} |")
    A('')
    A('Per-repeat values (total density ×10⁶; red fraction %):')
    A('')
    A('| Repeat | Time | Fields | Total density (×10⁶) | Red fraction (%) |')
    A('|---|---|---|---|---|')
    for _, r in rl.iterrows():
        A(f"| {r['repeat']} | {LAB[r.time]} | {int(r.n_fields)} | {r.total_density / 1e6:.3f} | {r.red_fraction_pct:.2f} |")
    A('')
    A('One-way ANOVA on the repeat-level values (F, Welch, Kruskal–Wallis):')
    A('')
    A('| Scope | Metric | df | F | p | Welch F | Welch p | Kruskal H | Kruskal p |')
    A('|---|---|---|---|---|---|---|---|---|')
    for _, r in ranova.iterrows():
        A(f"| {r.scope} | {r.metric} | {int(r.df_num)},{int(r.df_denom)} | {fmt(r.F, 3)} | {pfmt(r.p)} | "
          f"{fmt(r.welch_F, 3)} | {pfmt(r.welch_p)} | {fmt(r.kruskal_H, 3)} | {pfmt(r.kruskal_p)} |")
    A('')
    A('### Field-level Welch tests (unadjusted, exploratory)')
    A('')
    A('| Scope | Pair | Fields A / B | p total | p green | p red | p red fraction |')
    A('|---|---|---|---|---|---|---|')
    for _, r in wel.iterrows():
        A(f"| {r.scope} | {r.pair} | {int(r.n_a)} / {int(r.n_b)} | {fmt(r.p_total, 4)} | {fmt(r.p_live, 4)} | "
          f"{fmt(r.p_dead, 4)} | {fmt(r.p_red_fraction, 4)} |")
    A('')
    A('### Notes and limits')
    A('')
    A('* One coupon per time point per repeat; fields are sub-samples of that coupon, not independent biological '
      'replicates. Field-level ANOVA treats fields as observations and is therefore an exploratory, '
      'pseudo-replicated analysis; the repeat-level analysis (n = 3 repeat means per time point, df 2, 6) is the '
      'appropriate replicate-level test but has very low power. Neither analysis alone establishes or excludes a '
      'time effect.')
    A('* Repeat 3 comprises 15 fields (5 per time point); the repeat 3 vision package is frozen separately '
      '(fumehood20_vision_gt100_repeat3_20261223) with the same prompt and rule as the repeat 1 + repeat 2 package. '
      'The 5–100 px ASTRA screen thresholds are unchanged from 22 Dec 2026 and are applied to repeat 3 as-is.')
    A('* Exposure differs between images (repeat 3 exposures 0.6–1.0 s; repeat 2 also varies; repeat 1 fixed '
      '0.2 / 3.5 / 2.8 s at 3 / 5 / 7 h); threshold is an absolute grey level. Green and red channels were counted '
      'independently without registration; overlap can double-count structures.')
    A('* The outlier screen is post hoc and data-driven; after removal several groups retain 3 fields only. '
      'Untrimmed values are retained in the table above.')
    A('* Counts are operational fluorescence detections, not verified cells or CFU. The 5–100 px ASTRA screen has no '
      'manual ground-truth labels. The >100 px vision rule has no qualified human audit; an earlier 140-region '
      'blinded audit covered only the >500 px subset (same-rubric precision 0.76 / recall 0.39; strict-rubric '
      'precision 0.18 / recall 0.47).')
    A('* Repeat 2 · 7 h manual review: 31 >100 px regions changed with 188 manual points; all repeat 2 · 7 h numbers, '
      'the 3-repeat average and the ANOVA use the manual-review counts for repeat 2 · 7 h (5–100 px remain '
      'ASTRA-screened values).')
    A('')
    A('### Appendix — all fields and status')
    A('')
    A('| Repeat | Time | Field | Live | Dead | Total | Red fraction (%) | Status |')
    A('|---|---|---|---|---|---|---|---|')
    for _, r in fields.sort_values(['repeat', 'time', 'field']).iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {int(r['field'])} | {int(r['live'])} | {int(r['dead'])} | "
          f"{int(r['total'])} | {r.red_fraction_pct:.1f} | {r.status} |")
    A('')

    md = '\n'.join(L) + '\n'
    md_path = os.path.join(DS, STEM + '.md')
    with open(md_path, 'w', encoding='utf-8') as fh:
        fh.write(md)
    docx_path = os.path.join(DS, STEM + '.docx')
    md_to_docx(md_path, docx_path, title=None)
    pdf_path = os.path.join(DS, STEM + '.pdf')
    to_pdf(docx_path, pdf_path)

    files = [md_path, docx_path, pdf_path] + list(fig_paths.values()) + list(csv_paths.values())
    for d in (MIRROR, PERSONAL):
        os.makedirs(os.path.join(d, 'figures'), exist_ok=True)
        for p in files:
            bn = os.path.basename(p)
            shutil.copy2(p, os.path.join(d, bn))
            if bn.endswith('.png'):
                shutil.copy2(p, os.path.join(d, 'figures', bn))
    print('saved', md_path, docx_path, pdf_path)
    print(cond[['repeat', 'time', 'n_fields', 'total_density', 'pooled_red']].to_string(index=False))
    print('figures:', [os.path.basename(v) for v in fig_paths.values()])


if __name__ == '__main__':
    main()
