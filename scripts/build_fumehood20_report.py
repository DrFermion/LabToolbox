# -*- coding: utf-8 -*-
"""build_fumehood20_report.py — LIVE-DEAD_316L-control-fumehood-20min_20261218 (316L 对照, repeat 1) 报告 (md -> docx -> pdf)

读取 imagej_counts*/livedead_raw_counts.csv + acquisition_qc.csv, 生成:
  <dataset>/fumehood20_report_20261218{sfx}.md / .docx / .pdf
  <dataset>/fumehood20_condition_summary{sfx}.csv
  <dataset>/fumehood20_timepair_comparison{sfx}.csv
  Ruinong_Pan_Personal/LIVE-DEAD_fumehood20_repeat1_20261218/ (docx/pdf/图/csv/README)
  mirror (E:/LabToolbox/output/fumehood20_20261218{_minN}/)
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/build_fumehood20_report.py --ic-dir <DS>/imagej_counts_clumpsplit --suffix _clumpsplit --minpx 20 --method clumpsplit --mirror E:/LabToolbox/output/fumehood20_20261218_clumpsplit
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from md_to_docx import md_to_docx
from fumehood20_common import check_verification, validate_raw_counts_table, load_big_region_annotations, BIG_VISION_PKG  # noqa: E402

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
OUT = os.path.join(DS, 'imagej_counts')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_repeat1_20261218')
STAMP = '20261218'
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
K_CM2 = 1e8 / 46946.10


def fmt_ms(m, s, nd=1):
    return f'{m:.{nd}f} ± {s:.{nd}f}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ic-dir', default=OUT)
    ap.add_argument('--suffix', default='')
    ap.add_argument('--mirror', default=MIRROR)
    ap.add_argument('--personal', default=PERSONAL)
    ap.add_argument('--minpx', type=int, default=20)
    ap.add_argument('--method', default='clumpsplit', choices=['components', 'clumpsplit'])
    a = ap.parse_args()
    clump = (a.method == 'clumpsplit')
    ic_dir, sfx, mirror, personal, minpx = a.ic_dir, a.suffix, a.mirror, a.personal, a.minpx
    minpx_txt = f'{minpx}–500 px'

    df = pd.read_csv(os.path.join(ic_dir, 'livedead_raw_counts.csv'))
    validate_raw_counts_table(df, expected_rows=16, minpx=minpx)
    qc = pd.read_csv(os.path.join(ic_dir, 'acquisition_qc.csv'))
    VER = check_verification(os.path.join(ic_dir, 'verify_region_counts_cv2.csv'), df,
                             minpx=minpx, expected_rows=32)
    n_ver, n_ver_ok = len(VER), int(VER['match'].sum())
    OV = pd.read_csv(os.path.join(DS, 'fumehood20_channel_overlap.csv'))
    SENS = pd.read_csv(os.path.join(DS, 'fumehood20_sensitivity_20261221.csv'))
    AUD = pd.read_csv(os.path.join(DS, 'fumehood20_component_audit_repeat1.csv'))
    STK = pd.read_csv(os.path.join(DS, 'fumehood20_streak_sensitivity.csv'))
    STX = pd.read_csv(os.path.join(DS, 'fumehood20_streak_sensitivity_example_r1_7h_field6.csv'))
    OP = pd.read_csv(os.path.join(DS, 'fumehood20_channel_overlap_pairs.csv'))
    ANN = load_big_region_annotations()
    BIGSUM = pd.read_csv(os.path.join(DS, 'fumehood20_big_region_summary_20261221.csv'))
    AM_SAME = pd.read_csv(os.path.join(DS, 'fumehood20_vision_audit_metrics_20261221_sol_same_rubric.csv')).iloc[0]
    AM_STRICT = pd.read_csv(os.path.join(DS, 'fumehood20_vision_audit_metrics_20261221_sol_strict_rubric.csv')).iloc[0]
    PX_AREA = 46946.10 / (1392 * 1040)

    # ---------------- derived tables
    rows = []
    for t in ORDER:
        g = df[df.time == t]
        rows.append(dict(
            time=t, label=LAB[t], time_h=g.time_h.iloc[0], n_fields=len(g),
            min_particle_px=minpx, population='repeat 1: all fields (no exclusions applied)',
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
    cond = pd.DataFrame(rows)
    cond.to_csv(os.path.join(DS, f'fumehood20_condition_summary{sfx}.csv'), index=False,
                encoding='utf-8-sig')

    pr = []
    for x, y in (('3h', '5h'), ('5h', '7h'), ('3h', '7h')):
        A, B = df[df.time == x], df[df.time == y]
        pt = stats.ttest_ind(B.total, A.total, equal_var=False)
        pd_ = stats.ttest_ind(B.dead_fraction, A.dead_fraction, equal_var=False)
        ca = cond[cond.time == x].iloc[0]
        cb = cond[cond.time == y].iloc[0]
        pr.append(dict(pair=f'{LAB[x]} vs {LAB[y]}', fields_a=len(A), fields_b=len(B),
                       dens_a=ca.total_density, dens_sd_a=ca.total_density_sd,
                       dens_b=cb.total_density, dens_sd_b=cb.total_density_sd,
                       p_total=float(pt.pvalue),
                       mort_a=ca.pooled_mortality, mort_b=cb.pooled_mortality,
                       p_mort=float(pd_.pvalue)))
    pair = pd.DataFrame(pr)
    pair.to_csv(os.path.join(DS, f'fumehood20_timepair_comparison{sfx}.csv'), index=False,
                encoding='utf-8-sig')

    # ---------------- QC helpers
    def qline(t):
        g = qc[(qc.time == t) & (qc.channel == 'g')]
        r = qc[(qc.time == t) & (qc.channel == 'r')]
        return dict(
            g_ex='/'.join(f'{v:g}' for v in sorted(set(round(v, 3) for v in g.exposure_s))),
            r_ex='/'.join(f'{v:g}' for v in sorted(set(round(v, 3) for v in r.exposure_s))),
            g_mn=g.mean_gray.min(), g_mx=g.mean_gray.max(),
            r_mn=r.mean_gray.min(), r_mx=r.mean_gray.max(),
            g_big=int(g.n_big.max()), r_big=int(r.n_big.max()),
            g_bigf=g.big_px_frac.max() * 100, r_bigf=r.big_px_frac.max() * 100,
            g_p255=int((g.p999 == 255).sum()), r_p255=int((r.p999 == 255).sum()),
            g_255=int((g.n_pix_255 > 0).sum()), r_255=int((r.n_pix_255 > 0).sum()))
    Q = {t: qline(t) for t in ORDER}

    big = qc[qc.big_px_frac >= 0.01].sort_values('big_px_frac', ascending=False)
    big_txt = (f'{len(big)} images; sorted by coverage: ' + '; '.join(
        f"{r['time']} {r['channel']} field {int(r['field'])}: {int(r['n_big'])} regions, "
        f"{r['big_px_frac'] * 100:.2f} % of the frame"
        for _, r in big.iterrows()))

    c3, c5, c7 = [cond[cond.time == t].iloc[0] for t in ORDER]
    p = {r.pair: r for _, r in pair.iterrows()}
    n_min = int(df[['live', 'dead']].min().min())

    # 5 h spread: the field with the highest and lowest dead fraction
    g5 = df[df.time == '5h']
    f_hi = g5.loc[g5.dead_fraction.idxmax()]
    f_lo = g5.loc[g5.dead_fraction.idxmin()]
    spread_3 = abs(c3.field_mort_mean - c3.pooled_mortality)
    spread_7 = abs(c7.field_mort_mean - c7.pooled_mortality)

    # ---------------- markdown
    L = []
    A = L.append
    A('# 316L polished control — LIVE/DEAD, fume-hood 20 min staining')
    A('')
    A('## Repeat 1 data report, 18 December 2026' + (' — resolved-object counts (20 px small + vision >500 px)' if clump else ''))
    A('')
    A('One run: 32 TIFF images covering 16 fields (3 h: 5 fields, 5 h: 5 fields, 7 h: 6 fields).')
    A('')
    A('---')
    A('')
    A('## 0. Scope')
    A('')
    A('LIVE/DEAD images of the 316L polished (untextured) control coupon only: no LIPSS and '
      'no nanopillar coupons. One staining procedure was used: after the saline rinse, the working '
      'stain was added directly to the coupon, the coupon was kept in the fume hood for 20 min and '
      'then imaged directly under the microscope. There is no air-dried comparison in this dataset.')
    A('')
    A('The images are grouped by contact time, 3 h, 5 h and 7 h. At each time point the green channel '
      '(`g1.tif`, `g2.tif`, …) and the red channel (`r1.tif`, `r2.tif`, …) of a field carry the same '
      'field number. Field numbers run 1–5 at 3 h and 5 h, and 1–6 at 7 h. This report covers repeat 1, '
      'a single run.')
    A('')
    A('Species and strain are not written in the file names and are not confirmed from the images. '
      'The cells in the images are rod-shaped (length-to-width about 2–3, single rods, no grape-like '
      'clusters), i.e. bacillary; *S. aureus* cocci would appear round. Morphology does not identify '
      'species or strain. An earlier note attributed this set to *E. coli* F1693 from the bench record; '
      'that attribution is not documented in this dataset and is marked unverified. The counts below '
      'are labelled as bacterial fluorescent objects.')
    A('')
    A('**Terminology.** Counts are site-level fluorescence detections, not verified single cells. '
      '\"Live\" = green-channel SYTO 9 detections and \"dead\" = red-channel PI detections are '
      'operational proxies; density is detections cm⁻². The two channels are counted independently '
      'without registration and can contain the same fluorescent structure.')
    A('')
    A('---')
    A('')
    A('## 1. Notation')
    A('')
    A('| Term | Unit | Definition | How it is obtained |')
    A('|---|---|---|---|')
    A('| Field | — | One ×40 microscope field of view | One green + one red image with the same field number |')
    if clump:
        A('| Green detections / field ("live" proxy) | objects | SYTO 9-channel counted objects (operational proxy; not verified viable cells), resolved-object rule | ImageJ: regions of ' + minpx_txt + ' counted once; regions >500 px reviewed by Flash-vision consensus: consensus super-class resolved (A/F) contributes the median resolved_count of supporting votes; dense_aggregate / artifact / uncertain contribute 0 |')
        A('| Red detections / field ("dead" proxy) | objects | PI-channel counted objects (operational proxy; not verified non-viable cells), resolved-object rule | Same rule on the red channel |')
    else:
        A('| Green detections / field ("live" proxy) | objects | SYTO 9-channel counted objects (operational proxy) | ImageJ particle count, ' + minpx_txt + ' |')
        A('| Red detections / field ("dead" proxy) | objects | PI-channel counted objects (operational proxy) | ImageJ particle count, ' + minpx_txt + ' |')
    A('| Total / field | objects | Green + red detections in the same field (may double-count overlapping structures, see §7) | Sum of the two counts |')
    A('| Density | detections cm⁻² | Detections per unit area | Count per field × 1 × 10⁸ / 46 946.10 µm² |')
    A('| Red fraction, pooled ("mortality" proxy) | % | Red share of all counted detections at a time point | Sum(red) / Sum(green + red) × 100 over the fields |')
    A('| Red fraction, field mean ± SD | percentage points (pp) | Per-field red fraction, averaged over fields | Mean and sample SD of red / total × 100 per field |')
    A('| Green fraction, pooled ("viability" proxy) | % | Green share of all counted detections at a time point | Sum(green) / Sum(total) × 100 over the fields |')
    A('| Exposure | s | Camera integration time per channel | Read from the TIFF ImageDescription |')
    A('| Mean grey | grey level (0–255) | Mean pixel value of the counting channel | Raw 8-bit channel before thresholding |')
    A('| Objects >500 px | — | Connected regions above the upper particle-size limit | 8-connected regions of pixels at or above mode + 40 grey levels |')
    A('| Welch p | — | p-value of a two-sided Welch t-test between two groups of fields | scipy.stats.ttest_ind, equal_var=False |')
    A('')
    A('---')
    A('')
    A('## 2. Data inventory')
    A('')
    A('| Time point | Contact time (h) | TIFF | Fields |')
    A('|---|---|---|---|')
    for t in ORDER:
        g = df[df.time == t]
        A(f'| {LAB[t]} | {g.time_h.iloc[0]:g} | {2 * len(g)} | {len(g)} |')
    A(f'| **total** | | **{2 * len(df)}** | **{len(df)}** |')
    A('')
    A('All images are 1040 × 1392 px RGB TIFF written by Image-Pro Plus, binning 1 × 1, gain 1.0, '
      'stored as one folder per time point. Per-field counts are listed in Appendix A.')
    A('')
    A('---')
    A('')
    A('## 3. Counting method')
    A('')
    if clump:
        A('* **Engine:** ImageJ 1.54 headless for the peak coordinates (`livedead_maxima_coords.ijm`, '
          '`Find Maxima` on the unmasked channel, coordinates assigned to the region that contains them); '
          'region labelling 8-connected in SciPy (`ndimage.label`, cross-checked against OpenCV and the '
          'ImageJ particle count of `count_livedead.ijm`).')
        A('* **Channels:** by the channel letter of the file (`g` green, `r` red); the green and red '
          'channels of a field are read separately from the RGB image.')
        A('* **Threshold:** background = histogram mode of the counting channel, threshold = mode + 40 '
          'grey levels; 8-connected regions of pixels at or above the threshold.')
        A(f'* **Regions of {minpx_txt}:** each 8-connected region of {minpx_txt} is one object (the same '
          'count as `Analyze Particles`, size ' + minpx_txt + ', circularity 0.00–1.00).')
        A('* **Regions larger than 500 px (vision-assisted resolved-object rule, Option 1):** every region >500 px in both channels and both repeats (719 = 463 repeat 1 + 256 repeat 2) was rendered as an isolated-mask crop and classified by the DeepSeek Flash vision API (3 independent calls, temperature 0, thinking disabled, fixed prompt). Deterministic super-class consensus: majority votes in {A resolved bacteria, F mixed} = resolved; majority in {E dense saturated aggregate} = dense_aggregate; majority in {B out-of-focus ring, C diffuse haze, D streak} = artifact; otherwise uncertain. For resolved regions the contribution is the median resolved_count of the supporting A/F votes (rounded half up); dense_aggregate, artifact and uncertain regions contribute 0. A region counted once as 20–500 px is unchanged. Frozen crops, raw replies, hashes and the annotation table are in `fumehood20_big_region_vision_20261221/` (manifest in that folder); legacy Find Maxima p30/p40/p50 peak columns are kept as diagnostic/sensitivity columns.')
        A('* **Audit of the >500 px rule:** the annotation table has 719 unique rows (all >500 px components); component label set, component area and p40 peak count are validated against the saved peaks/masks by the recount script. An independent blinded audit of 140 stratified regions (all rare F, mixed/uncertain classes, both repeats, all time points and channels) was done with GPT-6.2 Sol; two rubric calibrations bracket the endpoint (same-rubric: precision {:.2f}, recall {:.2f}, count MAE {:.2f}; strict-rubric: precision {:.2f}, recall {:.2f}, count MAE {:.2f}); disagreement concentrates at blurred bright blobs. No qualified human reviewer was available; this remains a limitation.'.format(AM_SAME['precision'], AM_SAME['recall'], AM_SAME['mae_all'], AM_STRICT['precision'], AM_STRICT['recall'], AM_STRICT['mae_all'])),
        A('* **Field area:** 46 946.10 µm² at ×40; density = count / field × 1 × 10⁸ / 46 946.10 detections cm⁻².')
        A('* **Fractions** (operational proxies): red fraction = red / (green + red) × 100; green fraction '
          '= green / (green + red) × 100. Both a pooled value (detection counts summed over the fields of a '
          'time point) and the mean of the per-field values with its SD are given.')
        A('* **Replication:** one coupon per time point. The fields are sub-samples of the same coupon and '
          'are not independent replicates. The p-values quoted in §6 are field-level Welch t-tests on '
          'per-field red fractions (red proxy) (not on the pooled percentages); they are exploratory and are not a '
          'test at coupon level.')
        A(f'* **Independent recount check:** the threshold (mode + 40) with 8-connected labelling in OpenCV '
          f'reproduces the {minpx_txt} region count for {n_ver_ok}/{n_ver} channel images '
          '(`verify_region_counts_cv2.csv`, validated against the raw count table).')
    else:
        A('* **Engine:** ImageJ 1.54 headless, macro `count_livedead.ijm`.')
        A('* **Channels:** by the channel letter of the file (`g` green, `r` red); the fallback to the '
          'brightest channel when the named channel is dark was not triggered by any image.')
        A('* **Threshold:** background = histogram mode of the counting channel (0 in every image of this '
          'set), threshold = mode + 40 grey levels; `Convert to Mask`.')
        A(f'* **Particles:** `Analyze Particles`, size **{minpx_txt}**, circularity **0.00–1.00** '
          '(no shape restriction), no other shape filter.')
        A('* **Field area:** 46 946.10 µm² at ×40; density = count / field × 1 × 10⁸ / 46 946.10 detections cm⁻².')
        A('* **Fractions** (operational proxies): red fraction = red / (green + red) × 100; green fraction '
          '= green / (green + red) × 100. Both a pooled value (detection counts summed over the fields of a '
          'time point) and the mean of the per-field values with its SD are given.')
        A('* **Replication:** one coupon per time point. The fields are sub-samples of the same coupon and '
          'are not independent replicates. The p-values quoted in §6 are field-level Welch t-tests on '
          'per-field red fractions (red proxy) (not on the pooled percentages); they are exploratory and are not a '
          'test at coupon level.')
        A('* **Independent recount check:** the same threshold (mode + 40) and the same ' + minpx_txt +
          ' size window applied with 8-connected component labelling in OpenCV reproduce the ImageJ count '
          f'for {n_ver_ok}/{n_ver} channel images exactly (`verify_region_counts_cv2.csv`).')
    A('')
    A('---')
    A('')
    A('## 4. Acquisition quality')
    A('')
    A('Exposure is stored per image and per channel in the TIFF description. Within a time point it '
      'is the same for all fields and both channels; the three time points were acquired at different '
      'exposures.')
    A('')
    A('| Time point | Green exposure (s) | Red exposure (s) | Mean grey, green | Mean grey, red | Images p99.9 = 255 (g / r) | Images with any pixel = 255 (g / r) | Max >500 px regions per image (green / red) | Max summed coverage of those regions per image (green / red, % of frame) |')
    A('|---|---|---|---|---|---|---|---|---|')
    for t in ORDER:
        q = Q[t]
        ng = int((qc[(qc.time == t) & (qc.channel == 'g')]).shape[0])
        nr = int((qc[(qc.time == t) & (qc.channel == 'r')]).shape[0])
        A(f"| {LAB[t]} | {q['g_ex']} | {q['r_ex']} | {q['g_mn']:.2f}–{q['g_mx']:.2f} | "
          f"{q['r_mn']:.2f}–{q['r_mx']:.2f} | {q['g_p255']}/{ng} / {q['r_p255']}/{nr} | "
          f"{q['g_255']}/{ng} / {q['r_255']}/{nr} | {q['g_big']} / {q['r_big']} | "
          f"{q['g_bigf']:.1f} / {q['r_bigf']:.1f} |")
    A('')
    A('Points that affect how the numbers are read:')
    A('')
    A('* **Exposure differs between time points.** 3 h was imaged at 0.2 s, 5 h at 3.5 s and 7 h at '
      '2.8 s, the same for green and red within a time point (17.5× between 3 h and 5 h). Because the '
      'threshold is an absolute grey level (mode + 40), a longer exposure enlarges detected objects and '
      'can add dim objects; the time points are therefore not acquired under a common exposure setting.')
    A(f'* **Brightness within a time point.** Mean grey of the green images: '
      f'{Q["3h"]["g_mn"]:.2f}–{Q["3h"]["g_mx"]:.2f} at 3 h, {Q["5h"]["g_mn"]:.2f}–{Q["5h"]["g_mx"]:.2f} '
      f'at 5 h, {Q["7h"]["g_mn"]:.2f}–{Q["7h"]["g_mx"]:.2f} at 7 h; red: '
      f'{Q["3h"]["r_mn"]:.2f}–{Q["3h"]["r_mx"]:.2f}, {Q["5h"]["r_mn"]:.2f}–{Q["5h"]["r_mx"]:.2f} and '
      f'{Q["7h"]["r_mn"]:.2f}–{Q["7h"]["r_mx"]:.2f}. Within 7 h, field `7h/g2` is the dimmest green '
      f'field (0.87); across all time points the lowest mean green grey level is `3h/g1` (0.82). The '
      f'brightest green fields are `7h/g4` (12.95) and `7h/g5` (12.91).')
    if clump:
        A('* **Regions larger than 500 px.** These regions are reviewed by the vision-consensus rule (§3); only resolved bacterial-like objects are counted and unresolved dense aggregates / artifacts contribute 0. Channels where these regions cover at least 1 % of the frame: ' + big_txt + '.')
    else:
        A('* **Objects larger than 500 px.** Regions over the 500 px upper limit are not counted, so '
          'the fields that contain them give lower bounds. Fields where such regions cover at least 1 % '
          'of the frame: ' + big_txt + '.')
    A(f'* **Counted objects per image.** All 32 images have a threshold of 40 grey levels; the '
      f'smallest count in any channel is {n_min} objects, no field was excluded.')
    A(f'* **Capture timestamps.** Pairs of images are matched by filename; TIFF DateTime shows a '
      f'within-field |green − red| delay of at most {qc.pair_delay_s.max():.1f} s in repeat 1 (median '
      f'{qc.pair_delay_s.median():.1f} s), no pair exceeds 60 s; no field is flagged.')
    A('')
    A('---')
    A('')
    A('## 5. Counts, densities and green/red detection fractions (proxies)')
    A('')
    A(f'![Figure 1 — left: green-channel (SYTO 9) and red-channel (PI) detection densities stacked, pooled green fraction above each bar; '
      f'right: red fraction, bar = field mean, open circles = individual fields. Error bars = SD across '
      f'fields (left: SD of the per-field total; right: SD of the per-field red fraction (red proxy)).]'
      f'(figures/fumehood20_repeat1{sfx}.png)')
    A('')
    A('| Time point | Fields | Green detections / field (live proxy) | Red detections / field (dead proxy) | Total / field | Total density (×10⁶ detections cm⁻²) | Red fraction, pooled (%) | Red fraction, field mean ± SD (pp) | Green fraction, pooled (%) |')
    A('|---|---|---|---|---|---|---|---|---|')
    for _, r in cond.iterrows():
        A(f"| {r.label} | {int(r.n_fields)} | {fmt_ms(r.live_mean, r.live_sd)} | "
          f"{fmt_ms(r.dead_mean, r.dead_sd)} | {fmt_ms(r.total_mean, r.total_sd)} | "
          f"{r.total_density / 1e6:.2f} ± {r.total_density_sd / 1e6:.2f} | "
          f"{r.pooled_mortality:.1f} | {r.field_mort_mean:.1f} ± {r.field_mort_sd:.1f} | "
          f"{r.pooled_viability:.1f} |")
    A('')
    A(f'The mean total count is {c3.total_mean:.0f}, {c5.total_mean:.0f} and {c7.total_mean:.0f} detections '
      f'per field at 3 h, 5 h and 7 h ({c3.total_density / 1e6:.2f}, {c5.total_density / 1e6:.2f} and '
      f'{c7.total_density / 1e6:.2f} × 10⁶ detections cm⁻²); the field-to-field SD is of the same order as the '
      f'mean ({c3.total_sd:.0f}, {c5.total_sd:.0f} and {c7.total_sd:.0f} detections per field). Pooled '
      f'green fraction (operational proxy) is {c3.pooled_viability:.1f} % at 3 h, {c5.pooled_viability:.1f} % '
      f'at 5 h and {c7.pooled_viability:.1f} % at 7 h; pooled red fraction (operational proxy) is '
      f'{c3.pooled_mortality:.1f} %, {c5.pooled_mortality:.1f} % and {c7.pooled_mortality:.1f} %.')
    A('')
    A(f'Per-field red fraction ranges from {c3.mort_min:.1f} to {c3.mort_max:.1f} % at 3 h, from '
      f'{c5.mort_min:.1f} to {c5.mort_max:.1f} % at 5 h and from {c7.mort_min:.1f} to '
      f'{c7.mort_max:.1f} % at 7 h. At 5 h the field mean ({c5.field_mort_mean:.1f} %) and the pooled '
      f'value ({c5.pooled_mortality:.1f} %) differ because the fields differ in total count as well: '
      f'field {int(f_hi.field)} has {int(f_hi.live)} green and {int(f_hi.dead)} red detections '
      f'({100 * f_hi.dead_fraction:.1f} % red) while field {int(f_lo.field)} has {int(f_lo.live)} green '
      f'and {int(f_lo.dead)} red ({100 * f_lo.dead_fraction:.1f} % red). At 3 h and 7 h the field '
      f'mean and pooled values differ by {spread_3:.1f} and {spread_7:.1f} pp.')
    A('')
    A('---')
    A('')
    A('## 6. Comparison across time points')
    A('')
    A('| Pair | Fields | Total density (×10⁶ detections cm⁻²) | Welch p, total density | Red fraction, pooled (%) | Welch p, per-field red fraction |')
    A('|---|---|---|---|---|---|')
    for _, r in pair.iterrows():
        A(f"| {r.pair} | {int(r.fields_a)} / {int(r.fields_b)} | "
          f"{r.dens_a / 1e6:.2f} ± {r.dens_sd_a / 1e6:.2f} / {r.dens_b / 1e6:.2f} ± {r.dens_sd_b / 1e6:.2f} | "
          f"{r.p_total:.3f} | {r.mort_a:.1f} / {r.mort_b:.1f} | {r.p_mort:.3f} |")
    A('')
    A(f'At field level the three time points are not separated: Welch p = {p["3 h vs 5 h"].p_total:.2f} '
      f'(3 h vs 5 h), {p["5 h vs 7 h"].p_total:.2f} (5 h vs 7 h) and {p["3 h vs 7 h"].p_total:.2f} '
      f'(3 h vs 7 h) for total density, and {p["3 h vs 5 h"].p_mort:.2f}, {p["5 h vs 7 h"].p_mort:.2f} '
      f'and {p["3 h vs 7 h"].p_mort:.2f} for the per-field red fraction (red proxy). These tests are exploratory: '
      f'one coupon per time point (fields are sub-samples of that coupon) and different exposures at the '
      f'three time points (§4). They do not identify a contact-time effect and cannot exclude one.')
    A('')
    A('---')
    A('')
    A('## 7. Supplementary checks (round-2 review additions)')
    A('')
    A('### 7.1 Green / red channel overlap (native coordinates, no registration)')
    A('')
    A('| Time point | Green 20–500 px regions | Red 20–500 px regions | Red overlapping (IoU > 0.5) | % red overlapping |')
    A('|---|---|---|---|---|')
    for t in ORDER:
        g = OV[(OV.repeat == 'repeat 1') & (OV.time == t)]
        A(f'| {LAB[t]} | {int(g.n_green_small.sum())} | {int(g.n_red_small.sum())} | '
          f'{int(g.n_red_overlap_iou50.sum())} | {g.n_red_overlap_iou50.sum() / max(g.n_red_small.sum(), 1) * 100:.1f} |')
    A('')
    o14 = OV[(OV.repeat == 'repeat 1') & (OV.time == '5h') & (OV.field == 4)].iloc[0]
    e1 = OP[(OP.repeat == 'repeat 1') & (OP.time == '5h') & (OP.field == 4)
            & (OP.red_label == 160) & (OP.green_label == 314)]
    if len(e1) != 1:
        raise ValueError('overlap example row missing/not unique (repeat 1 5h field 4 red 160 green 314)')
    e1 = e1.iloc[0]
    A(f'Across repeat 1, {int(OV[OV.repeat == "repeat 1"].n_red_overlap_iou50.sum())} of '
      f'{int(OV[OV.repeat == "repeat 1"].n_red_small.sum())} red regions overlap a green region at IoU > 0.50 '
      f'(repeat 1 5 h field 4: {int(o14.n_red_overlap_iou50)} of {int(o14.n_red_small)}; example red label '
      f'{int(e1.red_label)} / green label {int(e1.green_label)}: {int(e1.area_red_px)} px / '
      f'{int(e1.area_green_px)} px, intersection {int(e1.intersection_px)} px, IoU {e1.iou:.3f}). Possible '
      'duplicate contributions; identity is not established without registration. Overlap alone cannot '
      'identify a cell or its state; the channels come from different filter cubes and no registration was '
      'applied. It flags possible double counting in green + red totals. Figure: '
      '`figures/audit_repeat1_5h_g4_channel_overlap.png`.')
    A('')
    A('### 7.2 One-factor sensitivity (repeat 1, fixed field IDs)')
    A('')
    A('Each cell = total detections summed over the group (pooled red fraction %).')
    A('')
    for label, par, levels in (('Threshold offset (min area 20 px, p40 peaks fixed)', 'threshold_offset', ('+30', '+40', '+50')),
                               ('Minimum particle area (threshold mode + 40)', 'min_area', ('15px', '20px', '25px')),
                               ('Peak prominence (legacy Find Maxima columns)', 'prominence_legacy', ('p30', 'p40', 'p50'))):
        A(f'**{label}:**')
        A('')
        A('| Group | ' + ' | '.join(levels) + ' |')
        A('|---|' + '---|' * len(levels))
        for t in ORDER:
            cells = []
            for lv in levels:
                rr = SENS[(SENS.repeat == 'repeat 1') & (SENS.time == t) & (SENS.parameter == par) & (SENS.level == lv)].iloc[0]
                cells.append(f'{int(rr.total_sum):,} ({rr.pooled_red_pct:.1f} %)')
            A(f'| {LAB[t]} | ' + ' | '.join(cells) + ' |')
        A('')
    A('**>500 px region rule comparison (repeat 1; total detections and pooled red fraction):**')
    A('')
    A('| Group | legacy p40 peaks | Option 1 resolved-only (primary) | Option 2 dense=legacy peaks | Option 3 resolved+dense=legacy peaks |')
    A('|---|---|---|---|---|')
    for t in ORDER:
        cells = []
        for lv in ('legacy_p40', 'option1_resolved_only', 'option2_dense_legacy', 'option3_gate_legacy'):
            rr = SENS[(SENS.repeat == 'repeat 1') & (SENS.time == t) & (SENS.parameter == 'big_region_rule') & (SENS.level == lv)].iloc[0]
            cells.append(f'{int(rr.total_sum):,} ({rr.pooled_red_pct:.1f} %)')
        A(f'| {LAB[t]} | ' + ' | '.join(cells) + ' |')
    A('')
    _l5 = SENS[(SENS.repeat == 'repeat 1') & (SENS.time == '5h') & (SENS.parameter == 'big_region_rule') & (SENS.level == 'legacy_p40')].iloc[0]
    _o5 = SENS[(SENS.repeat == 'repeat 1') & (SENS.time == '5h') & (SENS.parameter == 'big_region_rule') & (SENS.level == 'option1_resolved_only')].iloc[0]
    A(f'For repeat 1 5 h the >500 px rule change reduces the pooled total from {int(_l5.total_sum):,} (legacy p40 peaks) to {int(_o5.total_sum):,} (Option 1 resolved-only); the pooled red fraction changes from {_l5.pooled_red_pct:.1f} % to {_o5.pooled_red_pct:.1f} %. Dense-aggregate and uncertain regions are reported in §7.4 and are not counted in the primary total.')
    A('The threshold is an absolute grey level (mode + 40); dim images, saturated pixels and merging limit '
      'cross-exposure comparisons. This sweep is a sensitivity check, not an exposure correction. Full six-group '
      'tables (repeat 1 and repeat 2) are in `fumehood20_sensitivity_20261221.csv` and the repeat-2 report §3; '
      f'{minpx}–500 px corresponds to {minpx * PX_AREA:.3f}–{500 * PX_AREA:.3f} µm² at {PX_AREA:.5f} µm²/px.')
    A('')
    A('### 7.3 Component audit (repeat 1) and streak influence')
    A('')
    A(f'Audit rows: {len(AUD)} qualifying regions (20–500 px: {int((AUD.area_px <= 500).sum())}; >500 px: '
      f'{int((AUD.area_px > 500).sum())}); flags: streak {int(AUD.flag_streak.sum())}, diffuse_large '
      f'{int(AUD.flag_diffuse_large.sum())}, zero_peak_large {int(AUD.flag_zero_peak_large.sum())}, '
      f'multipeak_small {int(AUD.flag_multipeak_small.sum())} (rules: §5 of the repeat-2 report; '
      '`fumehood20_component_audit_repeat1.csv`).')
    A('')
    def _aud(t, ch, fld, lab):
        m = AUD[(AUD.time == t) & (AUD.channel == ch) & (AUD.field == int(fld)) & (AUD.label == int(lab))]
        if len(m) != 1:
            raise ValueError(f'audit example missing/not unique: {t} {ch} field {fld} label {lab}')
        return m.iloc[0]
    a4, a70, a66 = _aud('7h', 'r', 6, 4), _aud('7h', 'r', 6, 70), _aud('7h', 'r', 5, 66)
    red6 = int(df[(df.time == '7h') & (df.field == 6)].dead.iloc[0])
    red5 = int(df[(df.time == '7h') & (df.field == 5)].dead.iloc[0])
    A(f'* 7 h field 6 red: two long streak regions (label {int(a4.label)}: {int(a4.area_px):,} px, '
      f'{int(a4.n_peaks_p40)} peaks; label {int(a70.label)}: {int(a70.area_px):,} px, {int(a70.n_peaks_p40)} peaks) '
      f'contribute {int(a4.counted_contribution) + int(a70.counted_contribution)} of {red6} red detections '
      '(`figures/audit_repeat1_7h_r6_streaks.png`); '
      f'7 h field 5 red: label {int(a66.label)} ({int(a66.area_px):,} px, bbox '
      f'{int(a66.bbox_x1 - a66.bbox_x0)} × {int(a66.bbox_y1 - a66.bbox_y0)} px, {int(a66.n_peaks_p40)} peaks) '
      f'contributes {int(a66.counted_contribution)} of {red5} (`figures/audit_repeat1_7h_r5_streak.png`).')
    A(f'* Withholding only the two 7 h field-6 streak regions: field red {int(STX.field_dead_primary.iloc[0])} → '
      f'{int(STX.field_dead_withheld.iloc[0])}, pooled 7 h red '
      f'{int(STX.group_dead_withheld.iloc[0])} / {int(STX.group_dead_withheld.iloc[0]) + int(STX.group_live.iloc[0])} = '
      f'{STX.pooled_red_withheld_pct.iloc[0]:.2f} % vs {STX.pooled_red_primary_pct.iloc[0]:.2f} % primary. '
      'Withholding all streak-flagged regions (rule above):')
    A('')
    A('| Time point | Primary pooled red % | Streak-withheld pooled red % | Streak red peaks withheld |')
    A('|---|---|---|---|')
    for t in ORDER:
        rr = STK[(STK.repeat == 'repeat 1') & (STK.time == t)].iloc[0]
        A(f'| {LAB[t]} | {rr.pooled_red_primary_pct:.2f} | {rr.pooled_red_streak_withheld_pct:.2f} | '
          f'{int(rr.streak_peaks_r)} |')
    A('')
    A('Primary counts are unchanged; the streak-withheld alternative is a disclosed mask choice.')
    A('')
    A('---')
    A('')
    A('### 7.4 >500 px vision reclassification summary (repeat 1)')
    A('')
    A('All 719 >500 px regions (463 repeat 1, 256 repeat 2; both channels) were classified by the frozen 3-call Flash-vision consensus. Primary counts use the resolved-only rule (Option 1); dense saturated aggregates are reported here and are not counted as cells.')
    A('')
    A('| Time point | Channel | >500 px regions | resolved n | resolved area px | dense aggregate n | dense area px | dense % of foreground | artifact n | uncertain n | primary contribution |')
    A('|---|---|---|---|---|---|---|---|---|---|---|')
    for t in ORDER:
        for ch in ('g', 'r'):
            g = BIGSUM[(BIGSUM.repeat == 'repeat 1') & (BIGSUM.scope == 'all') & (BIGSUM.time == t) & (BIGSUM.channel == ch)]
            d = g[g.superclass == 'dense_aggregate'].iloc[0] if len(g[g.superclass == 'dense_aggregate']) else None
            rr = g[g.superclass == 'resolved'].iloc[0] if len(g[g.superclass == 'resolved']) else None
            ar = g[g.superclass == 'artifact'].iloc[0] if len(g[g.superclass == 'artifact']) else None
            un = g[g.superclass == 'uncertain'].iloc[0] if len(g[g.superclass == 'uncertain']) else None
            total_n = int(g.n_regions.sum())
            A(f"| {LAB[t]} | {ch} | {total_n} | {int(rr.n_regions) if rr is not None else 0} | {int(rr.area_px) if rr is not None else 0} | "
              f"{int(d.n_regions) if d is not None else 0} | {int(d.area_px) if d is not None else 0} | "
              f"{(d.area_frac_fg_pct if d is not None else 0):.2f} | {int(ar.n_regions) if ar is not None else 0} | "
              f"{int(un.n_regions) if un is not None else 0} | {int(rr.primary_contribution) if rr is not None else 0} |")
    A('')
    A('Frozen provenance: `fumehood20_big_region_vision_20261221/fumehood20_big_region_vision_annotations_20261221.csv`, raw replies in `..._responses_20261221.csv`, crops + SHA-256 in `crops/`, manifest in `..._manifest_20261221.json`. Independent blinded audit (140 regions, GPT-6.2 Sol, two rubric calibrations) is reported in `fumehood20_vision_audit_metrics_20261221_*.csv`; full summary in `fumehood20_big_region_summary_20261221.csv`.')
    A('')
    A('## 8. Limits of this dataset')
    A('')
    A('* One run (repeat 1); one coupon per time point, fields are sub-samples of that coupon.')
    A('* Contact times 3, 5 and 7 h only; no 24 h point.')
    A('* Exposure differs between the three time points (0.2, 3.5 and 2.8 s); the threshold is an '
      'absolute grey level.')
    if clump:
        A('* The >500 px rule counts only Flash-vision-resolved bacterial-like objects (Option 1); dense saturated aggregates and artifacts contribute 0 and are reported separately (§7.4). The endpoint is resolved bacterial-like detections, not total bacterial abundance; blurred bright blobs are ambiguous for vision classification (independent audit in §3). A ' + minpx_txt + ' region that contains two touching cells is still counted once.')
    else:
        A('* Regions larger than 500 px are outside the ' + minpx_txt + ' counting rule and occur in several '
          'fields (§4); counts of those fields are lower bounds.')
    A('* Species and strain are not recorded in the file names and are not confirmed from the images.')
    A('* Counts are fluorescence objects under the stated rules; they are not verified single cells or CFU.')
    ov1 = OV[OV.repeat == 'repeat 1']
    A(f'* Green- and red-channel counts are independent object counts without registration; overlap (IoU > 0.5) occurs for {int(ov1.n_red_overlap_iou50.sum())} of {int(ov1.n_red_small.sum())} repeat-1 red 20–500 px regions (§7.1), so green + red totals may double-count the same structure, and the green/red channel counts are not verified live/dead cell counts.')
    A('* Sensitivity to threshold offset, minimum area, legacy peak prominence and the >500 px rule (Options 1–3) is given in §7.2; discrete counts depend on these choices.')
    A('* Welch p-values are unadjusted, exploratory field-level comparisons (fields are sub-samples of one coupon).')
    A('')
    A('---')
    A('')
    A('## Appendix A. Per-field counts')
    A('')
    A('| Time point | Field | Green image | Red image | Green detections | Red detections | Total | Red fraction (%) |')
    A('|---|---|---|---|---|---|---|---|')
    for _, r in df.iterrows():
        A(f"| {LAB[r.time]} | {int(r.field)} | `{r.g_image}` | `{r.r_image}` | {int(r.live)} | "
          f"{int(r.dead)} | {int(r.total)} | {100 * r.dead_fraction:.1f} |")
    A('')

    md = '\n'.join(L)
    md_path = os.path.join(DS, f'fumehood20_report_{STAMP}{sfx}.md')
    with open(md_path, 'w', encoding='utf-8') as fh:
        fh.write(md)

    docx_path = os.path.join(DS, f'fumehood20_report_{STAMP}{sfx}.docx')
    md_to_docx(md_path, docx_path, title=None)

    # Word does not keep a heading with a following table across a page break;
    # start the two table sections (Notation, Appendix A) on a fresh page.
    try:
        from docx import Document
        d = Document(docx_path)
        for par in d.paragraphs:
            if par.text.strip() in ('1. Notation', 'Appendix A. Per-field counts'):
                par.paragraph_format.page_break_before = True
        d.save(docx_path)
    except Exception as exc:  # pragma: no cover
        print('!! heading break fix failed:', exc)

    pdf_path = os.path.join(DS, f'fumehood20_report_{STAMP}{sfx}.pdf')
    try:
        import win32com.client as win32
        tmpdir = os.path.join(tempfile.gettempdir(), 'fumehood20_docx')
        os.makedirs(tmpdir, exist_ok=True)
        tmp_docx = os.path.join(tmpdir, 'report.docx')
        tmp_pdf = os.path.join(tmpdir, 'report.pdf')
        shutil.copy2(docx_path, tmp_docx)
        word = win32.Dispatch('Word.Application')
        word.Visible = False
        doc = word.Documents.Open(tmp_docx)
        doc.ExportAsFixedFormat(tmp_pdf, 17)
        doc.Close(False)
        word.Quit()
        shutil.copy2(tmp_pdf, pdf_path)
        print('PDF ok:', pdf_path)
    except Exception as exc:  # pragma: no cover
        print('!! PDF failed:', exc)

    # ---------------- copies: mirror + personal folder
    os.makedirs(mirror, exist_ok=True)
    os.makedirs(personal, exist_ok=True)
    FIG = os.path.join(DS, 'figures', f'fumehood20_repeat1{sfx}.png')
    for pth in (md_path, docx_path, pdf_path,
                os.path.join(DS, f'fumehood20_condition_summary{sfx}.csv'),
                os.path.join(DS, f'fumehood20_timepair_comparison{sfx}.csv'),
                FIG,
                os.path.join(ic_dir, 'livedead_raw_counts.csv'),
                os.path.join(ic_dir, 'livedead_summary.csv'),
                os.path.join(ic_dir, 'acquisition_qc.csv')):
        if os.path.exists(pth):
            shutil.copy2(pth, os.path.join(mirror, os.path.basename(pth)))
    for pth in (md_path, docx_path, pdf_path,
                os.path.join(DS, f'fumehood20_condition_summary{sfx}.csv'),
                os.path.join(DS, f'fumehood20_timepair_comparison{sfx}.csv'),
                FIG):
        if os.path.exists(pth):
            shutil.copy2(pth, os.path.join(personal, os.path.basename(pth)))
    os.makedirs(os.path.join(personal, 'figures'), exist_ok=True)
    if os.path.exists(FIG):
        shutil.copy2(FIG, os.path.join(personal, 'figures', os.path.basename(FIG)))

    if clump:
        count_zh = ('- 计数: ImageJ 1.54 headless, 阈值 = 背景众数 + 40, 8-连通区域; 20–500 px 区域各算 1 个对象; '
                    '>500 px 的大区域由 DeepSeek Flash 视觉三次独立复核取共识 (Option 1 resolved-only): 多数票 A/F 的区贡献 resolved_count 中位数, dense_aggregate/伪影/不确定区贡献 0。\n'
                    '  live = 绿通道, dead = 红通道; 明细 (g_small_20_500 / g_big_resolved / g_big_dense_n / g_big_option2 / g_big_option3 及 legacy g_hybrid_* 峰数列) 在 `livedead_raw_counts.csv`,\n'
                    '  每张图的曝光/亮度/大团块在 `acquisition_qc.csv`。')
        count_en = ('- Counting: ImageJ 1.54 headless, threshold = background mode + 40, 8-connected regions; regions of 20–500 px are one object each;\n'
                    '  regions >500 px are classified by frozen DeepSeek Flash vision consensus (3 independent calls; Option 1 resolved-only): majority A/F-resolved regions contribute the median resolved_count of supporting votes, dense_aggregate/artifact/uncertain contribute 0.\n'
                    '  live = green, dead = red; detail columns (g_small_20_500, g_big_resolved, g_big_dense_n, g_big_option2, g_big_option3 and legacy g_hybrid_* peak columns) in `livedead_raw_counts.csv`;\n'
                    '  per-image exposure / brightness / large regions in `acquisition_qc.csv`.')
        big_zh = '- 采集: 曝光 3 h = 0.2 s, 5 h = 3.5 s, 7 h = 2.8 s (同一时间点两通道相同, 三个时间点曝光不同)。\n'
        big_en = ('- Acquisition: exposure 3 h = 0.2 s, 5 h = 3.5 s, 7 h = 2.8 s (same for both channels within a time point,\n'
                  '  different between time points).\n')
    else:
        count_zh = (f'- 计数: ImageJ 1.54 headless, 宏 count_livedead.ijm, 阈值 = 背景众数 + 40 (全组众数 0 → 阈值 40),\n'
                    f'  Analyze Particles **{minpx_txt}**, 圆形度 **0.00–1.00 (完全放宽, 无形状限制)**, 40X 视野 46 946.10 µm²。\n'
                    f'  每视野原始计数在 `livedead_raw_counts.csv`, 每张图的曝光/亮度/大团块在 `acquisition_qc.csv`;\n'
                    f'  OpenCV 8-连通几何复核 {n_ver_ok}/{n_ver} 与 ImageJ 计数一致。')
        count_en = (f'- Counting: ImageJ 1.54 headless, macro count_livedead.ijm, threshold = background mode + 40 (mode 0 in every\n'
                    f'  image → threshold 40), Analyze Particles **{minpx_txt}**, circularity **0.00–1.00 (no shape restriction)**,\n'
                    f'  ×40 field 46 946.10 µm². Raw per-field counts in `livedead_raw_counts.csv`; per-image exposure / brightness /\n'
                    f'  large objects in `acquisition_qc.csv`; an OpenCV 8-connected recount reproduces {n_ver_ok}/{n_ver} ImageJ counts.')
        big_zh = ('- 采集: 曝光 3 h = 0.2 s, 5 h = 3.5 s, 7 h = 2.8 s (同一时间点两通道相同, 三个时间点曝光不同);\n'
                  '  部分视野有 >500 px 大团块 (7h/g4 7.3 %, 7h/g5 6.0 %, 7h/r3 5.2 %, 7h/g3 4.9 % 等), 这些视野的计数为下界。\n')
        big_en = ('- Acquisition: exposure 3 h = 0.2 s, 5 h = 3.5 s, 7 h = 2.8 s (same for both channels within a time point,\n'
                  '  different between time points); several fields contain >500 px objects (7h/g4 7.3 %, 7h/g5 6.0 %, 7h/r3 5.2 %,\n'
                  '  7h/g3 4.9 %), where counts are lower bounds.\n')

    readme = f"""# LIVE/DEAD 通风橱 20 min 流程 (LIVE-DEAD_316L-control-fumehood-20min_20261218, repeat 1)

双语说明 / Bilingual note

## 中文
- 数据: 32 张 TIFF, 16 对视野 (3 h 5 视野, 5 h 5 视野, 7 h 6 视野), 仅 316L 抛光不锈钢对照样品, 无 LIPSS / 纳米柱。
- 流程: rinse 后直接加染剂, 通风橱中 20 min, 然后直接在显微镜下观察并拍照; 本数据集没有风干对比。
  文件按时间点分文件夹: `3h/`, `5h/`, `7h/`, 每个视野 `g<n>.tif` (绿) 与 `r<n>.tif` (红) 同号配对。
{count_zh}
- 结果 (池化): 3 h 总密度 {c3.total_density / 1e6:.2f} × 10⁶ detections/cm², 红比例 {c3.pooled_mortality:.1f} % (绿比例 {c3.pooled_viability:.1f} %; 均为操作性代理);
  5 h {c5.total_density / 1e6:.2f} × 10⁶, 红比例 {c5.pooled_mortality:.1f} % (绿比例 {c5.pooled_viability:.1f} %);
  7 h {c7.total_density / 1e6:.2f} × 10⁶, 红比例 {c7.pooled_mortality:.1f} % (绿比例 {c7.pooled_viability:.1f} %)。
  视野层面 Welch p (未校正, 探索性): 总密度 {min(p[k].p_total for k in ('3 h vs 5 h','5 h vs 7 h','3 h vs 7 h')):.3f}–{max(p[k].p_total for k in ('3 h vs 5 h','5 h vs 7 h','3 h vs 7 h')):.3f}; 红比例 {min(p[k].p_mort for k in ('3 h vs 5 h','5 h vs 7 h','3 h vs 7 h')):.3f}–{max(p[k].p_mort for k in ('3 h vs 5 h','5 h vs 7 h','3 h vs 7 h')):.3f}。
{big_zh}- 菌种: 文件名没有记录、未确认 (杆状形态); 早前归为 E. coli F1693 的台账依据未在数据集中找到, 标记为未核实。
- 本报告只覆盖 repeat 1 (单次实验); 每时间点 1 块 coupon, 视野是同一块 coupon 的子样本。

## English
- Data: 32 TIFF, 16 field pairs (3 h: 5 fields, 5 h: 5 fields, 7 h: 6 fields), 316L polished control coupon only,
  no LIPSS / nanopillar.
- Procedure: after the saline rinse the stain was added directly, the coupon was kept in the fume hood for 20 min
  and imaged directly under the microscope; there is no air-dried comparison in this dataset. Files are grouped by
  time point (`3h/`, `5h/`, `7h/`), with `g<num>.tif` (green) and `r<num>.tif` (red) of the same field number.
{count_en}
- Result (pooled): 3 h total density {c3.total_density / 1e6:.2f} × 10⁶ detections/cm², red fraction {c3.pooled_mortality:.1f} %
  (green fraction {c3.pooled_viability:.1f} %; operational proxies); 5 h {c5.total_density / 1e6:.2f} × 10⁶, {c5.pooled_mortality:.1f} %
  ({c5.pooled_viability:.1f} %); 7 h {c7.total_density / 1e6:.2f} × 10⁶, {c7.pooled_mortality:.1f} %
  ({c7.pooled_viability:.1f} %). Field-level Welch p (unadjusted, exploratory): total density
  {min(p[k].p_total for k in ('3 h vs 5 h','5 h vs 7 h','3 h vs 7 h')):.3f}–{max(p[k].p_total for k in ('3 h vs 5 h','5 h vs 7 h','3 h vs 7 h')):.3f}; red fraction {min(p[k].p_mort for k in ('3 h vs 5 h','5 h vs 7 h','3 h vs 7 h')):.3f}–{max(p[k].p_mort for k in ('3 h vs 5 h','5 h vs 7 h','3 h vs 7 h')):.3f}.
{big_en}- Strain: not recorded in the file names and not confirmed (rod-shaped morphology); the earlier attribution to E. coli F1693 is unverified in this dataset.
- This report covers repeat 1 only (single run); one coupon per time point, fields are sub-samples of that coupon.
- Report: `fumehood20_report_{STAMP}{sfx}.docx` / `.pdf` / `.md`.
"""
    with open(os.path.join(personal, 'README_CN_EN.md'), 'w', encoding='utf-8-sig') as fh:
        fh.write(readme)
    with open(os.path.join(DS, f'README_fumehood20_{STAMP}{sfx}.md'), 'w', encoding='utf-8') as fh:
        fh.write(readme)
    print('done')


if __name__ == '__main__':
    main()
