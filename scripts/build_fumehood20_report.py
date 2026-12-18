# -*- coding: utf-8 -*-
"""build_fumehood20_report.py — LIVE-DEAD_316L-control-fumehood-20min_20261218 (316L 对照, repeat 1) 报告 (md -> docx -> pdf)

读取 imagej_counts*/livedead_raw_counts.csv + acquisition_qc.csv, 生成:
  <dataset>/fumehood20_report_20261218{sfx}.md / .docx / .pdf
  <dataset>/fumehood20_condition_summary{sfx}.csv
  <dataset>/fumehood20_timepair_comparison{sfx}.csv
  Ruinong_Pan_Personal/LIVE-DEAD_fumehood20_repeat1_20261218/ (docx/pdf/图/csv/README)
  mirror (E:/LabToolbox/output/fumehood20_20261218{_minN}/)
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/build_fumehood20_report.py [--minpx 3 --suffix _min3]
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
from md_to_docx import md_to_docx  # noqa: E402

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
    ap.add_argument('--minpx', type=int, default=15)
    ap.add_argument('--method', default='components', choices=['components', 'clumpsplit'])
    a = ap.parse_args()
    clump = (a.method == 'clumpsplit')
    ic_dir, sfx, mirror, personal, minpx = a.ic_dir, a.suffix, a.mirror, a.personal, a.minpx
    minpx_txt = f'{minpx}–500 px'

    df = pd.read_csv(os.path.join(ic_dir, 'livedead_raw_counts.csv'))
    qc = pd.read_csv(os.path.join(ic_dir, 'acquisition_qc.csv'))

    # ---------------- derived tables
    rows = []
    for t in ORDER:
        g = df[df.time == t]
        rows.append(dict(
            time=t, label=LAB[t], time_h=g.time_h.iloc[0], n_fields=len(g),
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
            g_bigf=g.big_px_frac.max() * 100, r_bigf=r.big_px_frac.max() * 100)
    Q = {t: qline(t) for t in ORDER}

    big = qc[qc.big_px_frac >= 0.01].sort_values('big_px_frac', ascending=False)
    big_txt = '; '.join(
        f"{r['time']} {r['channel']} field {int(r['field'])}: {int(r['n_big'])} objects, "
        f"{r['big_px_frac'] * 100:.1f} % of the frame"
        for _, r in big.head(8).iterrows())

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
    A('## Repeat 1 data report, 18 December 2026' + (' — clump-split counts' if clump else ''))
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
    A('Strain is not written in the file names. The cells in the images are rod-shaped (length-to-width '
      'about 2–3, single rods, no grape-like clusters), i.e. bacillary and consistent with *E. coli* '
      'F1693; *S. aureus* cocci would appear round. The counts below are therefore labelled as '
      '*E. coli* on morphology, pending confirmation from the bench record.')
    A('')
    A('---')
    A('')
    A('## 1. Notation')
    A('')
    A('| Term | Unit | Definition | How it is obtained |')
    A('|---|---|---|---|')
    A('| Field | — | One ×40 microscope field of view | One green + one red image with the same field number |')
    if clump:
        A('| Live / field | objects | SYTO 9-positive objects in the green-channel image of a field, clump-split | ImageJ: regions of ' + minpx_txt + ' counted once; regions >500 px replaced by the number of Find Maxima peaks (prominence 40) inside |')
        A('| Dead / field | objects | PI-positive objects in the red-channel image of a field, clump-split | Same rule on the red channel |')
    else:
        A('| Live / field | objects | SYTO 9-positive objects in the green-channel image of a field | ImageJ particle count, ' + minpx_txt + ' |')
        A('| Dead / field | objects | PI-positive objects in the red-channel image of a field | ImageJ particle count, ' + minpx_txt + ' |')
    A('| Total / field | objects | Live + dead in the same field | Sum of the two counts |')
    A('| Density | cells cm⁻² | Objects per unit area | Count per field × 1 × 10⁸ / 46 946.10 µm² |')
    A('| Mortality, pooled | % | Dead share of all counted objects at a time point | Sum(dead) / Sum(total) × 100 over the fields |')
    A('| Mortality, field mean ± SD | percentage points (pp) | Per-field dead fraction, averaged over fields | Mean and sample SD of dead / total × 100 per field |')
    A('| Viability, pooled | % | Live share of all counted objects at a time point | Sum(live) / Sum(total) × 100 over the fields |')
    A('| Exposure | s | Camera integration time per channel | Read from the TIFF ImageDescription |')
    A('| Mean grey | grey level (0–255) | Mean pixel value of the counting channel | Raw 8-bit channel before thresholding |')
    A('| Objects >500 px | — | Connected regions above the upper particle-size limit | 8-connected regions of pixels >40 grey levels |')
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
        A('* **Engine:** ImageJ 1.54 headless. Region count (3–500 px) as in `count_livedead.ijm`; '
          'peaks inside regions >500 px with `Find Maxima` (`livedead_maxima_coords.ijm`).')
        A('* **Channels:** by the channel letter of the file (`g` green, `r` red); the green and red '
          'channels of a field are read separately from the RGB image.')
        A('* **Threshold:** background = histogram mode of the counting channel, threshold = mode + 40 '
          'grey levels; 8-connected regions of pixels at or above the threshold.')
        A(f'* **Regions of {minpx_txt}:** each 8-connected region of {minpx_txt} is one object (the same '
          'count as `Analyze Particles`, size ' + minpx_txt + ', circularity 0.00–1.00).')
        A('* **Regions larger than 500 px (clump-split):** each region >500 px is replaced by the number '
          'of brightness maxima inside it (ImageJ `Find Maxima`, prominence 40 grey levels, 3×3 '
          'neighbourhood). Maxima outside the mask, or inside a 3–500 px region, are not counted. The '
          'same calculation at prominence 30 and 50 grey levels is the sensitivity range. A binary '
          '`Watershed` of the mask leaves these regions mostly unsplit: they are joined by a diffuse halo.')
        A('* **Field area:** 46 946.10 µm² at ×40; density = count / field × 1 × 10⁸ / 46 946.10 cells cm⁻².')
        A('* **Mortality** = dead / (live + dead) × 100; **viability** = live / (live + dead) × 100. '
          'Both a pooled value (object counts summed over the fields of a time point) and the mean of the '
          'per-field values with its SD are given.')
        A('* **Replication:** one coupon per time point. The fields are sub-samples of the same coupon and '
          'are not independent replicates. The p-values quoted in §6 are field-level Welch t-tests and '
          'describe the field-to-field spread; they are not a test at coupon level.')
        A('* **Independent recount check:** the threshold (mode + 40) with 8-connected labelling in OpenCV '
          'reproduces the 3–500 px region count for all 32 images.')
    else:
        A('* **Engine:** ImageJ 1.54 headless, macro `count_livedead.ijm`.')
        A('* **Channels:** by the channel letter of the file (`g` green, `r` red); the fallback to the '
          'brightest channel when the named channel is dark was not triggered by any image.')
        A('* **Threshold:** background = histogram mode of the counting channel (0 in every image of this '
          'set), threshold = mode + 40 grey levels; `Convert to Mask`.')
        A(f'* **Particles:** `Analyze Particles`, size **{minpx_txt}**, circularity **0.00–1.00** '
          '(no shape restriction), no other shape filter.')
        A('* **Field area:** 46 946.10 µm² at ×40; density = count / field × 1 × 10⁸ / 46 946.10 cells cm⁻².')
        A('* **Mortality** = dead / (live + dead) × 100; **viability** = live / (live + dead) × 100. '
          'Both a pooled value (object counts summed over the fields of a time point) and the mean of the '
          'per-field values with its SD are given.')
        A('* **Replication:** one coupon per time point. The fields are sub-samples of the same coupon and '
          'are not independent replicates. The p-values quoted in §6 are field-level Welch t-tests and '
          'describe the field-to-field spread; they are not a test at coupon level.')
        A('* **Independent recount check:** the same threshold (mode + 40) and the same ' + minpx_txt +
          ' size window applied with 8-connected component labelling in OpenCV reproduce the ImageJ count '
          'for all 32 images exactly.')
    A('')
    A('---')
    A('')
    A('## 4. Acquisition quality')
    A('')
    A('Exposure is stored per image and per channel in the TIFF description. Within a time point it '
      'is the same for all fields and both channels; the three time points were acquired at different '
      'exposures.')
    A('')
    A('| Time point | Green exposure (s) | Red exposure (s) | Mean grey, green | Mean grey, red | Most >500 px objects in one field (green / red) | Largest area in >500 px objects (green / red, % of frame) |')
    A('|---|---|---|---|---|---|---|')
    for t in ORDER:
        q = Q[t]
        A(f"| {LAB[t]} | {q['g_ex']} | {q['r_ex']} | {q['g_mn']:.2f}–{q['g_mx']:.2f} | "
          f"{q['r_mn']:.2f}–{q['r_mx']:.2f} | {q['g_big']} / {q['r_big']} | "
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
      f'{Q["7h"]["r_mn"]:.2f}–{Q["7h"]["r_mx"]:.2f}. Field `7h/g2` is the dimmest green field '
      f'(0.87); the brightest are `7h/g4` (12.95) and `7h/g5` (12.91).')
    if clump:
        A('* **Regions larger than 500 px.** These regions are not single objects: each one is replaced by '
          'the number of brightness maxima inside it (§3). Regions covering at least 1 % of the frame: '
          + big_txt + '.')
    else:
        A('* **Objects larger than 500 px.** Regions over the 500 px upper limit are not counted, so '
          'the fields that contain them give lower bounds. Fields where such regions cover at least 1 % '
          'of the frame: ' + big_txt + '.')
    A(f'* **Counted objects per image.** All 32 images have a threshold of 40 grey levels; the '
      f'smallest count in any channel is {n_min} objects, no field was excluded.')
    A('')
    A('---')
    A('')
    A('## 5. Counts, densities and viability')
    A('')
    A(f'![Figure 1 — left: live (green) and dead (red) densities stacked, pooled viability above each bar; '
      f'right: dead fraction, bar = field mean, open circles = individual fields. Error bars = SD across '
      f'fields.](figures/fumehood20_repeat1{sfx}.png)')
    A('')
    A('| Time point | Fields | Live / field | Dead / field | Total / field | Total density (×10⁶ cells cm⁻²) | Mortality, pooled (%) | Mortality, field mean ± SD (pp) | Viability, pooled (%) |')
    A('|---|---|---|---|---|---|---|---|---|')
    for _, r in cond.iterrows():
        A(f"| {r.label} | {int(r.n_fields)} | {fmt_ms(r.live_mean, r.live_sd)} | "
          f"{fmt_ms(r.dead_mean, r.dead_sd)} | {fmt_ms(r.total_mean, r.total_sd)} | "
          f"{r.total_density / 1e6:.2f} ± {r.total_density_sd / 1e6:.2f} | "
          f"{r.pooled_mortality:.1f} | {r.field_mort_mean:.1f} ± {r.field_mort_sd:.1f} | "
          f"{r.pooled_viability:.1f} |")
    A('')
    A(f'The mean density is {c3.total_mean:.0f}, {c5.total_mean:.0f} and {c7.total_mean:.0f} objects per '
      f'field at 3 h, 5 h and 7 h ({c3.total_density / 1e6:.2f}, {c5.total_density / 1e6:.2f} and '
      f'{c7.total_density / 1e6:.2f} × 10⁶ cells cm⁻²); the field-to-field SD is of the same order as the '
      f'mean ({c3.total_sd:.0f}, {c5.total_sd:.0f} and {c7.total_sd:.0f} objects per field). Pooled '
      f'viability is {c3.pooled_viability:.1f} % at 3 h, {c5.pooled_viability:.1f} % at 5 h and '
      f'{c7.pooled_viability:.1f} % at 7 h, i.e. pooled mortality {c3.pooled_mortality:.1f} %, '
      f'{c5.pooled_mortality:.1f} % and {c7.pooled_mortality:.1f} %.')
    A('')
    A(f'Per-field mortality ranges from {c3.mort_min:.1f} to {c3.mort_max:.1f} % at 3 h, from '
      f'{c5.mort_min:.1f} to {c5.mort_max:.1f} % at 5 h and from {c7.mort_min:.1f} to '
      f'{c7.mort_max:.1f} % at 7 h. At 5 h the field mean ({c5.field_mort_mean:.1f} %) and the pooled '
      f'value ({c5.pooled_mortality:.1f} %) differ because the fields differ in total count as well: '
      f'field {int(f_hi.field)} has {int(f_hi.live)} live and {int(f_hi.dead)} dead objects '
      f'({100 * f_hi.dead_fraction:.1f} % dead) while field {int(f_lo.field)} has {int(f_lo.live)} live '
      f'and {int(f_lo.dead)} dead ({100 * f_lo.dead_fraction:.1f} % dead). At 3 h and 7 h the field '
      f'mean and pooled values differ by {spread_3:.1f} and {spread_7:.1f} pp.')
    A('')
    A('---')
    A('')
    A('## 6. Comparison across time points')
    A('')
    A('| Pair | Fields | Total density (×10⁶ cells cm⁻²) | Welch p, total | Mortality, pooled (%) | Welch p, dead fraction |')
    A('|---|---|---|---|---|---|')
    for _, r in pair.iterrows():
        A(f"| {r.pair} | {int(r.fields_a)} / {int(r.fields_b)} | "
          f"{r.dens_a / 1e6:.2f} ± {r.dens_sd_a / 1e6:.2f} / {r.dens_b / 1e6:.2f} ± {r.dens_sd_b / 1e6:.2f} | "
          f"{r.p_total:.3f} | {r.mort_a:.1f} / {r.mort_b:.1f} | {r.p_mort:.3f} |")
    A('')
    A(f'At field level the three time points are not separated: Welch p = {p["3 h vs 5 h"].p_total:.2f} '
      f'(3 h vs 5 h), {p["5 h vs 7 h"].p_total:.2f} (5 h vs 7 h) and {p["3 h vs 7 h"].p_total:.2f} '
      f'(3 h vs 7 h) for total density, and {p["3 h vs 5 h"].p_mort:.2f}, {p["5 h vs 7 h"].p_mort:.2f} '
      f'and {p["3 h vs 7 h"].p_mort:.2f} for dead fraction. The densities and mortalities of the three '
      f'time points lie within the field-to-field spread, and the three time points were acquired at '
      f'different exposures (§4). One coupon per time point: the fields are sub-samples of that coupon, '
      f'so these values describe repeat 1 only.')
    A('')
    A('---')
    A('')
    A('## 7. Limits of this dataset')
    A('')
    A('* One run (repeat 1); one coupon per time point, fields are sub-samples of that coupon.')
    A('* Contact times 3, 5 and 7 h only; no 24 h point.')
    A('* Exposure differs between the three time points (0.2, 3.5 and 2.8 s); the threshold is an '
      'absolute grey level.')
    if clump:
        A('* The clump-split count replaces regions >500 px by brightness maxima (§3). A maximum is a '
          'brightness peak rather than a verified cell; a 3–500 px region that contains two touching '
          'cells is counted once.')
    else:
        A('* Regions larger than 500 px are outside the ' + minpx_txt + ' counting rule and occur in several '
          'fields (§4); counts of those fields are lower bounds.')
    A('* Strain identity is from cell morphology, not from the file names.')
    A('')
    A('---')
    A('')
    A('## Appendix A. Per-field counts')
    A('')
    A('| Time point | Field | Green image | Red image | Live | Dead | Total | Mortality (%) |')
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
        count_zh = ('- 计数: ImageJ 1.54 headless, 阈值 = 背景众数 + 40, 8-连通区域; 3–500 px 区域各算 1 个对象; '
                    '>500 px 的大区域用 ImageJ Find Maxima (prominence 40) 落在该区域内的亮度峰数代替 (clump-split)。\n'
                    '  live = 绿通道 clump-split, dead = 红通道 clump-split; 明细 (g_small_3_500 / g_max_in_big_40 / r_… 及 p30/p50) 在 `livedead_raw_counts.csv`,\n'
                    '  每张图的曝光/亮度/大团块在 `acquisition_qc.csv`。')
        count_en = ('- Counting: ImageJ 1.54 headless, threshold = background mode + 40, 8-connected regions; regions of 3–500 px are one object each;\n'
                    '  regions >500 px are replaced by the number of brightness maxima inside them (ImageJ Find Maxima, prominence 40) — clump-split.\n'
                    '  live = green clump-split, dead = red clump-split; detail columns (g_small_3_500, g_max_in_big_40, r_…, p30/p50) in `livedead_raw_counts.csv`;\n'
                    '  per-image exposure / brightness / large regions in `acquisition_qc.csv`.')
        big_zh = '- 采集: 曝光 3 h = 0.2 s, 5 h = 3.5 s, 7 h = 2.8 s (同一时间点两通道相同, 三个时间点曝光不同)。\n'
        big_en = ('- Acquisition: exposure 3 h = 0.2 s, 5 h = 3.5 s, 7 h = 2.8 s (same for both channels within a time point,\n'
                  '  different between time points).\n')
    else:
        count_zh = (f'- 计数: ImageJ 1.54 headless, 宏 count_livedead.ijm, 阈值 = 背景众数 + 40 (全组众数 0 → 阈值 40),\n'
                    f'  Analyze Particles **{minpx_txt}**, 圆形度 **0.00–1.00 (完全放宽, 无形状限制)**, 40X 视野 46 946.10 µm²。\n'
                    f'  每视野原始计数在 `livedead_raw_counts.csv`, 每张图的曝光/亮度/大团块在 `acquisition_qc.csv`;\n'
                    f'  OpenCV 8-连通几何复核 32/32 与 ImageJ 计数一致。')
        count_en = (f'- Counting: ImageJ 1.54 headless, macro count_livedead.ijm, threshold = background mode + 40 (mode 0 in every\n'
                    f'  image → threshold 40), Analyze Particles **{minpx_txt}**, circularity **0.00–1.00 (no shape restriction)**,\n'
                    f'  ×40 field 46 946.10 µm². Raw per-field counts in `livedead_raw_counts.csv`; per-image exposure / brightness /\n'
                    f'  large objects in `acquisition_qc.csv`; an OpenCV 8-connected recount reproduces all 32 ImageJ counts.')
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
- 结果 (池化): 3 h 总密度 {c3.total_density / 1e6:.2f} × 10⁶ cells/cm², 死亡率 {c3.pooled_mortality:.1f} % (存活 {c3.pooled_viability:.1f} %);
  5 h {c5.total_density / 1e6:.2f} × 10⁶, {c5.pooled_mortality:.1f} % (存活 {c5.pooled_viability:.1f} %);
  7 h {c7.total_density / 1e6:.2f} × 10⁶, {c7.pooled_mortality:.1f} % (存活 {c7.pooled_viability:.1f} %)。
  三个时间点之间在视野层面没有分辨出差异 (总密度 Welch p {p['3 h vs 5 h'].p_total:.2f}–{p['3 h vs 7 h'].p_total:.2f};
  死比例 p {p['3 h vs 7 h'].p_mort:.2f}–{p['3 h vs 5 h'].p_mort:.2f})。
{big_zh}- 菌种: 文件名没有记录; 图像形态为杆状 (长宽比约 2–3) → 按 E. coli 记, 待确认。
- 本报告只覆盖 repeat 1 (单次实验); 每时间点 1 块 coupon, 视野是同一块 coupon 的子样本。

## English
- Data: 32 TIFF, 16 field pairs (3 h: 5 fields, 5 h: 5 fields, 7 h: 6 fields), 316L polished control coupon only,
  no LIPSS / nanopillar.
- Procedure: after the saline rinse the stain was added directly, the coupon was kept in the fume hood for 20 min
  and imaged directly under the microscope; there is no air-dried comparison in this dataset. Files are grouped by
  time point (`3h/`, `5h/`, `7h/`), with `g<num>.tif` (green) and `r<num>.tif` (red) of the same field number.
{count_en}
- Result (pooled): 3 h total density {c3.total_density / 1e6:.2f} × 10⁶ cells/cm², mortality {c3.pooled_mortality:.1f} %
  (viability {c3.pooled_viability:.1f} %); 5 h {c5.total_density / 1e6:.2f} × 10⁶, {c5.pooled_mortality:.1f} %
  ({c5.pooled_viability:.1f} %); 7 h {c7.total_density / 1e6:.2f} × 10⁶, {c7.pooled_mortality:.1f} %
  ({c7.pooled_viability:.1f} %). The three time points are not separated at field level (total density Welch p
  {p['3 h vs 5 h'].p_total:.2f}–{p['3 h vs 7 h'].p_total:.2f}; dead fraction p {p['3 h vs 7 h'].p_mort:.2f}–{p['3 h vs 5 h'].p_mort:.2f}).
{big_en}- Strain: not recorded in the file names; rod morphology (aspect ratio ~2–3) → entered as E. coli, to be confirmed.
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
