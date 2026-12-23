# -*- coding: utf-8 -*-
"""build_fumehood20_combined_outlier_report.py — combined repeat 1 + repeat 2 report with obvious
outliers removed (remaining fields per repeat x time group >= 3).

Outlier screen (post hoc, documented): within each repeat x time group, after the documented R2
field exclusions (3h field 3, 5h field 6), a field is flagged when its total detection count is
outside 0.4-2.5 x the group median or its modified z-score (median/MAD) is >3.5. If more fields
are flagged than n-3, the most extreme are removed (remaining >= 3). The screen uses total
detection count only (the primary density endpoint); red-fraction outliers are reported but not
used for removal.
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
from md_to_docx import md_to_docx
import fumehood20_common as common

DS = common.DS_ROOT
IC1 = os.path.join(DS, 'imagej_counts_clumpsplit')
IC2 = os.path.join(DS, 'imagej_counts_clumpsplit_repeat2')
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
FIG = os.path.join(DS, 'figures')
MIRROR = 'E:/LabToolbox/output/fumehood20_combined_outlier_trimmed_20261222'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_combined_outlier_trimmed_20261222')
STEM = 'fumehood20_combined_report_20261222_outlier_trimmed'
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
K = 1e8 / 46946.10
REPS = {'repeat 1': IC1, 'repeat 2': IC2}
REPEATS = REPS
STACK_RULE_FOOT = ('Counting: 20–500 px = 1; >500 px = Flash-vision resolved consensus (Option 1).')
FIG_RULE_FOOT = ('Counts: 20–500 px regions = 1; >500 px = Flash-vision resolved consensus (Option 1). ')


def detect_outliers(raw_by_rep, prior_excl):
    rows = []
    for rep, df in raw_by_rep.items():
        for t in ORDER:
            g = df[df.time == t].copy().sort_values('field')
            prior_keys = {(t, int(f)) for f in g.field if (rep, t, int(f)) in prior_excl}
            avail = g[~g.field.astype(int).map(lambda f: (t, f) in prior_keys)].copy()
            vals = avail.total.astype(float).to_numpy()
            med = float(np.median(vals))
            mad = float(np.median(np.abs(vals - med)) * 1.4826)
            z = 0.6745 * (vals - med) / mad if mad > 0 else np.zeros_like(vals)
            ratio = vals / med if med > 0 else np.ones_like(vals)
            flag = (np.abs(z) > 3.5) | (vals < 0.4 * med) | (vals > 2.5 * med)
            n_allow = max(0, len(avail) - 3)
            idx_flag = list(np.where(flag)[0])
            if len(idx_flag) > n_allow:
                # most extreme first: distance in log-ratio or |z|
                idx_flag = sorted(idx_flag, key=lambda i: -max(abs(z[i]), abs(np.log(max(ratio[i], 1e-9)))))
                idx_flag = idx_flag[:n_allow]
            flagged = {int(avail.iloc[i].field) for i in idx_flag}
            for _, r in g.iterrows():
                f = int(r.field)
                if (t, f) in prior_keys:
                    status = 'prior exclusion (post hoc, user instruction)'
                elif f in flagged:
                    status = 'outlier (total count outside 0.4-2.5 x median or abs(modified z)>3.5)'
                else:
                    status = 'included'
                rows.append(dict(repeat=rep, time=t, field=f, live=int(r.live), dead=int(r.dead),
                                 total=int(r.total), total_density=float(r.total) * K,
                                 red_fraction_pct=float(r.dead) / r.total * 100 if r.total else np.nan,
                                 group_median_total=med, group_mad_total=mad,
                                 modified_z=float(z[list(avail.field.astype(int)).index(f)]) if (not (t, f) in prior_keys) else np.nan,
                                 ratio_to_median=float(ratio[list(avail.field.astype(int)).index(f)]) if (not (t, f) in prior_keys) else np.nan,
                                 status=status))
    return pd.DataFrame(rows)


def summarize(df, fields_df):
    rows = []
    for rep in REPEATS_ORDER:
        for t in ORDER:
            g = df[(df.repeat == rep) & (df.time == t) & (df.status == 'included')]
            live = g.live.astype(float); dead = g.dead.astype(float); total = g.total.astype(float)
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


def welch_rows(df):
    out = []
    for rep in REPEATS_ORDER:
        for a, b in (('3h', '5h'), ('3h', '7h'), ('5h', '7h')):
            A = df[(df.repeat == rep) & (df.time == a) & (df.status == 'included')]
            B = df[(df.repeat == rep) & (df.time == b) & (df.status == 'included')]
            row = dict(scope=rep, pair=f'{LAB[a]} vs {LAB[b]}', n_a=len(A), n_b=len(B))
            for col, colname in (('total', 'p_total'), ('live', 'p_live'), ('dead', 'p_dead')):
                row[colname] = float(stats.ttest_ind(B[col].astype(float), A[col].astype(float), equal_var=False).pvalue)
            row['p_red_fraction'] = float(stats.ttest_ind((B.dead / B.total).astype(float), (A.dead / A.total).astype(float), equal_var=False).pvalue)
            out.append(row)
    for t in ORDER:
        A = df[(df.repeat == 'repeat 1') & (df.time == t) & (df.status == 'included')]
        B = df[(df.repeat == 'repeat 2') & (df.time == t) & (df.status == 'included')]
        row = dict(scope='repeat 1 vs repeat 2', pair=LAB[t], n_a=len(A), n_b=len(B))
        for col, colname in (('total', 'p_total'), ('live', 'p_live'), ('dead', 'p_dead')):
            row[colname] = float(stats.ttest_ind(B[col].astype(float), A[col].astype(float), equal_var=False).pvalue)
        row['p_red_fraction'] = float(stats.ttest_ind((B.dead / B.total).astype(float), (A.dead / A.total).astype(float), equal_var=False).pvalue)
        out.append(row)
    return pd.DataFrame(out)


REPEATS_ORDER = ['repeat 1', 'repeat 2']


def make_figure(fields_df, out_png):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.9), sharex=False)
    colors = {'repeat 1': '#2b6cb0', 'repeat 2': '#c05621'}
    x = np.arange(len(ORDER))
    for col, (metric, ylab, title) in enumerate([
            ('total_density', 'Total detections cm$^{-2}$', 'Total detections (fields, mean ± SD; grey × = removed)'),
            ('red_fraction_pct', 'Red fraction (%) — dead proxy', 'Red fraction (fields, mean ± SD; grey × = removed)')]):
        ax = axes[col]
        for i, rep in enumerate(REPEATS_ORDER):
            means, sds = [], []
            for t in ORDER:
                inc = fields_df[(fields_df.repeat == rep) & (fields_df.time == t) & (fields_df.status == 'included')]
                means.append(inc[metric].mean() if len(inc) else np.nan)
                sds.append(inc[metric].std(ddof=1) if len(inc) > 1 else 0)
            if metric == 'total_density':
                means = [m / 1e6 for m in means]; sds = [s / 1e6 for s in sds]
            ax.bar(x + (i - 0.5) * 0.34, means, width=0.32, color=colors[rep], alpha=0.55,
                   edgecolor='black', linewidth=0.5, label=rep)
            ax.errorbar(x + (i - 0.5) * 0.34, means, yerr=sds, fmt='none', ecolor='black', capsize=2.5, lw=0.8)
            for j, t in enumerate(ORDER):
                inc = fields_df[(fields_df.repeat == rep) & (fields_df.time == t) & (fields_df.status == 'included')]
                vals = inc[metric].to_numpy(dtype=float)
                if metric == 'total_density':
                    vals = vals / 1e6
                ax.plot(np.full(len(vals), j + (i - 0.5) * 0.34) + np.linspace(-0.07, 0.07, len(vals)) if len(vals) > 1 else np.array([j + (i - 0.5) * 0.34]),
                        vals, 'o', ms=3, mfc='white', mec='black', mew=0.6, ls='none')
                rem = fields_df[(fields_df.repeat == rep) & (fields_df.time == t) & (fields_df.status != 'included')]
                if len(rem):
                    ax.plot(np.full(len(rem), j + (i - 0.5) * 0.34), rem[metric].to_numpy(dtype=float) / (1e6 if metric == 'total_density' else 1),
                            'x', ms=7, mew=1.8, color='0.35', ls='none')
        ax.set_xticks(x); ax.set_xticklabels([LAB[t] for t in ORDER])
        ax.set_ylabel(ylab + (' (×10⁶)' if metric == 'total_density' else ''))
        ax.set_title(title, fontsize=10)
        ax.legend(fontsize=8, frameon=False)
        ax.grid(axis='y', ls=':', lw=0.5, color='0.8'); ax.set_axisbelow(True)
    fig.suptitle('316L polished control, fume-hood 20 min — repeat 1 + repeat 2, obvious outliers removed', fontsize=12)
    import textwrap
    _foot = textwrap.fill(FIG_RULE_FOOT + 'Prior R2 exclusions (3h f3, 5h f6) + outlier screen in report Table 1.', width=120)
    _foot += '\nFields are sub-samples of one coupon per time point; error bars = SD across fields.'
    fig.text(0.5, 0.015, _foot, ha='center', va='bottom', fontsize=8, color='0.3')
    fig.tight_layout(rect=(0, 0.16, 1, 0.92))
    fig.savefig(out_png, dpi=200)
    plt.close(fig)



def make_stacked_figure(fields_df, out_png, mode):
    """Green+red stacked density bars for one group or equal-weight repeat 1+2 average."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    LIVE_C, DEAD_C = '#2ca02c', '#d62728'
    fig, ax = plt.subplots(figsize=(9.4, 5.5))
    x = np.arange(len(ORDER))
    green_m, red_m, err, gfrac, ns = [], [], [], [], []
    by_rep_dots = {'repeat 1': [], 'repeat 2': []}
    ex_all = []
    for j, t in enumerate(ORDER):
        if mode in ('repeat 1', 'repeat 2'):
            inc = fields_df[(fields_df.repeat == mode) & (fields_df.time == t) & (fields_df.status == 'included')]
            ex = fields_df[(fields_df.repeat == mode) & (fields_df.time == t) & (fields_df.status != 'included')]
            gm = inc.live.mean() * K; rm = inc.dead.mean() * K
            er = inc.total.std(ddof=1) * K if len(inc) > 1 else 0
            dots = [inc.total.to_numpy(dtype=float) * K]
            by_rep_dots[mode].append((j, dots[0]))
            ex_all.append((j, ex.total.to_numpy(dtype=float) * K))
            gf = inc.live.sum() / inc.total.sum() * 100 if inc.total.sum() else np.nan
            nn = len(inc)
        else:
            r1 = fields_df[(fields_df.repeat == 'repeat 1') & (fields_df.time == t) & (fields_df.status == 'included')]
            r2 = fields_df[(fields_df.repeat == 'repeat 2') & (fields_df.time == t) & (fields_df.status == 'included')]
            gm = 0.5 * (r1.live.mean() + r2.live.mean()) * K
            rm = 0.5 * (r1.dead.mean() + r2.dead.mean()) * K
            both = pd.concat([r1, r2], ignore_index=True)
            er = both.total.std(ddof=1) * K if len(both) > 1 else 0
            by_rep_dots['repeat 1'].append((j, r1.total.to_numpy(dtype=float) * K))
            by_rep_dots['repeat 2'].append((j, r2.total.to_numpy(dtype=float) * K))
            ex = fields_df[(fields_df.time == t) & (fields_df.status != 'included')]
            ex_all.append((j, ex.total.to_numpy(dtype=float) * K))
            gf = gm / (gm + rm) * 100 if (gm + rm) else np.nan
            nn = len(both)
        green_m.append(gm); red_m.append(rm); err.append(er); gfrac.append(gf); ns.append(nn)
    green_m = np.array(green_m); red_m = np.array(red_m); err = np.array(err)
    ax.bar(x, green_m / 1e6, width=0.62, color=LIVE_C, edgecolor='black', linewidth=0.6,
           label='Green-channel detections (SYTO 9) — live proxy')
    ax.bar(x, red_m / 1e6, width=0.62, bottom=green_m / 1e6, color=DEAD_C, edgecolor='black',
           linewidth=0.6, label='Red-channel detections (PI) — dead proxy')
    tot = (green_m + red_m) / 1e6
    ax.errorbar(x, tot, yerr=err / 1e6, fmt='none', ecolor='black', elinewidth=0.9, capsize=3)
    # individual fields
    if mode in ('repeat 1', 'repeat 2'):
        for j, vals in by_rep_dots[mode]:
            if len(vals):
                off = np.linspace(-0.15, 0.15, len(vals)) if len(vals) > 1 else np.zeros(1)
                ax.plot(j + off, vals / 1e6, 'o', ms=3.6, mfc='white', mec='black', mew=0.7, ls='none')
    else:
        for rep, mk, col in (('repeat 1', 'o', '#2b6cb0'), ('repeat 2', 's', '#c05621')):
            for j, vals in by_rep_dots[rep]:
                if len(vals):
                    off = np.linspace(-0.20, -0.04, len(vals)) if rep == 'repeat 1' else np.linspace(0.04, 0.20, len(vals))
                    if len(vals) == 1:
                        off = np.array([-0.12 if rep == 'repeat 1' else 0.12])
                    ax.plot(j + off, vals / 1e6, mk, ms=3.2, mfc='white', mec=col, mew=0.8, ls='none',
                            label=(f'{rep} fields' if j == 0 else None))
    for j, vals in ex_all:
        if len(vals):
            ax.plot(np.full(len(vals), j), vals / 1e6, 'x', ms=7.5, mew=1.8, color='0.35', ls='none')
    top = np.maximum(tot + err / 1e6, np.array([
        max([max(v.max(), 0) for _, v in by_rep_dots[m]] or [0]) for m in by_rep_dots
    ]).max(axis=0) / 1e6 if len(by_rep_dots['repeat 1']) else tot)
    # include excluded markers in y range
    for j, vals in ex_all:
        if len(vals): top[j] = max(top[j], vals.max() / 1e6)
    ymax = max(np.nanmax(top) * 1.28, 0.5)
    for j, (v, nn) in enumerate(zip(gfrac, ns)):
        ax.text(j, top[j] + ymax * 0.03, f'{v:.0f}%', ha='center', va='bottom', fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels([f'{LAB[t]}\n(n={ns[i]})' for i, t in enumerate(ORDER)], fontsize=9)
    ax.set_ylabel('Detections cm$^{-2}$ (×10$^6$; green + red)')
    ax.set_ylim(0, ymax)
    if mode in ('repeat 1', 'repeat 2'):
        title = f'{mode.capitalize()} — green + red stacked detection density (obvious outliers removed)'
        foot = (f'Bars = field mean density; error bars = SD of field totals; open circles = individual field totals; '
                f'grey × = excluded fields (user-prior or outlier; not used). Percentage above bar = green fraction (pooled).\n'
                + STACK_RULE_FOOT + ' One coupon per time point; fields are sub-samples.')
    else:
        title = 'Repeat 1 + repeat 2 equal-weight average — green + red stacked detection density'
        foot = ('Bars = equal-weight mean of repeat 1 and repeat 2 group mean densities; error bars = SD across all '
                'included fields from both repeats; open circles/squares = repeat 1 / repeat 2 individual fields; '
                'grey × = excluded fields.\nPercentage above bar = green fraction of the repeat-average density. '
                + STACK_RULE_FOOT)
    ax.set_title(title, fontsize=10.5)
    ax.yaxis.grid(True, ls=':', lw=0.6, color='0.75'); ax.set_axisbelow(True)
    import textwrap
    foot = chr(10).join(textwrap.fill(line, 84) for line in foot.split(chr(10)))
    fig.text(0.5, 0.015, foot, ha='center', va='bottom', fontsize=7.8, color='0.35')
    fig.subplots_adjust(left=0.085, right=0.985, top=0.90, bottom=0.32)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


def to_pdf(docx_path, pdf_path):
    import win32com.client as win32
    tmpdir = os.path.join(tempfile.gettempdir(), 'fumehood20_combined_docx')
    os.makedirs(tmpdir, exist_ok=True)
    td, tp = os.path.join(tmpdir, 'report.docx'), os.path.join(tmpdir, 'report.pdf')
    for p in (td, tp):
        if os.path.exists(p): os.remove(p)
    shutil.copy2(docx_path, td)
    word = win32.Dispatch('Word.Application'); word.Visible = False
    doc = word.Documents.Open(td)
    doc.ExportAsFixedFormat(tp, 17)
    doc.Close(False); word.Quit()
    shutil.copy2(tp, pdf_path)


def main():
    raw = {}
    for rep, ic in REPEATS.items():
        d = pd.read_csv(os.path.join(ic, 'livedead_raw_counts.csv'))
        common.validate_raw_counts_table(d, expected_rows=(18 if rep == 'repeat 2' else 16), minpx=20)
        raw[rep] = d
    excl = common.load_exclusions(EXCL_PATH, expected=common.EXPECTED_EXCLUSIONS)
    prior = {('repeat 2', t, f) for t, f in excl}
    fields = detect_outliers(raw, prior)
    cond = summarize(fields.assign(total=fields.total), fields)
    # ---- NOTE: summary function expects included filter; fields has rows with total cols already
    # Recompute summary directly from fields (it has total/live/dead columns)
    cond = summarize(fields, fields)
    wel = welch_rows(fields)
    # untrimmed reference summary (R1 all fields; R2 prior exclusions only)
    untrim = []
    for rep in REPEATS_ORDER:
        for t in ORDER:
            g = raw[rep][raw[rep].time == t]
            if rep == 'repeat 2':
                g = g[~g.field.astype(int).map(lambda f: ('repeat 2', t, f) in prior)]
            untrim.append(dict(repeat=rep, time=t, n_fields=len(g),
                               total_density=g.total.mean() * K, total_density_sd=g.total.std(ddof=1) * K,
                               pooled_red=g.dead.sum() / g.total.sum() * 100))
    untrim = pd.DataFrame(untrim)
    removed = fields[fields.status != 'included'].copy()
    os.makedirs(MIRROR, exist_ok=True); os.makedirs(PERSONAL, exist_ok=True)
    fields.to_csv(os.path.join(DS, 'fumehood20_combined_outlier_trimmed_fields_20261222.csv'), index=False, encoding='utf-8-sig')
    cond.to_csv(os.path.join(DS, 'fumehood20_combined_outlier_trimmed_condition_summary_20261222.csv'), index=False, encoding='utf-8-sig')
    wel.to_csv(os.path.join(DS, 'fumehood20_combined_outlier_trimmed_welch_20261222.csv'), index=False, encoding='utf-8-sig')
    untrim.to_csv(os.path.join(DS, 'fumehood20_combined_outlier_trimmed_untrimmed_reference_20261222.csv'), index=False, encoding='utf-8-sig')
    figpath = os.path.join(FIG, 'fumehood20_combined_outlier_trimmed_20261222.png')
    make_figure(fields, figpath)
    stack_paths = {}
    for mode, fname in (('repeat 1', 'fumehood20_combined_outlier_trimmed_stacked_repeat1_20261222.png'),
                        ('repeat 2', 'fumehood20_combined_outlier_trimmed_stacked_repeat2_20261222.png'),
                        ('combined', 'fumehood20_combined_outlier_trimmed_stacked_repeat12avg_20261222.png')):
        sp = os.path.join(FIG, fname)
        make_stacked_figure(fields, sp, mode)
        stack_paths[mode] = sp
    # equal-weight repeat average table
    av_rows = []
    for t in ORDER:
        r1 = fields[(fields.repeat == 'repeat 1') & (fields.time == t) & (fields.status == 'included')]
        r2 = fields[(fields.repeat == 'repeat 2') & (fields.time == t) & (fields.status == 'included')]
        g_avg = 0.5 * (r1.live.mean() + r2.live.mean()) * K
        d_avg = 0.5 * (r1.dead.mean() + r2.dead.mean()) * K
        both = pd.concat([r1, r2], ignore_index=True)
        av_rows.append(dict(time=t, label=LAB[t], n_fields_r1=len(r1), n_fields_r2=len(r2),
                            n_total=len(both), green_density=g_avg, red_density=d_avg,
                            total_density=g_avg + d_avg,
                            red_fraction_pct=d_avg / (g_avg + d_avg) * 100 if (g_avg + d_avg) else np.nan,
                            green_fraction_pct=g_avg / (g_avg + d_avg) * 100 if (g_avg + d_avg) else np.nan,
                            field_total_sd=both.total.std(ddof=1) * K if len(both) > 1 else np.nan))
    av = pd.DataFrame(av_rows)
    av.to_csv(os.path.join(DS, 'fumehood20_combined_outlier_trimmed_repeat_average_20261222.csv'), index=False, encoding='utf-8-sig')
    # ---------------- markdown
    L = []; A = L.append
    A('# 316L polished control — LIVE/DEAD, fume-hood 20 min staining — combined repeat 1 + repeat 2 report')
    A('')
    A('## Obvious outliers removed (≥3 fields retained per group), 22 December 2026')
    A('')
    A('This report combines repeat 1 (18 Dec 2026, 16 fields) and repeat 2 (21 Dec 2026, 18 fields) '
      'under the same counting rule: threshold = channel histogram mode + 40, 8-connected regions; '
      '20–500 px regions count once; >500 px regions are classified by frozen DeepSeek Flash vision '
      'consensus (3 independent calls; Option 1 resolved-only: majority A/F-resolved regions contribute '
      'the median resolved_count of supporting votes; dense_aggregate / artifact / uncertain contribute 0).')
    A('')
    A('### Outlier rule and removed fields')
    A('')
    A('The two repeat-2 fields removed earlier by user instruction (3 h field 3 and 5 h field 6) remain excluded. '
      'An additional post hoc outlier screen was applied within each repeat × time point on total detections per field: '
      'a field is flagged when its total count is outside 0.4–2.5 × the group median or its modified z-score '
      '(median/MAD) exceeds 3.5; if more fields are flagged than n − 3, the most extreme are removed so that at '
      'least three fields remain. Only total count was used for removal; red fraction was not used. ')
    A('')
    A('| Repeat | Time | Field | Live | Dead | Total | Red fraction (%) | Group median | Ratio to median | Modified z | Action |')
    A('|---|---|---|---|---|---|---|---|---|---|---|')
    for _, r in removed.sort_values(['repeat', 'time', 'field']).iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {int(r['field'])} | {int(r['live'])} | {int(r['dead'])} | "
          f"{int(r['total'])} | {r.red_fraction_pct:.1f} | {r.group_median_total:.0f} | {r.ratio_to_median:.2f} | "
          f"{r.modified_z:.2f} | {r.status} |")
    A('')
    A('Resulting fields per group (all ≥3): ' + '; '.join(
        f"{c['repeat']} {LAB[c['time']]}: {int(c.n_fields)} ({c.fields})" for _, c in cond.iterrows()) + '.')
    A('')
    A('### Counts and densities after outlier removal')
    A('')
    A('| Repeat | Time | Fields | Green detections (live proxy) | Red detections (dead proxy) | Total / field | Total density (×10⁶ detections cm⁻²) | Red fraction, pooled (%) | Red fraction, field mean ± SD (pp) |')
    A('|---|---|---|---|---|---|---|---|---|')
    for _, c in cond.iterrows():
        A(f"| {c['repeat']} | {LAB[c['time']]} | {int(c.n_fields)} | {c.live_mean:.1f} ± {c.live_sd:.1f} | "
          f"{c.dead_mean:.1f} ± {c.dead_sd:.1f} | {c.total_mean:.1f} ± {c.total_sd:.1f} | "
          f"{c.total_density/1e6:.3f} ± {c.total_density_sd/1e6:.3f} | {c.pooled_red:.2f} | "
          f"{c.field_red_mean:.2f} ± {c.field_red_sd:.2f} |")
    A('')
    A('### Repeat 1 + repeat 2 equal-weight average (green and red densities ×10⁶ detections cm⁻²)')
    A('')
    A('| Time | R1 fields / R2 fields | Green density | Red density | Total density | Red fraction (%) | Green fraction (%) |')
    A('|---|---|---|---|---|---|---|')
    for _, r in av.iterrows():
        A(f"| {LAB[r['time']]} | {int(r.n_fields_r1)} / {int(r.n_fields_r2)} | {r.green_density/1e6:.3f} | "
          f"{r.red_density/1e6:.3f} | {r.total_density/1e6:.3f} | {r.red_fraction_pct:.2f} | "
          f"{r.green_fraction_pct:.2f} |")
    A('')
    A('### Green + red stacked bar charts (outlier-trimmed fields)')
    A('')
    A('The following three charts use the same counting rules and outlier-trimmed field sets as the table above. '
      'Green = SYTO 9-channel detections (live proxy), red = PI-channel detections (dead proxy); bars are stacked, '
      'error bars are SD of field totals, open symbols are individual fields and grey × are removed fields. '
      'The 1+2 average is an **equal-weight mean of the repeat 1 and repeat 2 group means** at each time point '
      '(not a field-weighted pool); its error bars are the SD across all included fields from both repeats.')
    A('')
    A('![Figure 1. Repeat 1 — green + red stacked detection density, outlier-trimmed fields.]'
      '(figures/fumehood20_combined_outlier_trimmed_stacked_repeat1_20261222.png)')
    A('')
    A('![Figure 2. Repeat 2 — green + red stacked detection density, outlier-trimmed fields.]'
      '(figures/fumehood20_combined_outlier_trimmed_stacked_repeat2_20261222.png)')
    A('')
    A('![Figure 3. Repeat 1 + repeat 2 equal-weight average — green + red stacked detection density.]'
      '(figures/fumehood20_combined_outlier_trimmed_stacked_repeat12avg_20261222.png)')
    A('')
    A('Effect of removing outliers (untrimmed reference → trimmed):')
    A('')
    A('| Repeat | Time | Untrimmed density (×10⁶) | Trimmed density (×10⁶) | Untrimmed pooled red (%) | Trimmed pooled red (%) |')
    A('|---|---|---|---|---|---|')
    for _, c in cond.iterrows():
        u = untrim[(untrim.repeat == c['repeat']) & (untrim.time == c['time'])].iloc[0]
        A(f"| {c['repeat']} | {LAB[c['time']]} | {u.total_density/1e6:.3f} | {c.total_density/1e6:.3f} | "
          f"{u.pooled_red:.2f} | {c.pooled_red:.2f} |")
    A('')
    A('### Field-level Welch tests (unadjusted, exploratory)')
    A('')
    A('| Scope | Pair | Fields A / B | p total | p green | p red | p red fraction |')
    A('|---|---|---|---|---|---|---|')
    for _, r in wel.iterrows():
        A(f"| {r.scope} | {r.pair} | {int(r.n_a)} / {int(r.n_b)} | {r.p_total:.4f} | {r.p_live:.4f} | "
          f"{r.p_dead:.4f} | {r.p_red_fraction:.4f} |")
    A('')
    A('### Notes and limits')
    A('')
    A('* The outlier screen is post hoc and data-driven; removing two fields from repeat 1 3 h leaves only 3 fields '
      '(and five at 7 h after one removal), so these group means are descriptive and unstable. The untrimmed values '
      'are retained in the table above and in the existing per-repeat reports.')
    A('* One coupon per time point per repeat; fields are sub-samples, not independent replicates. Welch p-values are '
      'unadjusted exploratory field-level comparisons; no time effect is established or excluded.')
    A('* Exposure differs between time points and between repeat-2 images; threshold is an absolute grey level. '
      'Green and red channels were counted independently without registration; overlap can double-count structures.')
    A('* Counts are operational fluorescence detections (resolved bacterial-like objects), not verified cells or CFU. '
      'The >500 px vision rule has no qualified human audit; independent GPT-6.2 Sol audit of 140 regions gave '
      'same-rubric precision 0.76 / recall 0.39 and strict-rubric precision 0.18 / recall 0.47; see the vision package audit protocol.')
    A('')
    A('![Figure 4. Combined repeat 1 and repeat 2 after obvious-outlier removal. Left: total detection density; '
      'right: red fraction. Bars = group mean; open circles = individual fields; grey × = removed fields (prior R2 '
      'exclusions or outlier screen); error bars = SD across fields.](figures/fumehood20_combined_outlier_trimmed_20261222.png)')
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
    with open(md_path, 'w', encoding='utf-8') as fh: fh.write(md)
    docx_path = os.path.join(DS, STEM + '.docx')
    md_to_docx(md_path, docx_path, title=None)
    pdf_path = os.path.join(DS, STEM + '.pdf')
    to_pdf(docx_path, pdf_path)
    # copies
    for d in (MIRROR, PERSONAL):
        os.makedirs(d, exist_ok=True)
        for p in (md_path, docx_path, pdf_path, figpath,
                  stack_paths['repeat 1'], stack_paths['repeat 2'], stack_paths['combined'],
                  os.path.join(DS, 'fumehood20_combined_outlier_trimmed_fields_20261222.csv'),
                  os.path.join(DS, 'fumehood20_combined_outlier_trimmed_condition_summary_20261222.csv'),
                  os.path.join(DS, 'fumehood20_combined_outlier_trimmed_welch_20261222.csv'),
                  os.path.join(DS, 'fumehood20_combined_outlier_trimmed_untrimmed_reference_20261222.csv'),
                  os.path.join(DS, 'fumehood20_combined_outlier_trimmed_repeat_average_20261222.csv')):
            shutil.copy2(p, os.path.join(d, os.path.basename(p)))
    print('saved', md_path, docx_path, pdf_path, figpath)


if __name__ == '__main__':
    main()
