# -*- coding: utf-8 -*-
"""build_fumehood20_combined_5_100_report.py — repeat 1 + 2 combined outlier-trimmed report under
the 2026-12-22 rule: auto 5–100 px + vision AI >100 px.

Reuses the established outlier-trimmed field sets (same fields as the previous combined report)
so the rule change is compared on the same fields. Counts come from:
  imagej_counts_5_100_vision/livedead_raw_counts.csv
  imagej_counts_5_100_vision_repeat2/livedead_raw_counts.csv
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fumehood20_combined_outlier_report as oldrep
from md_to_docx import md_to_docx
oldrep.STACK_RULE_FOOT = ('Counting: 5–100 px auto = 1; >100 px = Flash-vision consensus primary; '
                          '100–500 px consensus-artifact regions = 1.')

DS = oldrep.DS
IC1 = os.path.join(DS, 'imagej_counts_5_100_vision')
IC2 = os.path.join(DS, 'imagej_counts_5_100_vision_repeat2_manual7h_20261222')
IC2_VISION = os.path.join(DS, 'imagej_counts_5_100_vision_repeat2')
OV_PATH = os.path.join(DS, 'r2_7h_manual_overrides_20261222.csv')
OLD_FIELDS = os.path.join(DS, 'fumehood20_combined_outlier_trimmed_fields_20261222.csv')
OLD_COND = os.path.join(DS, 'fumehood20_combined_outlier_trimmed_condition_summary_20261222.csv')
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
FIG = os.path.join(DS, 'figures')
MIRROR = 'E:/LabToolbox/output/fumehood20_combined_5_100_vision_outlier_trimmed_20261222'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_combined_5_100_vision_20261222')
STEM = 'fumehood20_combined_report_20261222_5_100_vision_outlier_trimmed'
K = oldrep.K
ORDER = oldrep.ORDER
LAB = oldrep.LAB
REPEATS = {'repeat 1': IC1, 'repeat 2': IC2}


def build_fields():
    oldf = pd.read_csv(OLD_FIELDS)
    status_map = {(str(r['repeat']), str(r['time']), int(r['field'])): str(r['status']) for _, r in oldf.iterrows()}
    raw = {rep: pd.read_csv(os.path.join(ic, 'livedead_raw_counts.csv')) for rep, ic in REPEATS.items()}
    excl = oldrep.common.load_exclusions(EXCL_PATH, expected=oldrep.common.EXPECTED_EXCLUSIONS)
    prior = {('repeat 2', t, f) for t, f in excl}
    rows = []
    for rep in ('repeat 1', 'repeat 2'):
        d = raw[rep]
        for t in ORDER:
            g = d[d.time == t].copy().sort_values('field')
            avail = g[~g.field.astype(int).map(lambda f: (rep, t, f) in prior)]
            vals = avail.total.astype(float).to_numpy()
            med = float(np.median(vals))
            mad = float(np.median(np.abs(vals - med)) * 1.4826)
            z = 0.6745 * (vals - med) / mad if mad > 0 else np.zeros_like(vals)
            ratio = vals / med if med > 0 else np.ones_like(vals)
            zmap = {int(f): float(z[i]) for i, f in enumerate(avail.field.astype(int))}
            rmap = {int(f): float(ratio[i]) for i, f in enumerate(avail.field.astype(int))}
            for _, r in g.iterrows():
                f = int(r.field)
                st = status_map[(rep, t, f)]
                if st.startswith('outlier'):
                    st = 'outlier (field set carried from prior outlier-trimmed report)'
                rows.append(dict(repeat=rep, time=t, field=f, live=int(r.live), dead=int(r.dead),
                                 total=int(r.total), total_density=float(r.total) * K,
                                 red_fraction_pct=(float(r.dead) / r.total * 100 if r.total else np.nan),
                                 group_median_total=med, group_mad_total=mad,
                                 modified_z=zmap.get(f, np.nan), ratio_to_median=rmap.get(f, np.nan),
                                 status=st))
    return pd.DataFrame(rows), raw, prior


def main():
    fields, raw, prior = build_fields()
    cond = oldrep.summarize(fields, fields)
    wel = oldrep.welch_rows(fields)
    untrim = []
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            g = raw[rep][raw[rep].time == t]
            if rep == 'repeat 2':
                g = g[~g.field.astype(int).map(lambda f: (rep, t, f) in prior)]
            untrim.append(dict(repeat=rep, time=t, n_fields=len(g),
                               total_density=g.total.mean() * K, total_density_sd=g.total.std(ddof=1) * K,
                               pooled_red=g.dead.sum() / g.total.sum() * 100))
    untrim = pd.DataFrame(untrim)
    removed = fields[fields.status != 'included'].copy()
    os.makedirs(FIG, exist_ok=True)
    os.makedirs(os.path.join(MIRROR, 'figures'), exist_ok=True)
    os.makedirs(os.path.join(PERSONAL, 'figures'), exist_ok=True)
    for fn, d in [('fumehood20_combined_5_100_vision_outlier_trimmed_fields_20261222.csv', fields),
                  ('fumehood20_combined_5_100_vision_outlier_trimmed_condition_summary_20261222.csv', cond),
                  ('fumehood20_combined_5_100_vision_outlier_trimmed_welch_20261222.csv', wel),
                  ('fumehood20_combined_5_100_vision_outlier_trimmed_untrimmed_reference_20261222.csv', untrim)]:
        d.to_csv(os.path.join(DS, fn), index=False, encoding='utf-8-sig')
    figpath = os.path.join(FIG, 'fumehood20_combined_5_100_vision_outlier_trimmed_20261222.png')
    oldrep.make_figure(fields, figpath)
    stack_paths = {}
    for mode, fname in (('repeat 1', 'fumehood20_combined_5_100_vision_outlier_trimmed_stacked_repeat1_20261222.png'),
                        ('repeat 2', 'fumehood20_combined_5_100_vision_outlier_trimmed_stacked_repeat2_20261222.png'),
                        ('combined', 'fumehood20_combined_5_100_vision_outlier_trimmed_stacked_repeat12avg_20261222.png')):
        sp = os.path.join(FIG, fname)
        oldrep.make_stacked_figure(fields, sp, mode)
        stack_paths[mode] = sp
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
    av.to_csv(os.path.join(DS, 'fumehood20_combined_5_100_vision_outlier_trimmed_repeat_average_20261222.csv'),
              index=False, encoding='utf-8-sig')
    oldcond = pd.read_csv(OLD_COND) if os.path.exists(OLD_COND) else None
    ov = pd.read_csv(OV_PATH) if os.path.exists(OV_PATH) else pd.DataFrame()
    raw_vis2 = pd.read_csv(os.path.join(IC2_VISION, 'livedead_raw_counts.csv'))
    L = []; A = L.append
    A('# 316L polished control — LIVE/DEAD, fume-hood 20 min staining — combined repeat 1 + repeat 2 report')
    A('')
    A('## Revised 2026-12-22 rule (5–100 px auto + >100 px vision AI; 100–500 px consensus-artifact regions count 1) + repeat 2 · 7 h manual review, obvious-outlier field set (≥3 fields per group)')
    A('')
    A('This report combines repeat 1 (18 Dec 2026, 16 fields) and repeat 2 (21 Dec 2026, 18 fields) under the '
      '2026-12-22 counting rule: threshold = channel histogram mode + 40, 8-connected regions; '
      '**5–100 px** components count once each (auto); every **>100 px** component is classified/counted by the '
      'frozen DeepSeek Flash vision consensus (3 independent calls; Option 1 resolved-only: majority A/F regions '
      'contribute the median resolved_count of supporting votes; dense_aggregate / uncertain contribute 0). '
      '**Add-on rule (revised 22 Dec 2026): a 100–500 px component whose consensus superclass is artifact is '
      'counted as 1 (the whole region treated as one bacterium).** The >100 px package contains 4,962 components '
      '(719 >500 px reused from the 2026-12-21 package + 4,243 fresh 101–500 px calls; 12,729 calls, 0 API errors). '
      'Of the 4,243 components at 101–500 px, 3,580 (84.4%) have consensus superclass artifact and now contribute 1 '
      'each (3,503 with 3/3 artifact-class votes and 77 with a 2/3 artifact majority). Total primary count across '
      'all >100 px components increases from 2,345 to 5,925. Repeat 2 · 7 h counts additionally incorporate the '
      "user's manual review as described below; all other repeats/times are unchanged automated counts.")
    A('')
    A('### Repeat 2 · 7 h manual review (user manual count, 22 Dec 2026)')
    A('')
    A('The user manually counted the original repeat 2 · 7 h images in the manual counter. Nine field/channel '
      'annotation files contain edits (green fields 2–7; red fields 2, 4, 7): **31 >100 px regions were changed** with '
      '**188 manual click points** total; each changed region now contributes its manual point count instead of the '
      'automated >100 px vision contribution. All other regions in these files, and all fields/channels without a '
      'manual annotation file, are treated as reviewed and keep their automated counts (5–100 px auto + >100 px '
      'vision consensus incl. 100–500 px artifact = 1). The automated pre-manual values remain in '
      '`imagej_counts_5_100_vision_repeat2/`; manual overrides are listed in `r2_7h_manual_overrides_20261222.csv`.')
    A('')
    if len(ov):
        A('| Field | Green automated → manual | Red automated → manual | Changed regions (G / R) | Manual points (G / R) | Field total automated → manual |')
        A('|---|---|---|---|---|---|')
        for fld in range(1, 8):
            old_r = raw_vis2[(raw_vis2.time == '7h') & (raw_vis2.field == fld)].iloc[0]
            new_r = raw['repeat 2'][(raw['repeat 2'].time == '7h') & (raw['repeat 2'].field == fld)].iloc[0]
            og = ov[(ov.field == fld) & (ov.channel == 'g')]
            orr = ov[(ov.field == fld) & (ov.channel == 'r')]
            A(f"| {fld} | {int(old_r.live)} → {int(new_r.live)} | {int(old_r.dead)} → {int(new_r.dead)} | "
              f"{len(og)} / {len(orr)} | {int(og.manual_points.sum())} / {int(orr.manual_points.sum())} | "
              f"{int(old_r.total)} → {int(new_r.total)} |")
        A('')
        A('Repeat 2 · 7 h totals: automated live/dead/total = 1,157 / 800 / 1,957 (mean density 0.596 ×10⁶ cm⁻²); '
          'after manual review = 1,268 / 868 / 2,136 (mean density 0.650 ×10⁶ cm⁻², +9.1%). Pooled red fraction '
          'changes from 40.88% to 40.64%.')
        A('')
    A('### Outlier rule and field set (carried from the previous combined report)')
    A('')
    A('The two repeat-2 fields removed earlier by user instruction (3 h field 3 and 5 h field 6) remain excluded. '
      'The additional outlier fields are the same as in the previous outlier-trimmed combined report '
      '(R1 3 h fields 4 and 5; R1 7 h field 2), so old and new counting rules are compared on identical fields. '
      'Applying the same median/MAD + 0.4–2.5× median screen to the present counts returns the same three outlier '
      'fields (R1 3 h f4/f5 ratios 2.81/3.25, modified z 4.23/5.25; R1 7 h f2 ratio 0.27); only total count is used.')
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
    if oldcond is not None:
        A('### Comparison with the previous rule on the same fields (old 20–500 px auto + >500 px vision → revised 5–100 px auto + >100 px vision AI + 100–500 px artifact = 1 + repeat 2 · 7 h manual review)')
        A('')
        A('| Repeat | Time | Old density (×10⁶) | New density (×10⁶) | Δ density (new − old) | Old pooled red (%) | New pooled red (%) |')
        A('|---|---|---|---|---|---|---|')
        for _, c in cond.iterrows():
            o = oldcond[(oldcond.repeat == c['repeat']) & (oldcond.time == c['time'])].iloc[0]
            A(f"| {c['repeat']} | {LAB[c['time']]} | {o.total_density/1e6:.3f} | {c.total_density/1e6:.3f} | "
              f"{(c.total_density - o.total_density)/1e6:+.3f} | {o.pooled_red:.2f} | {c.pooled_red:.2f} |")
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
    A('Green = SYTO 9-channel detections (live proxy), red = PI-channel detections (dead proxy); bars are stacked, '
      'error bars are SD of field totals, open symbols are individual fields and grey × are removed fields. '
      'The 1+2 average is an **equal-weight mean of the repeat 1 and repeat 2 group means** at each time point '
      '(not a field-weighted pool); its error bars are the SD across all included fields from both repeats.')
    A('')
    A('![Figure 1. Repeat 1 — green + red stacked detection density, outlier-trimmed fields.]'
      '(figures/fumehood20_combined_5_100_vision_outlier_trimmed_stacked_repeat1_20261222.png)')
    A('')
    A('![Figure 2. Repeat 2 — green + red stacked detection density, outlier-trimmed fields.]'
      '(figures/fumehood20_combined_5_100_vision_outlier_trimmed_stacked_repeat2_20261222.png)')
    A('')
    A('![Figure 3. Repeat 1 + repeat 2 equal-weight average — green + red stacked detection density.]'
      '(figures/fumehood20_combined_5_100_vision_outlier_trimmed_stacked_repeat12avg_20261222.png)')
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
    A('* Field-inclusion status is carried from the previous outlier-trimmed combined report so the new rule is '
      'compared on the same fields; removing two fields from repeat 1 3 h leaves only 3 fields, so those means are '
      'descriptive and unstable. The untrimmed values are retained in the table above.')
    A('* One coupon per time point per repeat; fields are sub-samples, not independent replicates. Welch p-values are '
      'unadjusted exploratory field-level comparisons; no time effect is established or excluded.')
    A('* Exposure differs between time points and between repeat-2 images; threshold is an absolute grey level. '
      'Green and red channels were counted independently without registration; overlap can double-count structures.')
    A('* Counts are operational fluorescence detections (resolved bacterial-like objects), not verified cells or CFU. '
      'The >100 px vision rule has no qualified human audit; the earlier 140-region blinded audit covered only the '
      '>500 px subset (GPT-6.2 Sol; same-rubric precision 0.76 / recall 0.39; strict-rubric precision 0.18 / recall 0.47). '
      'Per-field raw-vs-annotated QC for all 34 fields (automated counts before the repeat 2 · 7 h manual review) is in `qc_5_100_vision_20261222/`.')
    A('* The repeat 2 · 7 h manual review changed 31 >100 px regions (188 clicks) and is integrated in all repeat 2 · 7 h '
      'numbers, the 1+2 average and Welch tests; all other regions/fields are unchanged automated counts treated as reviewed.')
    A('')
    A('![Figure 4. Combined repeat 1 and repeat 2 after obvious-outlier removal. Left: total detection density; '
      'right: red fraction. Bars = group mean; open circles = individual fields; grey × = removed fields (prior R2 '
      'exclusions or outlier screen); error bars = SD across fields.](figures/fumehood20_combined_5_100_vision_outlier_trimmed_20261222.png)')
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
    oldrep.to_pdf(docx_path, pdf_path)
    files = [md_path, docx_path, pdf_path, figpath, stack_paths['repeat 1'], stack_paths['repeat 2'], stack_paths['combined'],
             os.path.join(DS, 'fumehood20_combined_5_100_vision_outlier_trimmed_fields_20261222.csv'),
             os.path.join(DS, 'fumehood20_combined_5_100_vision_outlier_trimmed_condition_summary_20261222.csv'),
             os.path.join(DS, 'fumehood20_combined_5_100_vision_outlier_trimmed_welch_20261222.csv'),
             os.path.join(DS, 'fumehood20_combined_5_100_vision_outlier_trimmed_untrimmed_reference_20261222.csv'),
             os.path.join(DS, 'fumehood20_combined_5_100_vision_outlier_trimmed_repeat_average_20261222.csv'),
             os.path.join(DS, 'r2_7h_manual_overrides_20261222.csv'),
             os.path.join(DS, 'imagej_counts_5_100_vision_repeat2_manual7h_20261222', 'livedead_raw_counts.csv'),
             os.path.join(DS, 'imagej_counts_5_100_vision_repeat2_manual7h_20261222', 'livedead_summary.csv')]
    for d in (MIRROR, PERSONAL):
        os.makedirs(os.path.join(d, 'figures'), exist_ok=True)
        for p in files:
            bn = os.path.basename(p)
            shutil.copy2(p, os.path.join(d, bn))
            if bn.endswith('.png'):
                shutil.copy2(p, os.path.join(d, 'figures', bn))
    print('saved', md_path, docx_path, pdf_path, figpath)


if __name__ == '__main__':
    main()
