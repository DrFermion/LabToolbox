# -*- coding: utf-8 -*-
"""build_fumehood20_combined_5_100_astra_report.py — combined repeat 1 + repeat 2 report with
ASTRA-screened 5–100 px counts (2026-12-22), >100 px Flash-vision counts, 100–500 px artifact-as-one,
and the repeat 2 · 7 h manual review.
"""
from __future__ import annotations

import os
import shutil
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fumehood20_combined_outlier_report as oldrep
from md_to_docx import md_to_docx

oldrep.STACK_RULE_FOOT = ('Counting: 5–100 px = ASTRA-screened high-confidence candidates only; '
                          '>100 px = Flash-vision consensus primary; 100–500 px consensus-artifact regions = 1.')
oldrep.FIG_RULE_FOOT = ('Counts: 5–100 px = ASTRA high-confidence candidates only; >100 px = Flash-vision '
                        'consensus primary; 100–500 px consensus-artifact regions = 1. ')

DS = oldrep.DS
IC1 = os.path.join(DS, 'imagej_counts_5_100_astra_20261222')
IC2 = os.path.join(DS, 'imagej_counts_5_100_astra_repeat2_manual7h_20261222')
IC2_AUTO = os.path.join(DS, 'imagej_counts_5_100_astra_repeat2')
OLD_IC1 = os.path.join(DS, 'imagej_counts_5_100_vision')
OLD_IC2 = os.path.join(DS, 'imagej_counts_5_100_vision_repeat2_manual7h_20261222')
OV_PATH = os.path.join(DS, 'r2_7h_manual_overrides_20261222.csv')
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
SCREEN_SUM = 'E:/LabToolbox/output/fumehood20_astra_screen_20261222/all_small_object_screening_summary.csv'
FIG = os.path.join(DS, 'figures')
MIRROR = 'E:/LabToolbox/output/fumehood20_combined_5_100_astra_outlier_trimmed_20261222'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_combined_5_100_astra_20261222')
STEM = 'fumehood20_combined_report_20261222_5_100_astra_outlier_trimmed'
PREFIX = 'fumehood20_combined_5_100_astra_outlier_trimmed'
K = oldrep.K
ORDER = oldrep.ORDER
LAB = oldrep.LAB
REPEATS = {'repeat 1': IC1, 'repeat 2': IC2}


def fmt(v, nd=2):
    if pd.isna(v):
        return '—'
    return f'{v:.{nd}f}'


def compute_fields(raw):
    rows = []
    for rep in ('repeat 1', 'repeat 2'):
        d = raw[rep]
        for t in ORDER:
            g = d[d.time == t].copy().sort_values('field')
            avail = g[~g.field.astype(int).map(lambda f: (rep, t, f) in PRIOR)]
            vals = avail.total.astype(float).to_numpy()
            med = float(np.median(vals))
            mad = float(np.median(np.abs(vals - med)) * 1.4826)
            z = 0.6745 * (vals - med) / mad if mad > 0 else np.zeros_like(vals)
            ratio = vals / med if med > 0 else np.ones_like(vals)
            flags = (ratio < 0.4) | (ratio > 2.5) | (np.abs(z) > 3.5)
            # keep at least 3 fields per group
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
                if (rep, t, f) in PRIOR:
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


def old_on_same_fields(old_raw, status_df):
    status = {(str(r['repeat']), str(r['time']), int(r['field'])): (str(r['status']), float(r['group_median_total']),
                                                           float(r['modified_z']), float(r['ratio_to_median']))
              for _, r in status_df.iterrows()}
    rows = []
    for rep in ('repeat 1', 'repeat 2'):
        d = old_raw[rep]
        for t in ORDER:
            g = d[d.time == t].sort_values('field')
            for _, r in g.iterrows():
                f = int(r.field)
                st, med, z, ratio = status[(rep, t, f)]
                rows.append(dict(repeat=rep, time=t, field=f, live=int(r.live), dead=int(r.dead),
                                 total=int(r.total), total_density=float(r.total) * K,
                                 red_fraction_pct=(float(r.dead) / r.total * 100 if r.total else np.nan),
                                 group_median_total=med, modified_z=z, ratio_to_median=ratio, status=st))
    return pd.DataFrame(rows)


PRIOR = None


def main():
    global PRIOR
    raw = {rep: pd.read_csv(os.path.join(ic, 'livedead_raw_counts.csv')) for rep, ic in REPEATS.items()}
    old_raw = {'repeat 1': pd.read_csv(os.path.join(OLD_IC1, 'livedead_raw_counts.csv')),
               'repeat 2': pd.read_csv(os.path.join(OLD_IC2, 'livedead_raw_counts.csv'))}
    excl = oldrep.common.load_exclusions(EXCL_PATH, expected=oldrep.common.EXPECTED_EXCLUSIONS)
    PRIOR = {('repeat 2', t, f) for t, f in excl}
    fields = compute_fields(raw)
    oldfields = old_on_same_fields(old_raw, fields)
    cond = oldrep.summarize(fields, fields)
    oldcond = oldrep.summarize(oldfields, oldfields)
    wel = oldrep.welch_rows(fields)
    untrim = []
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            g = raw[rep][raw[rep].time == t]
            if rep == 'repeat 2':
                g = g[~g.field.astype(int).map(lambda f: (rep, t, f) in PRIOR)]
            untrim.append(dict(repeat=rep, time=t, n_fields=len(g),
                               total_density=g.total.mean() * K, total_density_sd=g.total.std(ddof=1) * K,
                               pooled_red=g.dead.sum() / g.total.sum() * 100))
    untrim = pd.DataFrame(untrim)
    removed = fields[fields.status != 'included'].copy()
    os.makedirs(FIG, exist_ok=True)
    for d in (os.path.join(MIRROR, 'figures'), os.path.join(PERSONAL, 'figures')):
        os.makedirs(d, exist_ok=True)
    out_csv = {}
    for name, df in [('fields', fields), ('condition_summary', cond), ('welch', wel),
                     ('untrimmed_reference', untrim)]:
        p = os.path.join(DS, f'{PREFIX}_{name}_20261222.csv')
        df.to_csv(p, index=False, encoding='utf-8-sig'); out_csv[name] = p
    figpath = os.path.join(FIG, f'{PREFIX}_20261222.png')
    oldrep.make_figure(fields, figpath)
    stack_paths = {}
    for mode, fname in (('repeat 1', f'{PREFIX}_stacked_repeat1_20261222.png'),
                        ('repeat 2', f'{PREFIX}_stacked_repeat2_20261222.png'),
                        ('combined', f'{PREFIX}_stacked_repeat12avg_20261222.png')):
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
    av_path = os.path.join(DS, f'{PREFIX}_repeat_average_20261222.csv')
    av.to_csv(av_path, index=False, encoding='utf-8-sig'); out_csv['repeat_average'] = av_path
    # screening summary tables
    scr = pd.read_csv(SCREEN_SUM)
    scr['repeat'] = scr.repeat_key.map({'repeat1': 'repeat 1', 'repeat2': 'repeat 2'})
    gtot = scr.groupby(['repeat', 'time'], as_index=False)[['total_original_small', 'high_confidence_candidate',
                                                             'probable_background_artifact', 'ambiguous_review']].sum()
    gtot['hc_pct'] = (gtot.high_confidence_candidate / gtot.total_original_small * 100).round(1)
    scr_ch = scr.groupby(['repeat', 'time', 'channel'], as_index=False)[['total_original_small', 'high_confidence_candidate',
                                                                          'probable_background_artifact', 'ambiguous_review']].sum()
    scr_ch['hc_pct'] = (scr_ch.high_confidence_candidate / scr_ch.total_original_small * 100).round(1)
    scr_all = dict(total=int(scr.total_original_small.sum()), hc=int(scr.high_confidence_candidate.sum()),
                   art=int(scr.probable_background_artifact.sum()), amb=int(scr.ambiguous_review.sum()))
    # manual review values
    ov = pd.read_csv(OV_PATH)
    raw_auto2 = pd.read_csv(os.path.join(IC2_AUTO, 'livedead_raw_counts.csv'))
    auto7 = raw_auto2[raw_auto2.time == '7h'].sort_values('field')
    post7 = raw['repeat 2'][raw['repeat 2'].time == '7h'].sort_values('field')
    # build report
    L = []; A = L.append
    A('# 316L polished control — LIVE/DEAD, fume-hood 20 min staining — combined repeat 1 + repeat 2 report')
    A('')
    A('## 22 December 2026 rule: ASTRA-screened 5–100 px counts + >100 px vision AI + 100–500 px consensus-artifact regions = 1 + repeat 2 · 7 h manual review, obvious-outlier field set')
    A('')
    A('This report combines repeat 1 (18 Dec 2026, 16 fields) and repeat 2 (21 Dec 2026, 18 fields). Threshold = '
      'channel histogram mode + 40, 8-connected regions. **5–100 px components** are first generated by the '
      'threshold and then screened with the ASTRA-consulted second-stage rule; **only high-confidence candidates '
      'count 1**. A component is retained when `contrast_mean ≥ 30` AND `snr_mean ≥ 5` AND `contrast_max ≥ 40` AND '
      '`solidity_px ≥ 0.75` AND `aspect_ratio ≤ 3.5`, where contrast is the component mean minus the local 2–3 px '
      'ring median, SNR = contrast / max(ring MAD×1.4826, 3), contrast_max = component max − ring median, solidity '
      'is pixel area / filled convex-hull area, and aspect ratio is from the minimum-area rectangle. Components '
      'with `contrast_mean < 20` AND `snr_mean < 3` are flagged probable background artifacts; all remaining '
      'components are ambiguous/review. Neither probable artifacts nor ambiguous components are counted. Across all '
      '34 fields, 10,448 threshold components in the 5–100 px range were screened: 6,864 (65.7%) retained as '
      'high-confidence candidates, 831 (8.0%) flagged probable background artifacts and 2,753 (26.3%) ambiguous; '
      'the per-group breakdown is given below. The screen was chosen directly from ASTRA’s 22 Dec 2026 visual '
      'consultation and applied without manual ground-truth labelling; no human audit of the 5–100 px screen was '
      'performed. Every **>100 px** component remains classified/counted by the frozen DeepSeek Flash vision '
      'consensus (4,962 components; 12,729 calls, 0 API errors; Option 1 resolved-only; 100–500 px consensus '
      'artifact = 1; total primary count 5,925). Repeat 2 · 7 h counts additionally incorporate the user’s manual '
      'review of >100 px regions as described below.')
    A('')
    A('### 5–100 px ASTRA screening: retained vs excluded components')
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
    A(f"Across all fields: {scr_all['total']:,} original 5–100 px components → {scr_all['hc']:,} retained "
      f"({100*scr_all['hc']/scr_all['total']:.1f}%), {scr_all['art']:,} probable background artifacts "
      f"({100*scr_all['art']/scr_all['total']:.1f}%), {scr_all['amb']:,} ambiguous ({100*scr_all['amb']/scr_all['total']:.1f}%). "
      'Retention depends strongly on group/channel: repeat 1 3 h retains ~89% in both channels, whereas repeat 2 3 h '
      'retains 18.6% green and 37.7% red; green objects are retained less often than red in several groups. The '
      'screen is a strict feature-based classification, not a validated viability assay.')
    A('')
    A('### Repeat 2 · 7 h manual review (user manual count, 22 Dec 2026)')
    A('')
    A('The user manually counted the original repeat 2 · 7 h images in the manual counter. Nine field/channel '
      'annotation files contain edits (green fields 2–7; red fields 2, 4, 7): **31 >100 px regions were changed** with '
      '**188 manual click points** total; each changed region contributes its manual point count instead of the '
      'automated >100 px vision contribution. The 5–100 px counts remain the ASTRA-screened values; all other regions '
      'in these files, and all fields/channels without a manual annotation file, keep their automated counts '
      '(ASTRA-screened 5–100 px + >100 px vision consensus incl. 100–500 px artifact = 1). Automated pre-manual '
      f"repeat 2 · 7 h totals: live/dead/total = {int(auto7.live.sum())}/{int(auto7.dead.sum())}/{int(auto7.total.sum())} "
      f"(mean density {auto7.total.mean()*K/1e6:.3f} ×10⁶ cm⁻²); after manual review = "
      f"{int(post7.live.sum())}/{int(post7.dead.sum())}/{int(post7.total.sum())} "
      f"(mean density {post7.total.mean()*K/1e6:.3f} ×10⁶ cm⁻², "
      f"+{100*(post7.total.mean()/auto7.total.mean()-1):.1f}%). Pooled red fraction changes from "
      f"{100*auto7.dead.sum()/auto7.total.sum():.2f}% to {100*post7.dead.sum()/post7.total.sum():.2f}%.")
    A('')
    if len(ov):
        A('| Field | Green automated → manual | Red automated → manual | Changed regions (G / R) | Manual points (G / R) | Field total automated → manual |')
        A('|---|---|---|---|---|---|')
        for fld in range(1, 8):
            old_r = raw_auto2[(raw_auto2.time == '7h') & (raw_auto2.field == fld)].iloc[0]
            new_r = raw['repeat 2'][(raw['repeat 2'].time == '7h') & (raw['repeat 2'].field == fld)].iloc[0]
            og = ov[(ov.field == fld) & (ov.channel == 'g')]
            orr = ov[(ov.field == fld) & (ov.channel == 'r')]
            A(f"| {fld} | {int(old_r.live)} → {int(new_r.live)} | {int(old_r.dead)} → {int(new_r.dead)} | "
              f"{len(og)} / {len(orr)} | {int(og.manual_points.sum())} / {int(orr.manual_points.sum())} | "
              f"{int(old_r.total)} → {int(new_r.total)} |")
        A('')
    A('### Outlier rule and field set (re-run on the ASTRA-screened counts)')
    A('')
    A('The two repeat-2 prior exclusions (3 h field 3 and 5 h field 6) remain excluded. Because the 5–100 px counts '
      'changed under ASTRA screening, the median/MAD screen (total count outside 0.4–2.5× group median or '
      '|modified z| > 3.5, requiring ≥3 fields remaining per group) was re-run on the new totals. It flags the same '
      'R1 3 h fields 4/5 and R1 7 h field 2 as before, and now also flags **R2 3 h field 5** (ratio to median '
      f"{fmt(removed[(removed.repeat=='repeat 2')&(removed.time=='3h')&(removed.field==5)].ratio_to_median.iloc[0], 2)}). "
      'All groups retain at least 3 included fields.')
    A('')
    A('| Repeat | Time | Field | Live | Dead | Total | Red fraction (%) | Group median | Ratio to median | Modified z | Action |')
    A('|---|---|---|---|---|---|---|---|---|---|---|')
    for _, r in removed.sort_values(['repeat', 'time', 'field']).iterrows():
        A(f"| {r['repeat']} | {LAB[r['time']]} | {int(r['field'])} | {int(r['live'])} | {int(r['dead'])} | "
          f"{int(r['total'])} | {r.red_fraction_pct:.1f} | {r.group_median_total:.0f} | {fmt(r.ratio_to_median, 2)} | "
          f"{fmt(r.modified_z, 2)} | {r.status} |")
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
    A('### Comparison with the previous counting rule on the same fields')
    A('')
    A('Previous rule = unscreened 5–100 px auto counts + >100 px Flash-vision primary (100–500 px artifact = 1) + '
      'the same repeat 2 · 7 h manual review, recomputed on the ASTRA-screened field set (R2 3 h field 5 now excluded '
      'by the new outlier screen).')
    A('')
    A('| Repeat | Time | Previous rule density (×10⁶) | New ASTRA density (×10⁶) | Δ density (new − previous) | Previous pooled red (%) | New pooled red (%) |')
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
      'The 1+2 average is an equal-weight mean of the repeat 1 and repeat 2 group means at each time point '
      '(not a field-weighted pool); its error bars are the SD across all included fields from both repeats.')
    A('')
    A('![Figure 1. Repeat 1 — green + red stacked detection density, outlier-trimmed fields.]('
      f'figures/{PREFIX}_stacked_repeat1_20261222.png)')
    A('')
    A('![Figure 2. Repeat 2 — green + red stacked detection density, outlier-trimmed fields.]('
      f'figures/{PREFIX}_stacked_repeat2_20261222.png)')
    A('')
    A('![Figure 3. Repeat 1 + repeat 2 equal-weight average — green + red stacked detection density.]('
      f'figures/{PREFIX}_stacked_repeat12avg_20261222.png)')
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
    A('* The ASTRA screen is applied without manual ground-truth labels (user instruction, 22 Dec 2026): thresholds '
      'come from ASTRA’s visual review and feature distributions, not from labelled objects. A 5–10 px component '
      'contains few pixels, and the rule can remove genuine dim bacteria; green objects are retained less often than '
      'red in several groups, so green/red counts, red fractions and viability percentages are screen-sensitive. '
      'The values are operational fluorescence detections, not verified cells or CFU.')
    A('* One coupon per time point per repeat; fields are sub-samples, not independent replicates. Welch p-values are '
      'unadjusted exploratory field-level comparisons; no time effect is established or excluded.')
    A('* Exposure differs between time points and between repeat-2 images; threshold is an absolute grey level. '
      'Green and red channels were counted independently without registration; overlap can double-count structures.')
    A('* The >100 px vision rule has no qualified human audit; the earlier 140-region blinded audit covered only the '
      '>500 px subset (GPT-6.2 Sol; same-rubric precision 0.76 / recall 0.39; strict-rubric precision 0.18 / recall '
      '0.47). The 34-field QC PDF shows the pre-ASTRA automated baseline; the ASTRA screening examples and '
      'per-component features are archived alongside this report.')
    A('* The repeat 2 · 7 h manual review changed 31 >100 px regions (188 clicks) and is integrated in all repeat 2 · 7 h '
      'numbers, the 1+2 average and Welch tests; 5–100 px counts remain ASTRA-screened values.')
    A('* Field-inclusion status was recomputed on the ASTRA-screened totals; R1 3 h has 3 included fields after '
      'outlier removal (descriptive, unstable); untrimmed values are retained in the table above.')
    A('')
    A('![Figure 4. Combined repeat 1 and repeat 2 after obvious-outlier removal. Left: total detection density; '
      'right: red fraction. Bars = group mean; open circles = individual fields; grey × = removed fields (prior R2 '
      f'exclusions or outlier screen); error bars = SD across fields.](figures/{PREFIX}_20261222.png)')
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
             out_csv['fields'], out_csv['condition_summary'], out_csv['welch'], out_csv['untrimmed_reference'],
             out_csv['repeat_average'], OV_PATH,
             os.path.join(IC1, 'livedead_raw_counts.csv'), os.path.join(IC1, 'livedead_summary.csv'),
             os.path.join(IC2, 'livedead_raw_counts.csv'), os.path.join(IC2, 'livedead_summary.csv'),
             os.path.join(SCREEN_SUM),
             'E:/LabToolbox/output/fumehood20_astra_screen_20261222/all_small_object_features_v3.csv']
    for d in (MIRROR, PERSONAL):
        os.makedirs(os.path.join(d, 'figures'), exist_ok=True)
        for p in files:
            bn = os.path.basename(p)
            shutil.copy2(p, os.path.join(d, bn))
            if bn.endswith('.png'):
                shutil.copy2(p, os.path.join(d, 'figures', bn))
    print('saved', md_path, docx_path, pdf_path, figpath)
    print('key condition summary:')
    print(cond[['repeat', 'time', 'n_fields', 'total_density', 'pooled_red']].to_string(index=False))


if __name__ == '__main__':
    main()
