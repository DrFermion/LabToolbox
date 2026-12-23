# -*- coding: utf-8 -*-
"""build_fumehood20_repeat2_report.py — repeat 2 recount + repeat 1 vs repeat 2 comparison report
(md -> docx -> pdf), with documented repeat-2 field exclusions and round-2 review additions.

Reads:
  <DS>/fumehood20_condition_summary_clumpsplit.csv                 (repeat 1)
  <DS>/fumehood20_condition_summary_clumpsplit_repeat2.csv         (selected repeat-2 fields)
  <DS>/fumehood20_condition_summary_clumpsplit_repeat2_allfields.csv (all 18 repeat-2 fields)
  <DS>/fumehood20_repeat2_exclusions_20261221.csv                  (registry; post hoc)
  <DS>/fumehood20_repeat1_vs_repeat2_comparison.csv
  <DS>/fumehood20_repeat1_vs_repeat2_welch.csv
  <DS>/fumehood20_channel_overlap.csv
  <DS>/fumehood20_sensitivity_20261221.csv
  <DS>/fumehood20_component_audit_repeat1.csv, ..._repeat2.csv
  <DS>/fumehood20_streak_sensitivity.csv, fumehood20_streak_sensitivity_example_r1_7h_field6.csv
  <DS>/imagej_counts_clumpsplit*/livedead_raw_counts.csv, livedead_summary.csv, acquisition_qc.csv,
        verify_region_counts_cv2.csv
  <DS>/figures/fumehood20_repeat2_clumpsplit.png, fumehood20_repeat1_vs_repeat2_clumpsplit_20261221.png
  <DS>/figures/audit_*.png

Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/build_fumehood20_repeat2_report.py
"""
from __future__ import annotations

import io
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

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
IC1 = os.path.join(DS, 'imagej_counts_clumpsplit')
IC2 = os.path.join(DS, 'imagej_counts_clumpsplit_repeat2')
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
FIG = os.path.join(DS, 'figures')
MIRROR1 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit'
MIRROR2 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_repeat2_20261221')
STEM = 'fumehood20_repeat2_report_20261221_clumpsplit'
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
K_CM2 = 1e8 / 46946.10
MINPX = 20
GROUP = {'repeat 1': 'R1', 'repeat 2': 'R2'}


def check_verification(path: str, raw: pd.DataFrame, minpx: int = MINPX,
                       expected_rows: int = 36) -> pd.DataFrame:
    return common.check_verification(path, raw, minpx=minpx, expected_rows=expected_rows)


def audit_example(aud: pd.DataFrame, repeat: str, time: str, channel: str,
                  field: int, label: int) -> pd.Series:
    m = aud[(aud['repeat'] == repeat) & (aud['time'] == time) & (aud['channel'] == channel)
            & (aud['field'] == int(field)) & (aud['label'] == int(label))]
    if len(m) != 1:
        raise ValueError(f'audit example not unique/found: {repeat} {time} {channel} '
                         f'field {field} label {label} (rows={len(m)})')
    return m.iloc[0]


def to_pdf(docx_path: str, pdf_path: str) -> bool:
    try:
        import win32com.client as win32
    except Exception as exc:  # pragma: no cover
        print('!! win32com unavailable:', exc)
        return False
    tmpdir = os.path.join(tempfile.gettempdir(), 'fumehood20_r2_docx')
    os.makedirs(tmpdir, exist_ok=True)
    tmp_docx = os.path.join(tmpdir, 'report.docx')
    tmp_pdf = os.path.join(tmpdir, 'report.pdf')
    for p in (tmp_docx, tmp_pdf):
        try:
            os.remove(p)
        except OSError:
            pass
    shutil.copy2(docx_path, tmp_docx)
    word = None
    try:
        word = win32.Dispatch('Word.Application')
        word.Visible = False
        doc = word.Documents.Open(tmp_docx)
        doc.ExportAsFixedFormat(tmp_pdf, 17)
        doc.Close(False)
        word.Quit()
        shutil.copy2(tmp_pdf, pdf_path)
        return True
    except Exception as exc:  # pragma: no cover
        print('!! PDF failed:', exc)
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        return False


def main() -> None:
    c1 = pd.read_csv(os.path.join(DS, 'fumehood20_condition_summary_clumpsplit.csv'))
    c2 = pd.read_csv(os.path.join(DS, 'fumehood20_condition_summary_clumpsplit_repeat2.csv'))
    c2_all = pd.read_csv(os.path.join(DS, 'fumehood20_condition_summary_clumpsplit_repeat2_allfields.csv'))
    w = pd.read_csv(os.path.join(DS, 'fumehood20_repeat1_vs_repeat2_welch.csv'))
    excl = common.load_exclusions(EXCL_PATH, expected=common.EXPECTED_EXCLUSIONS)
    r1 = pd.read_csv(os.path.join(IC1, 'livedead_raw_counts.csv'))
    r2_all = pd.read_csv(os.path.join(IC2, 'livedead_raw_counts.csv'))
    common.validate_raw_counts_table(r1, expected_rows=16, minpx=MINPX)
    common.validate_raw_counts_table(r2_all, expected_rows=18, minpx=MINPX)
    _key = r2_all.apply(lambda r: (str(r['time']).strip(), int(r['field'])) in excl, axis=1)
    r2_ex = r2_all[_key].copy()
    r2 = r2_all[~_key].copy()
    q1 = pd.read_csv(os.path.join(IC1, 'acquisition_qc.csv'))
    q2 = pd.read_csv(os.path.join(IC2, 'acquisition_qc.csv'))
    ov = pd.read_csv(os.path.join(DS, 'fumehood20_channel_overlap.csv'))
    sens = pd.read_csv(os.path.join(DS, 'fumehood20_sensitivity_20261221.csv'))
    aud1 = pd.read_csv(os.path.join(DS, 'fumehood20_component_audit_repeat1.csv'))
    aud2 = pd.read_csv(os.path.join(DS, 'fumehood20_component_audit_repeat2.csv'))
    st = pd.read_csv(os.path.join(DS, 'fumehood20_streak_sensitivity.csv'))
    stex = pd.read_csv(os.path.join(DS, 'fumehood20_streak_sensitivity_example_r1_7h_field6.csv'))
    ver = check_verification(os.path.join(IC2, 'verify_region_counts_cv2.csv'), r2_all,
                             minpx=MINPX, expected_rows=36)
    ver1 = common.check_verification(os.path.join(IC1, 'verify_region_counts_cv2.csv'), r1,
                                     minpx=MINPX, expected_rows=32)
    op = pd.read_csv(os.path.join(MIRROR1, 'fumehood20_channel_overlap_pairs.csv'))
    ANN = common.load_big_region_annotations()
    BIGSUM = pd.read_csv(os.path.join(DS, 'fumehood20_big_region_summary_20261221.csv'))
    AM_SAME = pd.read_csv(os.path.join(DS, 'fumehood20_vision_audit_metrics_20261221_sol_same_rubric.csv')).iloc[0]
    AM_STRICT = pd.read_csv(os.path.join(DS, 'fumehood20_vision_audit_metrics_20261221_sol_strict_rubric.csv')).iloc[0]

    def c(df, t):
        return df[df.time == t].iloc[0]

    def wp(scope, pair, col):
        row = w[(w.scope == scope) & (w.pair == pair)].iloc[0]
        return float(row[col])

    def sg(rep, time, parameter):
        return sens[(sens.repeat == rep) & (sens.time == time) & (sens.parameter == parameter)]

    def total_cell(rep, time, parameter, level):
        s = sg(rep, time, parameter)
        r = s[s.level == level].iloc[0]
        return f"{int(r.total_sum):,} ({r.pooled_red_pct:.1f} %)"

    L = []
    A = L.append
    A('# 316L polished control — LIVE/DEAD, fume-hood 20 min staining')
    A('')
    A('## Repeat 2 recount and comparison with repeat 1, 21 December 2026')
    A('')
    A('Repeat 2 was acquired on 21 December 2026: 36 TIFF images, 18 fields (3 h: 5 fields, 5 h: 6, 7 h: 7). '
      'Counting rule (same as repeat 1, minimum particle size 20 px from 2026-12-21): dual-channel '
      'threshold = channel histogram mode + 40 grey levels, 8-connected regions; a 20–500 px '
      'region counts once; a region >500 px is classified by frozen DeepSeek Flash vision consensus '
      '(3 independent calls; Option 1 resolved-only: majority A/F-resolved regions contribute the median '
      'resolved_count of supporting votes; dense_aggregate / artifact / uncertain contribute 0). '
      'Species and strain are not recorded in the file names; cells are rod-shaped '
      'and are reported as bacterial fluorescent objects without species confirmation. One coupon per time '
      'point per repeat. Two repeat-2 fields are excluded from the main analysis (3 h field 3, 5 h field 6; '
      '§7): the tables below use 4, 5 and 7 fields at 3, 5 and 7 h.')
    A('')
    A('**Terminology.** Counts are site-level fluorescence detections, not verified single cells. "Green" '
      '(elsewhere called "live") = SYTO 9 channel object count; "red" ("dead") = PI channel object count — '
      'operational proxies only. Density is detections cm⁻². The green and red channels are counted '
      'independently and can contain the same fluorescent structure (§4).')
    A('')
    A('---')
    A('')
    A('## 1. Repeat 2 count result (selected fields: 3 h 4, 5 h 5, 7 h 7)')
    A('')
    A('| Time point | Fields | Green detections / field (live proxy) | Red detections / field (dead proxy) | Total / field | Total density (×10⁶ detections cm⁻²) | Red fraction, pooled (%) | Green fraction, pooled (%) | Red fraction, field mean ± SD (pp) |')
    A('|---|---|---|---|---|---|---|---|---|')
    for t in ORDER:
        r = c(c2, t)
        A(f'| {LAB[t]} | {int(r.n_fields)} | {r.live_mean:.1f} ± {r.live_sd:.1f} | '
          f'{r.dead_mean:.1f} ± {r.dead_sd:.1f} | {r.total_mean:.1f} ± {r.total_sd:.1f} | '
          f'{r.total_density / 1e6:.3f} ± {r.total_density_sd / 1e6:.3f} | {r.pooled_mortality:.2f} | '
          f'{r.pooled_viability:.2f} | {r.field_mort_mean:.2f} ± {r.field_mort_sd:.2f} |')
    A('')
    tot_txt = '; '.join(
        f"{LAB[t]} green {int(r2[r2.time == t].live.sum())} / red {int(r2[r2.time == t].dead.sum())} / "
        f"total {int(r2[r2.time == t].total.sum())}" for t in ORDER)
    A(f'Totals over the included fields: {tot_txt}.')
    A('')
    rng_txt = []
    for t in ORDER:
        g = r2[r2.time == t]
        rng_txt.append(f"{LAB[t]} red fraction {g.dead_fraction.min() * 100:.1f}–{g.dead_fraction.max() * 100:.1f} %, "
                       f"green {int(g.live.min())}–{int(g.live.max())}, red {int(g.dead.min())}–{int(g.dead.max())}")
    A('Per-field ranges (included fields): ' + '; '.join(rng_txt) + '.')
    A('')
    A('Legacy Find Maxima prominence sensitivity (pooled counts, prominence 30 / 40 / 50; included fields; legacy peak columns, not the primary resolved-object rule):')
    A('')
    A('| Time point | Green p30 / p40 / p50 | Red p30 / p40 / p50 |')
    A('|---|---|---|')
    for t in ORDER:
        g = r2[r2.time == t]
        A(f'| {LAB[t]} | {int(g.g_hybrid_30.sum())} / {int(g.g_hybrid_40.sum())} / {int(g.g_hybrid_50.sum())} | '
          f'{int(g.r_hybrid_30.sum())} / {int(g.r_hybrid_40.sum())} / {int(g.r_hybrid_50.sum())} |')
    A('')
    A(f'OpenCV 8-connected cross-check of the {MINPX}–500 px region counts against the count table '
      '(`verify_region_counts_cv2.csv`, validated row-by-row against the raw counts): repeat 2 '
      f'{int(ver.match.sum())} / {len(ver)} channel images match; repeat 1 {int(ver1.match.sum())} / '
      f'{len(ver1)} match. The clump-split count adds the ImageJ Find Maxima peaks inside >500 px regions '
      'to these region counts, as in repeat 1.')
    A('')
    A('![Figure 1. Repeat 2, clump-split detections (excluded fields shown as grey ×, not used): green + red '
      'detection density (left) and red fraction (right). Solid bar = field mean, dots = individual fields, '
      'error bars = SD across fields, percentage above bar = pooled value.](figures/fumehood20_repeat2_clumpsplit.png)')
    A('')
    A('---')
    A('')
    A('## 2. Acquisition quality (repeat 2)')
    A('')
    A('| Time point | Exposure R1, green / red (s) | Exposure R2, green / red (s) | R2 mean grey, green / red | R2 p99.9 = 255 (g / r images) | R2 images with any pixel = 255 (g / r) | R2 max >500 px regions per image (g / r) | R2 max coverage of those regions (g / r, %) |')
    A('|---|---|---|---|---|---|---|---|')

    def rng(v):
        v = [float(x) for x in v]
        return f'{min(v):.2f}' if abs(max(v) - min(v)) < 1e-9 else f'{min(v):.2f}–{max(v):.2f}'

    for t in ORDER:
        g1, r1q = q1[(q1.time == t) & (q1.channel == 'g')], q1[(q1.time == t) & (q1.channel == 'r')]
        g2, r2q = q2[(q2.time == t) & (q2.channel == 'g')], q2[(q2.time == t) & (q2.channel == 'r')]
        A(f'| {LAB[t]} | {rng(g1.exposure_s)} / {rng(r1q.exposure_s)} | {rng(g2.exposure_s)} / {rng(r2q.exposure_s)} | '
          f'{g2.mean_gray.min():.2f}–{g2.mean_gray.max():.2f} / {r2q.mean_gray.min():.2f}–{r2q.mean_gray.max():.2f} | '
          f'{int((g2.p999 == 255).sum())}/{len(g2)} / {int((r2q.p999 == 255).sum())}/{len(r2q)} | '
          f'{int((g2.n_pix_255 > 0).sum())}/{len(g2)} / {int((r2q.n_pix_255 > 0).sum())}/{len(r2q)} | '
          f'{int(g2.n_big.max())} / {int(r2q.n_big.max())} | '
          f'{g2.big_px_frac.max() * 100:.1f} / {r2q.big_px_frac.max() * 100:.1f} |')
    A('')
    A('* Exposure in repeat 1 is the same for every field and both channels within a time point (3 h 0.2 s, '
      '5 h 3.5 s, 7 h 2.8 s). In repeat 2 exposure differs between images and between channels. The threshold '
      'is an absolute grey level (mode + 40), so the number of objects above it depends on the exposure of '
      'that image; the counts in §1 are reported as measured, without exposure correction.')
    A(f'* Saturated pixels: 99.9 percentile = 255 in {int((q2.p999 == 255).sum())} / 36 repeat-2 images '
      f'(all {int((q2[(q2.time == "5h") & (q2.channel == "g")]).shape[0])} green images at 5 h and all '
      f'{int((q2[(q2.time == "7h") & (q2.channel == "g")]).shape[0])} green images at 7 h), {int((q1.p999 == 255).sum())} / 32 in '
      f'repeat 1; at least one pixel exactly 255 occurs in {int((q2.n_pix_255 > 0).sum())} / 36 repeat-2 '
      f'images and {int((q1.n_pix_255 > 0).sum())} / 32 repeat-1 images. Pixel counts at 255 are in '
      '`acquisition_qc.csv` (`n_pix_255`, `frac_pix_255`).')
    nb_txt = [f"{int(q2[(q2.time == t) & (q2.channel == 'g')].n_big.max())} / "
              f"{int(q2[(q2.time == t) & (q2.channel == 'r')].n_big.max())}" for t in ORDER]
    cov_txt = [f"{q2[(q2.time == t) & (q2.channel == 'g')].big_px_frac.max() * 100:.1f} / "
               f"{q2[(q2.time == t) & (q2.channel == 'r')].big_px_frac.max() * 100:.1f} %" for t in ORDER]
    A('* Regions >500 px: maximum per channel image (green / red) ' + '; '.join(
        f'{LAB[t]} {v}' for t, v in zip(ORDER, nb_txt)) + '; maximum summed coverage of those regions '
      + '; '.join(f'{LAB[t]} {v}' for t, v in zip(ORDER, cov_txt)) + '. '
      f'{int((q2.big_px_frac >= 0.01).sum())} of 36 channel images reach 1 % of the frame.')
    topbig = q2[q2.big_px_frac >= 0.01].sort_values('big_px_frac', ascending=False).head(5)
    A('* Largest coverage: ' + '; '.join(
        f"{r.time} {'green' if r.channel == 'g' else 'red'} field {int(r.field)}: {int(r.n_big)} regions, "
        f"{r.big_px_frac * 100:.1f} %" for _, r in topbig.iterrows()) + '.')
    fr3 = (r2_all[r2_all.time == '3h'].sort_values('field').dead_fraction.values * 100)
    g3q = q2[(q2.time == '3h') & (q2.channel == 'g')]
    g3_rest = g3q[g3q.field.isin([2, 3, 4, 5])]
    g3_f1 = g3q[g3q.field == 1].iloc[0]
    A('* 3 h has a wide field-to-field spread in the raw data: field red fractions '
      + ', '.join(f'{x:.1f}' for x in fr3) + ' % (fields 1–5; field 3 is excluded in §7); green-channel '
      f'mean grey {g3_rest.mean_gray.min():.2f}–{g3_rest.mean_gray.max():.2f} in fields 2–5 against '
      f'{g3_f1.mean_gray:.2f} in field 1 (exposure {g3_f1.exposure_s:.1f} s).')
    A(f'* After the two exclusions, 3 h still has the widest spread (field red fraction '
      f'{c(c2, "3h").field_mort_mean:.1f} %, SD {c(c2, "3h").field_mort_sd:.1f} pp); 5 h SD '
      f'{c(c2, "5h").field_mort_sd:.1f} pp, 7 h SD {c(c2, "7h").field_mort_sd:.1f} pp.')
    # timestamps
    delays = q2[q2.pair_delay_flag][['time', 'field', 'pair_delay_s']].drop_duplicates()
    dly_txt = '; '.join(f"{r.time} field {int(r.field)}: {r.pair_delay_s:.1f} s" for _, r in delays.iterrows())
    dly5 = q2[(q2.time == '5h') & (q2.field == 2)].pair_delay_s.iloc[0]
    dmin, dsec = int(dly5 // 60), dly5 - 60 * int(dly5 // 60)
    A(f'* Paired capture timestamps (TIFF `DateTime`, recorded per image in `acquisition_qc.csv`): within-field '
      f'|green − red| delay > 60 s occurs in repeat 2 for {dly_txt or "no field"}. In particular 5 h field 2 '
      f'({dly5:.1f} s) has its green image captured {dmin} min {dsec:.0f} s after the red image. All other '
      f'repeat-2 pairs: {q2[~q2.pair_delay_flag].pair_delay_s.median():.1f} s median (range '
      f'{q2[~q2.pair_delay_flag].pair_delay_s.min():.1f}–{q2[~q2.pair_delay_flag].pair_delay_s.max():.1f} s); '
      f'repeat 1 delays are all ≤ {q1.pair_delay_s.max():.1f} s. Pairing is by filename only; no independent '
      'stage-position record is available, so 3 h field 1 and 5 h field 2 are flagged as unverified pairings. '
      'They remain in the primary analysis.')
    dif = audit_example(aud2, 'repeat 2', '5h', 'g', 4, 48)
    A('* Single focal plane per channel, no z-stack: broad round green spots and diffuse groups are present '
      f'at 5 h (e.g. 5 h field 4 green: one {int(dif.area_px):,} px region (label {int(dif.label)}, bbox '
      f'({int(dif.bbox_x0)},{int(dif.bbox_y0)})–({int(dif.bbox_x1)},{int(dif.bbox_y1)})) contributes '
      f'{int(dif.n_peaks_p40)} peaks, figure `figures/audit_repeat2_5h_g4_diffuse.png`). A single plane '
      'cannot separate surface-bound from suspended (= out-of-focus) bacteria; no "ghost" rejection has '
      'been applied. As a sensitivity check, omitting only 5 h field 2 from the included 5 h set gives '
      f'{(r2[(r2.time == "5h") & (r2.field != 2)].total.mean() * K_CM2) / 1e6:.3f} vs '
      f'{(c(c2, "5h").total_density) / 1e6:.3f} ×10⁶ detections cm⁻².')
    A('')
    A('---')
    A('')
    A('## 3. Sensitivity analysis (one factor at a time)')
    A('')
    A('All tables below use the fixed included-field sets (repeat 1: 5 / 5 / 6 fields; repeat 2: 4 / 5 / 7) '
      'and the same field IDs throughout. Each cell is total detections summed over the group, with the pooled '
      'red fraction in brackets.')
    A('')
    A('**Threshold offset** (mask threshold = image channel mode + offset; minimum area 20 px; p40 peak coordinates fixed):')
    A('')
    A('| Group | +30 | +40 (delivered) | +50 |')
    A('|---|---|---|---|')
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            A(f'| {GROUP[rep]} {LAB[t]} | ' + ' | '.join(
                total_cell(rep, t, 'threshold_offset', lv) for lv in ('+30', '+40', '+50')) + ' |')
    A('')
    A('**Minimum particle area** (threshold mode + 40; p40 peak coordinates fixed):')
    A('')
    A('| Group | 15 px | 20 px (delivered) | 25 px |')
    A('|---|---|---|---|')
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            A(f'| {GROUP[rep]} {LAB[t]} | ' + ' | '.join(
                total_cell(rep, t, 'min_area', lv) for lv in ('15px', '20px', '25px')) + ' |')
    A('')
    A('**Peak prominence (legacy Find Maxima columns)** (threshold mode + 40, minimum area 20 px):')
    A('')
    A('| Group | p30 | p40 (delivered) | p50 |')
    A('|---|---|---|---|')
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            A(f'| {GROUP[rep]} {LAB[t]} | ' + ' | '.join(
                total_cell(rep, t, 'prominence_legacy', lv) for lv in ('p30', 'p40', 'p50')) + ' |')
    A('')
    r23h = sens[(sens.repeat == 'repeat 2') & (sens.time == '3h')]
    t30 = r23h[r23h.level == '+30'].iloc[0]; t40 = r23h[r23h.level == '+40'].iloc[0]; t50 = r23h[r23h.level == '+50'].iloc[0]
    m15 = r23h[(r23h.parameter == 'min_area') & (r23h.level == '15px')].iloc[0]
    m20 = r23h[(r23h.parameter == 'min_area') & (r23h.level == '20px')].iloc[0]
    m25 = r23h[(r23h.parameter == 'min_area') & (r23h.level == '25px')].iloc[0]
    p30 = r23h[(r23h.parameter == 'prominence_legacy') & (r23h.level == 'p30')].iloc[0]
    p50 = r23h[(r23h.parameter == 'prominence_legacy') & (r23h.level == 'p50')].iloc[0]
    px_area = 46946.10 / (1392 * 1040)
    A('Checks for repeat 2, 3 h (4 included fields): threshold offsets 30 / 40 / 50 give green = '
      f'{int(t30.live_sum)} / {int(t40.live_sum)} / {int(t50.live_sum)} and red = {int(t30.dead_sum)} / '
      f'{int(t40.dead_sum)} / {int(t50.dead_sum)}; pooled red {t30.pooled_red_pct:.2f}–{t50.pooled_red_pct:.2f} % '
      f'(versus {p30.pooled_red_pct:.2f}–{p50.pooled_red_pct:.2f} % varying prominence only). Minimum area '
      f'15 / 20 / 25 px gives totals {int(m15.total_sum):,} / {int(m20.total_sum):,} / {int(m25.total_sum):,}. '
      f'The 20–500 px window corresponds to {MINPX * px_area:.3f}–{500 * px_area:.3f} µm² of thresholded signal '
      'at the stated calibration; this is a debris filter, not a validated single-cell size gate.')
    A('')
    A('**>500 px region rule comparison** (included fields; total detections and pooled red fraction):')
    A('')
    A('| Group | legacy p40 peaks | Option 1 resolved-only (primary) | Option 2 dense=legacy peaks | Option 3 resolved+dense=legacy peaks |')
    A('|---|---|---|---|---|')
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            A(f'| {GROUP[rep]} {LAB[t]} | ' + ' | '.join(
                total_cell(rep, t, 'big_region_rule', lv) for lv in ('legacy_p40', 'option1_resolved_only', 'option2_dense_legacy', 'option3_gate_legacy')) + ' |')
    A('')
    _l5 = sens[(sens.repeat == 'repeat 1') & (sens.time == '5h') & (sens.parameter == 'big_region_rule') & (sens.level == 'legacy_p40')].iloc[0]
    _o5 = sens[(sens.repeat == 'repeat 1') & (sens.time == '5h') & (sens.parameter == 'big_region_rule') & (sens.level == 'option1_resolved_only')].iloc[0]
    A(f'For repeat 1 5 h the >500 px rule change reduces the pooled total from {int(_l5.total_sum):,} (legacy p40 peaks) to {int(_o5.total_sum):,} (Option 1 resolved-only), pooled red fraction {_l5.pooled_red_pct:.1f} % -> {_o5.pooled_red_pct:.1f} %; dense-aggregate / uncertain regions are reported separately in §5.1 and contribute 0.')
    A('')
    A('* Dim signal, saturation and merging limit comparisons between images with different exposure: the '
      'threshold is absolute (mode + 40), so a dim image yields fewer above-threshold regions (e.g. 3 h '
      'green fields 2–5, mean grey 0.07–1.71), a saturated image flattens peaks and merges neighbours, and '
      'bright overlapping cells are handled by the >500 px vision rule. This sweep is a sensitivity check '
      'only and is not an exposure correction.')
    A('')
    A('---')
    A('')
    A('## 4. Green / red channel overlap diagnostic')
    A('')
    red5_ov = int(ov[(ov.repeat == 'repeat 2') & (ov.time == '5h')].n_red_small.sum())
    n5_ov = int((r2_all.time == '5h').sum())
    A('At native field coordinates (no registration), a red 20–500 px region was called overlapping if its '
      'IoU with any green 20–500 px region exceeds 0.50 (`fumehood20_channel_overlap.csv`, pair list '
      '`fumehood20_channel_overlap_pairs.csv`). **All 18 repeat-2 fields are used in this diagnostic (no field '
      f'exclusions applied)**; the repeat-2 5 h red denominator ({red5_ov} regions) includes all {n5_ov} 5 h '
      'fields, including the field excluded from the primary summaries.')
    A('')
    A('| Repeat | Time | Green 20–500 px regions | Red 20–500 px regions | Red overlapping (IoU > 0.5) | % red overlapping |')
    A('|---|---|---|---|---|---|')
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            g = ov[(ov.repeat == rep) & (ov.time == t)]
            A(f'| {rep} | {LAB[t]} | {int(g.n_green_small.sum())} | {int(g.n_red_small.sum())} | '
              f'{int(g.n_red_overlap_iou50.sum())} | {g.n_red_overlap_iou50.sum() / max(g.n_red_small.sum(), 1) * 100:.1f} |')
    A('')
    ex1 = op[(op['repeat'] == 'repeat 1') & (op['time'] == '5h') & (op['field'] == 4)
             & (op['red_label'] == 160) & (op['green_label'] == 314)]
    if len(ex1) != 1:
        raise ValueError('overlap example row missing/not unique (repeat 1 5h field 4 red 160 green 314)')
    e1 = ex1.iloc[0]
    o14 = ov[(ov['repeat'] == 'repeat 1') & (ov['time'] == '5h') & (ov['field'] == 4)].iloc[0]
    o25 = ov[(ov['repeat'] == 'repeat 2') & (ov['time'] == '5h') & (ov['field'] == 3)].iloc[0]
    A(f'Across both repeats {int(ov.n_red_overlap_iou50.sum())} of {int(ov.n_red_small.sum())} red regions '
      f'({ov.n_red_overlap_iou50.sum() / ov.n_red_small.sum() * 100:.1f} %) overlap a green region at IoU > 0.50. '
      f'Examples: repeat 1 5 h field 4 — {int(o14.n_red_overlap_iou50)} of {int(o14.n_red_small)} red regions '
      f'(red label {int(e1.red_label)}, {int(e1.area_red_px)} px; green label {int(e1.green_label)}, '
      f'{int(e1.area_green_px)} px; intersection {int(e1.intersection_px)} px, IoU {e1.iou:.3f}) = possible '
      'duplicate counts (two contributions, identity not established without registration); '
      f'repeat 2 5 h field 3 — {int(o25.n_red_overlap_iou50)} of {int(o25.n_red_small)} red regions. Figure: '
      '`figures/audit_repeat1_5h_g4_channel_overlap.png`.')
    A('')
    A('The overlap alone cannot identify a cell or determine its state: the green/red image pair comes from '
      'different filter cubes and no registration was applied. It flags that green + red counts (and the '
      'pooled red fraction) may double-count the same fluorescent structure; claims of unique cells or of '
      'measured viability would need independent registration and validation of dual-positive objects. '
      'Total is reported as green + red detections and the pooled red share as Σred / Σ(green + red); the '
      'original counts are retained.')
    A('')
    A('---')
    A('')
    A('## 5. Component audit and influence of flagged regions')
    A('')
    n_rows = len(aud1) + len(aud2)
    small_n = int((aud1.area_px <= 500).sum() + (aud2.area_px <= 500).sum())
    big_n = int((aud1.area_px > 500).sum() + (aud2.area_px > 500).sum())
    fcol = ['flag_streak', 'flag_diffuse_large', 'flag_zero_peak_large', 'flag_multipeak_small']
    A(f'The audit lists every counting-mask region ≥20 px of both repeats (repeat 1: {len(aud1)} regions, '
      f'repeat 2: {len(aud2)}; total {n_rows} = {small_n:,} regions of 20–500 px + {big_n} regions >500 px; '
      'files `fumehood20_component_audit_repeat1.csv` / `..._repeat2.csv`). Operational flags: **streak** = '
      'major axis ≥ 250 px and eccentricity ≥ 0.97; **diffuse_large** = area ≥ 5000 px and solidity < 0.60; '
      '**zero_peak_large** = >500 px with 0 saved p40 peaks; **multipeak_small** = 20–500 px with ≥2 saved '
      'p40 peaks. They are screening rules, not ground truth.')
    A('')
    A('| Flag | Repeat 1 | Repeat 2 |')
    A('|---|---|---|')
    for c_ in fcol:
        A(f'| {c_} | {int(aud1[c_].sum())} | {int(aud2[c_].sum())} |')
    A('')
    A(f'Key consequences: {int(aud1.flag_multipeak_small.sum() + aud2.flag_multipeak_small.sum())} of '
      f'{small_n:,} regions in the 20–500 px band contain multiple saved p40 peaks but count only once; '
      f'under the vision >500 px rule {int((ANN.primary_contribution == 0).sum())} of {big_n} regions >500 px '
      f'contribute zero (artifact / dense_aggregate / uncertain) and {int((ANN.primary_contribution > 0).sum())} '
      'resolved regions contribute the counted objects (see §5.1). Peak number does not establish cell number.')
    A('')
    a4 = audit_example(aud1, 'repeat 1', '7h', 'r', 6, 4)
    a70 = audit_example(aud1, 'repeat 1', '7h', 'r', 6, 70)
    a66 = audit_example(aud1, 'repeat 1', '7h', 'r', 5, 66)
    red6 = int(r1[(r1.time == '7h') & (r1.field == 6)].dead.iloc[0])
    red5 = int(r1[(r1.time == '7h') & (r1.field == 5)].dead.iloc[0])
    a116 = audit_example(aud2, 'repeat 2', '5h', 'g', 3, 116)
    a199 = audit_example(aud2, 'repeat 2', '3h', 'g', 1, 199)
    a48 = audit_example(aud2, 'repeat 2', '5h', 'g', 4, 48)
    A(f'* Repeat 1 7 h field 6 red: two long streak regions — label {int(a4.label)} ({int(a4.area_px):,} px, '
      f'{int(a4.n_peaks_p40)} peaks) and label {int(a70.label)} ({int(a70.area_px):,} px, '
      f'{int(a70.n_peaks_p40)} peaks) — contribute '
      f'{int(a4.counted_contribution) + int(a70.counted_contribution)} of the {red6} red detections in that '
      'field (`figures/audit_repeat1_7h_r6_streaks.png`).')
    A(f'* Repeat 1 7 h field 5 red: label {int(a66.label)} ({int(a66.area_px):,} px, bbox '
      f'{int(a66.bbox_x1 - a66.bbox_x0)} × {int(a66.bbox_y1 - a66.bbox_y0)} px, {int(a66.n_peaks_p40)} peaks) '
      f'contributes {int(a66.counted_contribution)} of {red5} red (`figures/audit_repeat1_7h_r5_streak.png`).')
    A(f'* Repeat 2 5 h field 3 green: label {int(a116.label)} ({int(a116.area_px)} px, '
      f'{int(a116.n_peaks_p40)} saved p40 peaks) counts once (multipeak_small); repeat 2 3 h field 1 green: '
      f'label {int(a199.label)} ({int(a199.area_px):,} px, {int(a199.n_peaks_p40)} peaks) contributes '
      f'{int(a199.counted_contribution)} (zero_peak_large). Figures: '
      '`figures/audit_repeat2_5h_g3_multipeak_small.png`, `figures/audit_repeat2_3h_g1_zero_peak_large.png`; '
      f'diffuse example `figures/audit_repeat2_5h_g4_diffuse.png` (label {int(a48.label)}, '
      f'{int(a48.area_px):,} px, {int(a48.n_peaks_p40)} peaks).')
    A('')
    A('**Influence calculation (separate from the primary result).** Withholding only the two repeat-1 7 h '
      'field-6 streak regions: field 6 red goes from '
      f'{int(stex.field_dead_primary.iloc[0])} to {int(stex.field_dead_withheld.iloc[0])}; pooled 7 h red becomes '
      f'{int(stex.group_dead_withheld.iloc[0])}/{int(stex.group_dead_withheld.iloc[0]) + int(stex.group_live.iloc[0])} '
      f'= {stex.pooled_red_withheld_pct.iloc[0]:.2f} % vs {stex.pooled_red_primary_pct.iloc[0]:.2f} % '
      '(primary). Withholding every streak-flagged region (rule above):')
    A('')
    A('| Group | Primary pooled red % | Streak-withheld pooled red % | Streak red peaks withheld |')
    A('|---|---|---|---|')
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            r = st[(st.repeat == rep) & (st.time == t)].iloc[0]
            A(f'| {GROUP[rep]} {LAB[t]} | {r.pooled_red_primary_pct:.2f} | {r.pooled_red_streak_withheld_pct:.2f} | '
              f'{int(r.streak_peaks_r)} |')
    A('')
    A('The primary counts are unchanged; the alternative is a disclosed mask choice (streak rule above) and '
      'is not used for the headline results.')
    A('')
    A('---')
    A('')
    A('### 5.1 >500 px vision reclassification summary (both repeats)')
    A('')
    A('All 719 >500 px regions (repeat 1: 463; repeat 2: 256; both channels) have frozen Flash-vision consensus annotations (3 independent calls; Option 1 resolved-only primary). Dense saturated aggregates are reported separately and are not counted as cells; artifact and uncertain regions also contribute 0.')
    A('')
    A('| Repeat | Time | Channel | >500 px n | resolved n | dense n | dense area px | dense % foreground | artifact n | uncertain n | primary contribution |')
    A('|---|---|---|---|---|---|---|---|---|---|---|')
    for rep in ('repeat 1', 'repeat 2'):
        for t in ORDER:
            for ch in ('g', 'r'):
                g = BIGSUM[(BIGSUM.repeat == rep) & (BIGSUM.scope == 'included') & (BIGSUM.time == t) & (BIGSUM.channel == ch)]
                if len(g) == 0:
                    continue
                def _one(sup):
                    x = g[g.superclass == sup]
                    return x.iloc[0] if len(x) else None
                rr, d, ar, un = _one('resolved'), _one('dense_aggregate'), _one('artifact'), _one('uncertain')
                A(f"| {GROUP[rep]} | {LAB[t]} | {ch} | {int(g.n_regions.sum())} | {int(rr.n_regions) if rr is not None else 0} | "
                  f"{int(d.n_regions) if d is not None else 0} | {int(d.area_px) if d is not None else 0} | "
                  f"{(d.area_frac_fg_pct if d is not None else 0):.2f} | {int(ar.n_regions) if ar is not None else 0} | "
                  f"{int(un.n_regions) if un is not None else 0} | {int(rr.primary_contribution) if rr is not None else 0} |")
    A('')
    A('Frozen package: `fumehood20_big_region_vision_20261221/` (annotations, responses, crops + SHA-256, manifest, audit). Independent blinded audit (140 stratified regions, GPT-6.2 Sol, same-rubric and strict-rubric calibrations): same-rubric precision {:.2f}, recall {:.2f}, MAE {:.2f}; strict-rubric precision {:.2f}, recall {:.2f}, MAE {:.2f}; agreement is limited at blurred bright blobs and no qualified human reviewer was available. Full metrics in `fumehood20_vision_audit_metrics_20261221_*.csv` and summary in `fumehood20_big_region_summary_20261221.csv`.'.format(AM_SAME['precision'], AM_SAME['recall'], AM_SAME['mae_all'], AM_STRICT['precision'], AM_STRICT['recall'], AM_STRICT['mae_all']))
    A('')
    A('---')
    A('')
    A('## 6. Repeat 1 vs repeat 2 (selected fields)')
    A('')
    A('| Time point | Total density R1 (×10⁶ detections cm⁻²) | Total density R2 | R2 − R1 (%) | Green density R1 | Green density R2 | Red density R1 | Red density R2 |')
    A('|---|---|---|---|---|---|---|---|')
    for t in ORDER:
        a, b = c(c1, t), c(c2, t)
        A(f'| {LAB[t]} | {a.total_density / 1e6:.3f} ± {a.total_density_sd / 1e6:.3f} | '
          f'{b.total_density / 1e6:.3f} ± {b.total_density_sd / 1e6:.3f} | '
          f'{(b.total_density / a.total_density - 1) * 100:.1f} | {a.live_density / 1e6:.3f} | '
          f'{b.live_density / 1e6:.3f} | {a.dead_density / 1e6:.3f} | {b.dead_density / 1e6:.3f} |')
    A('')
    A('| Time point | Pooled red fraction R1 (%) | Pooled red fraction R2 (%) | R2 − R1 (pp) | Pooled green fraction R1 (%) | Pooled green fraction R2 (%) | Field red fraction R1, mean ± SD (pp) | Field red fraction R2, mean ± SD (pp) |')
    A('|---|---|---|---|---|---|---|---|')
    for t in ORDER:
        a, b = c(c1, t), c(c2, t)
        A(f'| {LAB[t]} | {a.pooled_mortality:.2f} | {b.pooled_mortality:.2f} | '
          f'{b.pooled_mortality - a.pooled_mortality:+.1f} | {a.pooled_viability:.2f} | '
          f'{b.pooled_viability:.2f} | {a.field_mort_mean:.2f} ± {a.field_mort_sd:.2f} | '
          f'{b.field_mort_mean:.2f} ± {b.field_mort_sd:.2f} |')
    A('')
    A('Fields per time point after exclusions: repeat 1 = 5, 5, 6 (3, 5, 7 h); repeat 2 = 4, 5, 7.')
    A('')
    A('Field-level Welch p (two-sided, **unadjusted, exploratory** — all 36 p-values in this table are field '
      'comparisons, not coupon-level tests):')
    A('')
    A('| Comparison | Fields A / B | p, total | p, green | p, red | p, red fraction |')
    A('|---|---|---|---|---|---|')
    for _, r in w.iterrows():
        name = ('Repeat 1: ' + r.pair) if r.scope == 'repeat 1' else (
            ('Repeat 2: ' + r.pair) if r.scope == 'repeat 2' else r.pair.replace('repeat 1', 'R1').replace('repeat 2', 'R2'))
        A(f'| {name} | {int(r.n_a)} / {int(r.n_b)} | {r.p_total:.4f} | {r.p_live:.4f} | '
          f'{r.p_dead:.4f} | {r.p_dead_fraction:.4f} |')
    A('')
    r1p = [wp('repeat 1', p, 'p_total') for p in ('3h vs 5h', '3h vs 7h', '5h vs 7h')]
    r2p = [wp('repeat 2', p, 'p_total') for p in ('3h vs 5h', '3h vs 7h', '5h vs 7h')]
    r1d = [wp('repeat 1', p, 'p_dead_fraction') for p in ('3h vs 5h', '3h vs 7h', '5h vs 7h')]
    r1_d = ' / '.join(f'{c(c1, t).total_density / 1e6:.3f}' for t in ORDER)
    r2_d = ' / '.join(f'{c(c2, t).total_density / 1e6:.3f}' for t in ORDER)
    A(f'* Descriptive comparison within each repeat: repeat 1 total density means {r1_d} ×10⁶ '
      f'detections cm⁻² (unadjusted p = {min(r1p):.3f}–{max(r1p):.3f}); repeat 2 selected-field means '
      f'{r2_d} ×10⁶ (p = {min(r2p):.3f}–{max(r2p):.3f}). These field-level tests do not '
      'establish or exclude a time effect.')
    A(f'* Red-fraction field-level p: repeat 1 {min(r1d):.3f}–{max(r1d):.3f}; repeat 2 3 h vs 5 h '
      f'{wp("repeat 2", "3h vs 5h", "p_dead_fraction"):.4f}, 3 h vs 7 h '
      f'{wp("repeat 2", "3h vs 7h", "p_dead_fraction"):.4f}, 5 h vs 7 h '
      f'{wp("repeat 2", "5h vs 7h", "p_dead_fraction"):.4f}.')
    A('* Same time point, repeat 1 vs repeat 2 (descriptive; the table gives the unadjusted p-values): '
      'total density change 100 × (R2/R1 − 1) = ' + ', '.join(
          f'{LAB[t]} {(c(c2, t).total_density / c(c1, t).total_density - 1) * 100:+.1f} %' for t in ORDER)
      + ' (ratios R2/R1 = ' + ', '.join(
          f'{c(c2, t).total_density / c(c1, t).total_density * 100:.1f} %' for t in ORDER) + ')'
      + '; pooled red fraction difference ' + ', '.join(
          f'{LAB[t]} {c(c2, t).pooled_mortality - c(c1, t).pooled_mortality:+.1f} pp' for t in ORDER) + '.')
    A('* Both repeats have one coupon per time point; fields are sub-samples of that coupon and are not '
      'independent replicates. Repeat 2 also has image-to-image exposure change (§2).')
    A('')
    A('![Figure 2. Repeat 1 (solid bars) vs repeat 2 (hatched bars), clump-split detections; grey × = repeat-2 '
      'fields excluded from the primary selected-field bars/stats. Left: green + red detection density; right: red fraction (bar = field mean, '
      'dots = fields). Error bars = SD across fields; numbers above bars = pooled values.]'
      '(figures/fumehood20_repeat1_vs_repeat2_clumpsplit_20261221.png)')
    A('')
    A('### 6.1 Leave-one-field-out (repeat 2 selected fields)')
    A('')
    A('| Time point | Total density range (×10⁶ detections cm⁻²) if each included field is omitted in turn | Pooled red fraction range (%) |')
    A('|---|---|---|')
    for t in ORDER:
        g = r2[r2.time == t]
        dens_l, red_l = [], []
        for f in g.field:
            h = g[g.field != f]
            dens_l.append(h.total.mean() * K_CM2 / 1e6)
            red_l.append(h.dead.sum() / h.total.sum() * 100)
        A(f'| {LAB[t]} | {min(dens_l):.3f}–{max(dens_l):.3f} | {min(red_l):.2f}–{max(red_l):.2f} |')
    A('')
    A('---')
    A('')
    A('## 7. Excluded repeat-2 fields (post hoc, outcome-based)')
    A('')
    A('| Field | Green | Red | Total | Red fraction (%) | Total density (×10⁶ detections cm⁻²) | Basis |')
    A('|---|---|---|---|---|---|---|')
    for _, r in r2_ex.sort_values(['time', 'field']).iterrows():
        basis = 'highest field red fraction' if r.time == '3h' else 'highest field total density'
        A(f"| {LAB[r.time]} field {int(r.field)} | {int(r.live)} | {int(r.dead)} | {int(r.total)} | "
          f"{r.dead_fraction * 100:.1f} | {r.total * K_CM2 / 1e6:.3f} | {basis} (post hoc, outcome-based; "
          'user instruction, 21 Dec 2026) |')
    A('')
    A('The two exclusions were decided after inspecting the repeat-2 fields (the highest field red fraction '
      'and the highest field total density). They are **post hoc and outcome-based**, not a QC-based rule; '
      'the registry (`fumehood20_repeat2_exclusions_20261221.csv`) keeps the original 3 px decision record '
      'and the current 20 px details. Excluded fields appear as grey × in the figures and are not used in the '
      'primary selected-field bars, means, SDs or tests; the raw count table keeps all 18 fields. All checks '
      'that include them — the all-field table below, the restored-field test and the §4 overlap table — are '
      'labelled explicitly as all-field.')
    A('')
    A('**All-field vs selected-field result (repeat 2):**')
    A('')
    A('| Time point | Population | Fields | Total density (×10⁶ detections cm⁻²) | Pooled red fraction (%) |')
    A('|---|---|---|---|---|')
    for t in ORDER:
        a_all, b_sel = c(c2_all, t), c(c2, t)
        A(f'| {LAB[t]} | all fields | {int(a_all.n_fields)} | {a_all.total_density / 1e6:.3f} ± '
          f'{a_all.total_density_sd / 1e6:.3f} | {a_all.pooled_mortality:.2f} |')
        A(f'| {LAB[t]} | selected | {int(b_sel.n_fields)} | {b_sel.total_density / 1e6:.3f} ± '
          f'{b_sel.total_density_sd / 1e6:.3f} | {b_sel.pooled_mortality:.2f} |')
    A('')
    p_all5 = float(stats.ttest_ind(r1[r1.time == '5h'].dead, r2_all[r2_all.time == '5h'].dead, equal_var=False).pvalue)
    p_sel5 = float(stats.ttest_ind(r1[r1.time == '5h'].dead, r2[r2.time == '5h'].dead, equal_var=False).pvalue)
    A(f'At 5 h, all six fields give {c(c2_all, "5h").total_density / 1e6:.3f} ×10⁶ detections cm⁻² and '
      f'{c(c2_all, "5h").pooled_mortality:.2f} % pooled red fraction; the selected five give '
      f'{c(c2, "5h").total_density / 1e6:.3f} and {c(c2, "5h").pooled_mortality:.2f} %. Restoring 5 h field 6 '
      f'changes the unadjusted repeat-1 vs repeat-2 red-count Welch p value from {p_sel5:.4f} (selected) to '
      f'{p_all5:.4f} (all six).')
    A('')
    A('---')
    A('')
    A('## 8. Notation')
    A('')
    A('| Term | Meaning |')
    A('|---|---|')
    A('| Density | Count per field × 1 × 10⁸ / 46 946.10 detections cm⁻² (×40 field 46 946.10 µm²) |')
    A(f'| resolved-object count | {MINPX}–500 px regions count once + Flash-vision-resolved objects in regions >500 px (Option 1; 3-call consensus median); dense_aggregate / artifact / uncertain = 0; legacy Find Maxima p40 and Options 2/3 are sensitivity columns |')
    A('| Green detections ("live" proxy) | SYTO 9-channel counted objects — an operational fluorescence proxy, not a verified viable cell |')
    A('| Red detections ("dead" proxy) | PI-channel counted objects — an operational fluorescence proxy, not a verified non-viable cell |')
    A('| Red fraction, pooled | Σred / Σ(green + red) × 100 over the included fields of the time point |')
    A('| Red fraction, field mean ± SD | Mean ± SD of the per-field red fractions (pp = percentage points) |')
    A('| Welch p | Two-sided Welch t-test between groups of fields; unadjusted and exploratory; fields are sub-samples |')
    A('')
    A('## 9. Limits of this analysis')
    A('')
    A('* One coupon per time point per repeat; fields are sub-samples, not independent replicates; no coupon-level replication.')
    A('* Two repeat-2 fields were excluded post hoc because they were the outcome extremes (§7); all-field results are shown alongside.')
    A('* Repeat 2 exposure varies between images and channels; threshold is an absolute grey level; saturation (any pixel = 255 in 35/36 images) and dim fields limit cross-exposure comparisons.')
    A('* Green and red channels are counted independently without registration; overlap suggests possible double counts (§4).')
    A('* The >500 px rule counts only Flash-vision-resolved bacterial-like objects (Option 1); dense aggregates and artifacts contribute 0 and are reported separately (§5); blurred bright blobs are ambiguous to vision classification, independent audit is reported in §5; single-plane images cannot exclude out-of-focus/suspended bacteria (§2).')
    A('* Species and strain are not recorded in the file names and are not confirmed from the images; objects are reported as bacterial fluorescent detections.')
    A('* All Welch p-values are unadjusted, exploratory field-level comparisons; no evidence of effect or equivalence at coupon level is claimed.')
    A('')
    A('---')
    A('')
    A('## Files and build commands')
    A('')
    A('All scripts are in `E:\\LabToolbox\\scripts\\`. Build order and arguments (Python '
      '`C:\\Users\\PC\\miniconda3\\python.exe`, env `PYTHONPATH` unset):')
    A('')
    A('```')
    A('recount_fumehood20_clumpsplit.py --repdir <DS>/repeat 1 --out <DS>/imagej_counts_clumpsplit '
      '--mirror E:/LabToolbox/output/fumehood20_20261218_clumpsplit --minpx 20')
    A('recount_fumehood20_clumpsplit.py --repdir <DS>/repeat 2 --out <DS>/imagej_counts_clumpsplit_repeat2 '
      '--mirror E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2 --minpx 20')
    A('fumehood20_qc_table.py --repdir <DS>/repeat 1 --ic-dir <DS>/imagej_counts_clumpsplit --mirror ...')
    A('fumehood20_qc_table.py --repdir <DS>/repeat 2 --ic-dir <DS>/imagej_counts_clumpsplit_repeat2 --mirror ...')
    A('fumehood20_channel_overlap.py ; fumehood20_sensitivity.py ; fumehood20_component_audit.py')
    A('fumehood20_repeat2_compare.py')
    A('plot_fumehood20.py --ic-dir <DS>/imagej_counts_clumpsplit --suffix _clumpsplit --minpx 20 '
      '--method clumpsplit --rep-label "repeat 1" --date-label "18 Dec 2026" --out-prefix fumehood20_repeat1')
    A('plot_fumehood20.py --ic-dir <DS>/imagej_counts_clumpsplit_repeat2 --suffix _clumpsplit --minpx 20 '
      '--method clumpsplit --rep-label "repeat 2" --date-label "21 Dec 2026" --out-prefix fumehood20_repeat2 '
      '--exclusions <DS>/fumehood20_repeat2_exclusions_20261221.csv')
    A('build_fumehood20_report.py --ic-dir <DS>/imagej_counts_clumpsplit --suffix _clumpsplit --minpx 20 '
      '--method clumpsplit --mirror E:/LabToolbox/output/fumehood20_20261218_clumpsplit')
    A('build_fumehood20_repeat2_report.py')
    A('make_fumehood20_repeat2_qc_pdf.py')
    A('```')
    A('')
    A('CSV files produced for the audit: `fumehood20_channel_overlap.csv` (+ `_pairs.csv` in mirror), '
      '`fumehood20_sensitivity_20261221.csv`, `fumehood20_component_audit_repeat1.csv`, '
      '`fumehood20_component_audit_repeat2.csv`, `fumehood20_streak_sensitivity.csv`, '
      '`fumehood20_streak_sensitivity_example_r1_7h_field6.csv`, '
      '`fumehood20_condition_summary_clumpsplit_repeat2_allfields.csv`.')
    A('')
    md = '\n'.join(L) + '\n'
    md_path = os.path.join(DS, STEM + '.md')
    with io.open(md_path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(md)
    docx_path = os.path.join(DS, STEM + '.docx')
    md_to_docx(md_path, docx_path, title=None)
    pdf_path = os.path.join(DS, STEM + '.pdf')
    ok = to_pdf(docx_path, pdf_path)
    print('wrote', md_path, '| pdf ok:', ok)

    os.makedirs(PERSONAL, exist_ok=True)
    for p in (md_path, docx_path, pdf_path, EXCL_PATH,
              os.path.join(FIG, 'fumehood20_repeat2_clumpsplit.png'),
              os.path.join(FIG, 'fumehood20_repeat1_vs_repeat2_clumpsplit_20261221.png'),
              os.path.join(IC2, 'livedead_raw_counts.csv'),
              os.path.join(IC2, 'livedead_summary.csv'),
              os.path.join(IC2, 'acquisition_qc.csv'),
              os.path.join(IC2, 'verify_region_counts_cv2.csv'),
              os.path.join(DS, 'fumehood20_condition_summary_clumpsplit_repeat2.csv'),
              os.path.join(DS, 'fumehood20_condition_summary_clumpsplit_repeat2_allfields.csv'),
              os.path.join(DS, 'fumehood20_repeat1_vs_repeat2_comparison.csv'),
              os.path.join(DS, 'fumehood20_repeat1_vs_repeat2_welch.csv'),
              os.path.join(DS, 'fumehood20_channel_overlap.csv'),
              os.path.join(DS, 'fumehood20_sensitivity_20261221.csv'),
              os.path.join(DS, 'fumehood20_component_audit_repeat1.csv'),
              os.path.join(DS, 'fumehood20_component_audit_repeat2.csv'),
              os.path.join(DS, 'fumehood20_streak_sensitivity.csv'),
              os.path.join(DS, 'fumehood20_streak_sensitivity_example_r1_7h_field6.csv')):
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(PERSONAL, os.path.basename(p)))
        else:
            print('!! missing', p)
    for src in (md_path, docx_path, pdf_path, EXCL_PATH,
                os.path.join(DS, 'fumehood20_channel_overlap.csv'),
                os.path.join(DS, 'fumehood20_sensitivity_20261221.csv'),
                os.path.join(DS, 'fumehood20_component_audit_repeat1.csv'),
                os.path.join(DS, 'fumehood20_component_audit_repeat2.csv'),
                os.path.join(DS, 'fumehood20_streak_sensitivity.csv'),
                os.path.join(DS, 'fumehood20_condition_summary_clumpsplit_repeat2_allfields.csv')):
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(MIRROR2, os.path.basename(src)))
    print('copied to', PERSONAL)


if __name__ == '__main__':
    main()
