# -*- coding: utf-8 -*-
"""build_fumehood20_ignorebig_comparison.py — compare the current vision-resolved >500 px counts with a
version where all >500 px regions are ignored (contribute 0; 20–500 px small regions only).

Inputs:
  imagej_counts_clumpsplit/livedead_raw_counts.csv              (current, vision Option 1)
  imagej_counts_clumpsplit_repeat2/livedead_raw_counts.csv
  imagej_counts_ignorebig/livedead_raw_counts.csv               (new, --ignore-big)
  imagej_counts_ignorebig_repeat2/livedead_raw_counts.csv
  fumehood20_repeat2_exclusions_20261221.csv                    (prior R2 exclusions)
  fumehood20_combined_outlier_trimmed_fields_20261222.csv       (outlier-trimmed field status)
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from md_to_docx import md_to_docx
import fumehood20_common as common

DS = common.DS_ROOT
CUR = {
    'repeat 1': os.path.join(DS, 'imagej_counts_clumpsplit', 'livedead_raw_counts.csv'),
    'repeat 2': os.path.join(DS, 'imagej_counts_clumpsplit_repeat2', 'livedead_raw_counts.csv'),
}
BIG = {
    'repeat 1': os.path.join(DS, 'imagej_counts_ignorebig', 'livedead_raw_counts.csv'),
    'repeat 2': os.path.join(DS, 'imagej_counts_ignorebig_repeat2', 'livedead_raw_counts.csv'),
}
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
FIELD_STATUS = os.path.join(DS, 'fumehood20_combined_outlier_trimmed_fields_20261222.csv')
FIG = os.path.join(DS, 'figures')
FIG_NAME = 'fumehood20_ignore_gt500_comparison_20261222.png'
MIRROR = 'E:/LabToolbox/output/fumehood20_ignorebig_comparison_20261222'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_ignorebig_comparison_20261222')
STEM = 'fumehood20_ignore_gt500_comparison_20261222'
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
K = 1e8 / 46946.10
REPS = ['repeat 1', 'repeat 2']


def summaries():
    cur = {r: pd.read_csv(p) for r, p in CUR.items()}
    big = {r: pd.read_csv(p) for r, p in BIG.items()}
    # verify small-only table matches current small columns exactly
    for rep in REPS:
        m = cur[rep].merge(big[rep], on=['time', 'field'], suffixes=('_c', '_b'))
        for col in ('g_small_20_500', 'r_small_20_500'):
            if not (m[col + '_c'].astype(int) == m[col + '_b'].astype(int)).all():
                raise ValueError(f'small counts differ between current and ignorebig: {rep} {col}')
        if not big[rep]['count_rule'].astype(str).str.contains('ignored').all():
            raise ValueError(f'ignorebig table lacks ignore rule: {rep}')
    ex = pd.read_csv(EXCL_PATH)
    prior = {('repeat 2', str(r['time']), int(r['field'])) for _, r in ex.iterrows()
             if str(r['level']).strip().lower() == 'cell'}
    fs = pd.read_csv(FIELD_STATUS)
    trim = {(str(r['repeat']), str(r['time']), int(r['field'])) for _, r in fs.iterrows()
            if str(r['status']).strip() == 'included'}
    rows, field_rows = [], []
    for field_set in ('untrimmed_selected', 'outlier_trimmed'):
        for rep in REPS:
            for t in ORDER:
                c = cur[rep]; b = big[rep]
                all_fields = [int(x) for x in c[c.time == t].field]
                if field_set == 'untrimmed_selected':
                    keep = [f for f in all_fields if (rep, t, f) not in prior]
                else:
                    keep = [f for f in all_fields if (rep, t, f) in trim]
                cc = c[(c.time == t) & c.field.astype(int).isin(keep)].sort_values('field')
                bb = b[(b.time == t) & b.field.astype(int).isin(keep)].sort_values('field')
                if len(cc) == 0:
                    continue
                cl, cd, ct = cc.live.astype(float), cc.dead.astype(float), cc.total.astype(float)
                bl, bd, bt = bb.live.astype(float), bb.dead.astype(float), bb.total.astype(float)
                contrib_total = int(ct.sum() - bt.sum())
                contrib_live = int(cl.sum() - bl.sum())
                contrib_dead = int(cd.sum() - bd.sum())
                rows.append(dict(
                    field_set=field_set, repeat=rep, time=t, label=LAB[t], n_fields=len(keep),
                    fields=','.join(str(x) for x in keep),
                    cur_live_mean=cl.mean(), cur_live_sd=cl.std(ddof=1),
                    cur_dead_mean=cd.mean(), cur_dead_sd=cd.std(ddof=1),
                    cur_total_mean=ct.mean(), cur_total_sd=ct.std(ddof=1),
                    cur_density=ct.mean() * K, cur_density_sd=ct.std(ddof=1) * K,
                    cur_red_pct=cd.sum() / ct.sum() * 100,
                    ign_live_mean=bl.mean(), ign_live_sd=bl.std(ddof=1),
                    ign_dead_mean=bd.mean(), ign_dead_sd=bd.std(ddof=1),
                    ign_total_mean=bt.mean(), ign_total_sd=bt.std(ddof=1),
                    ign_density=bt.mean() * K, ign_density_sd=bt.std(ddof=1) * K,
                    ign_red_pct=bd.sum() / bt.sum() * 100,
                    delta_counts=ct.mean() - bt.mean(),
                    delta_density=(ct.mean() - bt.mean()) * K,
                    delta_red_pp=cd.sum() / ct.sum() * 100 - bd.sum() / bt.sum() * 100,
                    contrib_live=contrib_live, contrib_dead=contrib_dead,
                    contrib_total=contrib_total,
                    contrib_pct_total=contrib_total / ct.sum() * 100 if ct.sum() else np.nan,
                    contrib_pct_live=contrib_live / cl.sum() * 100 if cl.sum() else np.nan,
                    contrib_pct_dead=contrib_dead / cd.sum() * 100 if cd.sum() else np.nan,
                ))
                for i in range(len(cc)):
                    rc = cc.iloc[i]; rb = bb.iloc[i]
                    field_rows.append(dict(field_set=field_set, repeat=rep, time=t, field=int(rc.field),
                                           cur_live=int(rc.live), cur_dead=int(rc.dead), cur_total=int(rc.total),
                                           ign_live=int(rb.live), ign_dead=int(rb.dead), ign_total=int(rb.total),
                                           delta_live=int(rc.live - rb.live), delta_dead=int(rc.dead - rb.dead),
                                           delta_total=int(rc.total - rb.total),
                                           cur_red_pct=rc.dead / rc.total * 100 if rc.total else np.nan,
                                           ign_red_pct=rb.dead / rb.total * 100 if rb.total else np.nan))
    return pd.DataFrame(rows), pd.DataFrame(field_rows)


def make_figure(df, out_png):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    d = df[df.field_set == 'outlier_trimmed']
    fig, axes = plt.subplots(2, 2, figsize=(11.8, 7.7), sharex=False)
    x = np.arange(len(ORDER))
    colors = {'cur': '#2b6cb0', 'ign': '#999999'}
    for col, rep in enumerate(REPS):
        g = d[d.repeat == rep]
        for row, (metric, ylab, title, scale) in enumerate([
                ('density', 'Total density (×10⁶ detections cm⁻²)', 'Total density', 1e6),
                ('red_pct', 'Red fraction (%) — dead proxy', 'Red fraction', 1)]):
            ax = axes[row, col]
            cm = [g[g.time == t].cur_density.iloc[0] / scale if metric == 'density' else g[g.time == t].cur_red_pct.iloc[0] for t in ORDER]
            im = [g[g.time == t].ign_density.iloc[0] / scale if metric == 'density' else g[g.time == t].ign_red_pct.iloc[0] for t in ORDER]
            cs = [g[g.time == t].cur_density_sd.iloc[0] / scale if metric == 'density' else 0 for t in ORDER]
            iss = [g[g.time == t].ign_density_sd.iloc[0] / scale if metric == 'density' else 0 for t in ORDER]
            ax.bar(x - 0.19, cm, width=0.36, color=colors['cur'], edgecolor='black', linewidth=0.5,
                   label='Current: vision-resolved >500 px included')
            ax.bar(x + 0.19, im, width=0.36, color=colors['ign'], edgecolor='black', linewidth=0.5,
                   hatch='///', label='New: >500 px ignored (0)')
            if metric == 'density':
                ax.errorbar(x - 0.19, cm, yerr=cs, fmt='none', ecolor='black', capsize=2.5, lw=0.8)
                ax.errorbar(x + 0.19, im, yerr=iss, fmt='none', ecolor='black', capsize=2.5, lw=0.8)
            ax.set_xticks(x)
            ax.set_xticklabels([f'{LAB[t]}\n(n={int(g[g.time==t].n_fields.iloc[0])})' for t in ORDER], fontsize=8.5)
            ax.set_ylabel(ylab); ax.set_title(f'{rep.capitalize()} — {title} (outlier-trimmed fields)', fontsize=10)
            if row == 0 and col == 0:
                ax.legend(fontsize=7.8, frameon=False, loc='upper left')
            ax.grid(axis='y', ls=':', lw=0.5, color='0.8'); ax.set_axisbelow(True)
            if metric == 'density':
                top_v = max([c + e for c, e in zip(cm, cs)] + [i + e for i, e in zip(im, iss)])
                ax.set_ylim(0, top_v * 1.22)
    fig.suptitle('316L polished control — current vision-resolved >500 px vs >500 px ignored (repeat 1 + repeat 2)', fontsize=12)
    fig.text(0.5, 0.015, 'Bars = field mean; error bars (density panels) = SD across fields; red-fraction panels are pooled ratios. Same 20–500 px counts in both; >500 px contributes 0 in the ignored version. '
             'Outlier-trimmed field set of the combined report; prior R2 exclusions retained.\n'
             'Densities use the 46 946.10 µm² field area; 3/5/7 h groups have small n (see report).',
             ha='center', va='bottom', fontsize=7.6, color='0.35')
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


def to_pdf(docx_path, pdf_path):
    import win32com.client as win32
    tmpdir = os.path.join(tempfile.gettempdir(), 'fumehood20_ignorebig_docx')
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
    df, fdf = summaries()
    os.makedirs(FIG, exist_ok=True); os.makedirs(MIRROR, exist_ok=True); os.makedirs(PERSONAL, exist_ok=True)
    df.to_csv(os.path.join(DS, STEM + '_summary.csv'), index=False, encoding='utf-8-sig')
    fdf.to_csv(os.path.join(DS, STEM + '_fields.csv'), index=False, encoding='utf-8-sig')
    figpath = os.path.join(FIG, FIG_NAME)
    make_figure(df, figpath)
    d = df[df.field_set == 'outlier_trimmed']
    du = df[df.field_set == 'untrimmed_selected']
    L = []; A = L.append
    A('# 316L polished control — LIVE/DEAD, fume-hood 20 min staining')
    A('## Comparison: current vision-resolved >500 px regions vs all >500 px regions ignored')
    A('')
    A('Repeat 1 + repeat 2; 20–500 px small-region counts unchanged; both use the same images, minimum particle size 20 px '
      'and threshold = channel histogram mode + 40. The new version was produced by rerunning the counting script for both '
      'repeats with `--ignore-big` (all >500 px regions contribute 0). The current version is the delivered vision-consensus '
      'rule (Option 1 resolved-only: resolved A/F regions contribute the median resolved_count of supporting votes; '
      'dense_aggregate / artifact / uncertain contribute 0). The two earlier post hoc exclusions in repeat 2 '
      '(3 h field 3, 5 h field 6) remain applied in both versions.')
    A('')
    A('### Primary comparison — outlier-trimmed field set of the combined report')
    A('')
    A('| Repeat | Time | n fields | Current total density (×10⁶ cm⁻²) | >500 px ignored density (×10⁶ cm⁻²) | Δ density (current − ignored) | Contributed detections (sum; % of current total) | Current red fraction (%) | >500 px ignored red fraction (%) | Δ red fraction (pp) |')
    A('|---|---|---|---|---|---|---|---|---|---|')
    for _, r in d.iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {int(r.n_fields)} | {r.cur_density/1e6:.3f} | {r.ign_density/1e6:.3f} | "
          f"{r.delta_density/1e6:.3f} | {int(r.contrib_total)} ({r.contrib_pct_total:.1f}%) | {r.cur_red_pct:.2f} | "
          f"{r.ign_red_pct:.2f} | {r.delta_red_pp:+.2f} |")
    A('')
    A('### Comparison using the untrimmed selected-field set (prior R2 exclusions only)')
    A('')
    A('| Repeat | Time | n fields | Current total density (×10⁶ cm⁻²) | >500 px ignored density (×10⁶ cm⁻²) | Δ density (current − ignored) | Contributed detections (sum; % of current total) | Current red fraction (%) | >500 px ignored red fraction (%) | Δ red fraction (pp) |')
    A('|---|---|---|---|---|---|---|---|---|---|')
    for _, r in du.iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {int(r.n_fields)} | {r.cur_density/1e6:.3f} | {r.ign_density/1e6:.3f} | "
          f"{r.delta_density/1e6:.3f} | {int(r.contrib_total)} ({r.contrib_pct_total:.1f}%) | {r.cur_red_pct:.2f} | "
          f"{r.ign_red_pct:.2f} | {r.delta_red_pp:+.2f} |")
    A('')
    A('### Live and dead components (outlier-trimmed field set)')
    A('')
    A('| Repeat | Time | Current live / dead mean | >500 px ignored live / dead mean | Δ live / Δ dead (counts per field) |')
    A('|---|---|---|---|---|')
    for _, r in d.iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {r.cur_live_mean:.1f} / {r.cur_dead_mean:.1f} | "
          f"{r.ign_live_mean:.1f} / {r.ign_dead_mean:.1f} | {r.cur_live_mean-r.ign_live_mean:+.1f} / "
          f"{r.cur_dead_mean-r.ign_dead_mean:+.1f} |")
    A('')
    A('### What the >500 px rule contributes')
    A('')
    A('The difference between the current and ignored versions is exactly the vision-resolved >500 px contribution. '
      'In the outlier-trimmed set it ranges from 3.0 to 21.4 counts per field (1.2 % to 8.0 % of the current total) in '
      'five groups, and is largest in repeat 1 7 h: 182.8 counts per field, 29.0 % of the current total '
      '(1.342 vs 0.952 ×10⁶ detections cm⁻²), with red fraction changing from 15.21 % to 20.98 % (+5.77 pp). '
      'In the untrimmed selected-field set repeat 1 7 h contributes 28.0 % (1.163 vs 0.838 ×10⁶) and repeat 1 3 h 6.5 % '
      '(the two high outlier fields at 3 h were removed in the outlier-trimmed set, where the contribution is 1.2 %).')
    A('')
    A('![Figure 1. Current vision-resolved >500 px vs >500 px ignored, outlier-trimmed fields. Top: total density; '
      'bottom: red fraction; left: repeat 1; right: repeat 2. Bars = field mean; error bars = SD across fields.](figures/' + FIG_NAME + ')')
    A('')
    A('### Limits')
    A('')
    A('* The >500 px ignored version discards all large-region detections; it is a sensitivity/definition comparison, not a '
      'claim that large regions are biologically empty or that either version is more accurate. The current >500 px '
      'classification has no qualified human audit (see the vision package audit protocol).')
    A('* Outlier removal is post hoc and leaves three fields in repeat 1 3 h and five in repeat 1 7 h; the resulting means '
      'are descriptive. The untrimmed selected-field comparison is shown alongside.')
    A('* Counts are operational fluorescence detections (resolved bacterial-like objects), not verified cells or CFU; one '
      'coupon per time point per repeat and field sub-samples; exposure differs between time points/images.')
    A('')
    A('### Files')
    A('')
    A('* Summary CSV: `' + STEM + '_summary.csv`; per-field CSV: `' + STEM + '_fields.csv`')
    A('* New counts (20–500 px only): `imagej_counts_ignorebig/livedead_raw_counts.csv` and `imagej_counts_ignorebig_repeat2/livedead_raw_counts.csv`; mirrors `E:/LabToolbox/output/fumehood20_20261218_ignorebig{,_repeat2}/`')
    A('* Current counts: `imagej_counts_clumpsplit/livedead_raw_counts.csv` and `imagej_counts_clumpsplit_repeat2/livedead_raw_counts.csv`')
    A('')
    md = '\n'.join(L) + '\n'
    md_path = os.path.join(DS, STEM + '.md')
    with open(md_path, 'w', encoding='utf-8') as fh: fh.write(md)
    docx_path = os.path.join(DS, STEM + '.docx')
    md_to_docx(md_path, docx_path, title=None)
    pdf_path = os.path.join(DS, STEM + '.pdf')
    to_pdf(docx_path, pdf_path)
    for dout in (MIRROR, PERSONAL):
        os.makedirs(dout, exist_ok=True)
        for p in (md_path, docx_path, pdf_path, figpath,
                  os.path.join(DS, STEM + '_summary.csv'), os.path.join(DS, STEM + '_fields.csv'),
                  os.path.join(DS, 'imagej_counts_ignorebig', 'livedead_raw_counts.csv'),
                  os.path.join(DS, 'imagej_counts_ignorebig_repeat2', 'livedead_raw_counts.csv')):
            shutil.copy2(p, os.path.join(dout, os.path.basename(p)))
    print('saved', md_path, docx_path, pdf_path, figpath)


if __name__ == '__main__':
    main()
