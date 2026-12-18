# -*- coding: utf-8 -*-
"""build_drycontrol_report.py — LIVE-DEAD_316L-control-wet-vs-air-dried_20261216 (316L 对照 repeat 1) 报告 (md -> docx -> pdf)

读取 imagej_counts/livedead_raw_counts.csv + acquisition_qc.csv, 生成:
  <dataset>/drycontrol_report_20261216.md / .docx / .pdf
  <dataset>/drycontrol_condition_summary.csv
  <dataset>/drycontrol_wet_vs_dry.csv
  Ruinong_Pan_Personal/LIVE-DEAD_drycontrol_repeat1_20261216/ (docx/pdf/图/csv/README)
  E:/LabToolbox/output/drycontrol_20261216/ (镜像)
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/build_drycontrol_report.py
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

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-wet-vs-air-dried_20261216')
OUT = os.path.join(DS, 'imagej_counts')
MIRROR = 'E:/LabToolbox/output/drycontrol_20261216'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_drycontrol_repeat1_20261216')
STAMP = '20261216'
ORDER = ['3', '3.5', '3.5dry', '5', '5hdry', '7h']
LAB = {'3': '3 h wet', '3.5': '3.5 h wet', '3.5dry': '3.5 h dry',
       '5': '5 h wet', '5hdry': '5 h dry', '7h': '7 h wet'}
TIME_LAB = {'3': '3 h', '3.5': '3.5 h', '3.5dry': '3.5 h', '5': '5 h',
            '5hdry': '5 h', '7h': '7 h'}
K_CM2 = 1e8 / 46946.10


def fmt_mean_sd(m, s, nd=1):
    return f'{m:.{nd}f} ± {s:.{nd}f}'


def main():
    df = pd.read_csv(os.path.join(OUT, 'livedead_raw_counts.csv'))
    qc = pd.read_csv(os.path.join(OUT, 'acquisition_qc.csv'))

    # ---------------- derived tables
    cond_rows = []
    for c in ORDER:
        g = df[df.condition == c]
        d = dict(condition=c, label=LAB[c], time_h=g.time_h.iloc[0], protocol=g.protocol.iloc[0],
                 n_fields=len(g),
                 live_mean=g.live.mean(), live_sd=g.live.std(ddof=1),
                 dead_mean=g.dead.mean(), dead_sd=g.dead.std(ddof=1),
                 total_mean=g.total.mean(), total_sd=g.total.std(ddof=1),
                 total_density=g.total.mean() * K_CM2,
                 total_density_sd=g.total.std(ddof=1) * K_CM2,
                 live_density=g.live.mean() * K_CM2,
                 dead_density=g.dead.mean() * K_CM2,
                 pooled_mortality=g.dead.sum() / g.total.sum() * 100,
                 field_mort_mean=g.dead_fraction.mean() * 100,
                 field_mort_sd=g.dead_fraction.std(ddof=1) * 100,
                 pooled_viability=g.live.sum() / g.total.sum() * 100)
        cond_rows.append(d)
    cond = pd.DataFrame(cond_rows)
    cond.to_csv(os.path.join(DS, 'drycontrol_condition_summary.csv'), index=False,
                encoding='utf-8-sig')

    # matched wet/dry comparison
    cmp_rows = []
    for t, (w, d_) in {'3.5': ('3.5', '3.5dry'), '5': ('5', '5hdry')}.items():
        W = df[df.condition == w]
        D = df[df.condition == d_]
        ttest = stats.ttest_ind(D.dead_fraction, W.dead_fraction, equal_var=False)
        cmp_rows.append(dict(
            time=t,
            wet_fields=len(W), dry_fields=len(D),
            wet_mortality_pooled=W.dead.sum() / W.total.sum() * 100,
            dry_mortality_pooled=D.dead.sum() / D.total.sum() * 100,
            diff_pp=(D.dead.sum() / D.total.sum() - W.dead.sum() / W.total.sum()) * 100,
            wet_mortality_fieldmean=W.dead_fraction.mean() * 100,
            dry_mortality_fieldmean=D.dead_fraction.mean() * 100,
            wet_mortality_field_sd=W.dead_fraction.std(ddof=1) * 100,
            dry_mortality_field_sd=D.dead_fraction.std(ddof=1) * 100,
            wet_viability_pooled=W.live.sum() / W.total.sum() * 100,
            dry_viability_pooled=D.live.sum() / D.total.sum() * 100,
            wet_total_density=W.total.mean() * K_CM2,
            dry_total_density=D.total.mean() * K_CM2,
            field_level_welch_p=float(ttest.pvalue)))
    cmp = pd.DataFrame(cmp_rows)
    cmp.to_csv(os.path.join(DS, 'drycontrol_wet_vs_dry.csv'), index=False,
               encoding='utf-8-sig')

    # ---------------- QC numbers
    def qline(c, ch):
        g = qc[(qc.condition == c) & (qc.channel == ch)]
        ex = sorted(set(round(v, 3) for v in g.exposure_s))
        exs = '/'.join(f'{v:g}' for v in ex)
        return exs, g.mean_gray.min(), g.mean_gray.max(), int(g.n_big.max())

    # ---------------- markdown
    L = []
    A = L.append
    A('# 316L polished control — LIVE/DEAD, wet versus fully air-dried staining')
    A('')
    A('## Data report, 16 December 2026')
    A('')
    A('Single run: 58 TIFF covering 29 fields. The experiment was carried out once and no further repeats were performed.')
    A('')
    A('---')
    A('')
    A('## 0. Scope')
    A('')
    A('This dataset contains LIVE/DEAD images of the 316L polished (untextured) control coupon only: '
      'no LIPSS and no nanopillar coupons. One staining procedure was used and the same coupon was '
      'imaged in two states.')
    A('')
    A('* **wet** — after the saline rinse, the working stain was added directly to the coupon and left '
      'to air-dry in the fume hood for 15 min; the coupon was then imaged directly under the microscope.')
    A('* **dry** — after the wet images were taken, the coupon was returned to the fume hood to dry '
      'completely and imaged again.')
    A('')
    A('The file name carries the contact time and the state: `3`, `3.5`, `5`, `7h` are wet images; '
      'the suffix `dry` marks images taken after complete drying (`3.5dry`, `5hdry`). The wet state was '
      'imaged at four contact times (3, 3.5, 5, 7 h), the dry state at two (3.5 h and 5 h). One red-channel '
      'image of the 5 h wet set is named `5h-r1.tif` instead of `5-r1.tif`; it is paired with `5-g1.tif` '
      'by its field number. The experiment is a single run; no further repeats were performed.')
    A('')
    A('Strain is not written in the file names. The cells in the images are rod-shaped '
      '(length-to-width about 2–2.5, single rods, no grape-like clusters), i.e. bacillary and '
      'consistent with *E. coli* F1693; *S. aureus* cocci would appear round. The counts below are '
      'therefore labelled as *E. coli* on morphology, pending confirmation from the bench record.')
    A('')
    A('---')
    A('')
    A('## 1. Data inventory')
    A('')
    A('| Condition | Contact time | Route | TIFF | Fields |')
    A('|---|---|---|---|---|')
    for c in ORDER:
        g = df[df.condition == c]
        A(f'| {LAB[c]} | {TIME_LAB[c]} | {g.protocol.iloc[0]} | {2 * len(g)} | {len(g)} |')
    A(f'| **total** | | | **{2 * len(df)}** | **{len(df)}** |')
    A('')
    A('All images are 1040 × 1392 px, RGB TIFF written by Image-Pro Plus, binning 1 × 1, gain 1.0. '
      'Per-field counts are in Appendix A; the per-image acquisition parameters are those summarised in §3.')
    A('')
    A('---')
    A('')
    A('## 2. Counting rule')
    A('')
    A('* **Engine:** ImageJ 1.54 headless, macro `count_livedead.ijm`.')
    A('* **Channels:** by the file name (`-g` green, `-r` red); the fallback to the brightest channel '
      'when the named channel is dark was not triggered by any image in this dataset.')
    A('* **Threshold:** background = histogram mode of the counting channel, threshold = mode + 40 grey levels; '
      '`Convert to Mask`.')
    A('* **Particles:** `Analyze Particles`, size **15–500 px**, no shape filter.')
    A('* **Field area:** 46 946.10 µm² at ×40; density = count / field × 1 × 10⁸ / 46 946.10 cells cm⁻².')
    A('* **Mortality** = dead / (live + dead) × 100; **viability** = live / (live + dead) × 100. '
      'Both a pooled value (object counts summed over the fields of a condition) and the mean of the '
      'per-field values with its SD are given.')
    A('* **Replication:** one coupon per condition. The fields are sub-samples of the same coupon and are '
      'not independent replicates. The p-values quoted in §5 are field-level Welch t-tests and are '
      'reported only as a description of the field-to-field spread; they are not a test at coupon level.')
    A('')
    A('---')
    A('')
    A('## 3. Acquisition quality')
    A('')
    A('Exposure is stored per image and per channel in the TIFF description. It is not constant within '
      'every condition, and the green channel of the two early wet conditions is much dimmer than the rest.')
    A('')
    A('| Condition | Green exposure (s) | Red exposure (s) | Mean grey, green | Mean grey, red | Largest count of >500 px objects, one field |')
    A('|---|---|---|---|---|---|')
    for c in ORDER:
        ge, gmn, gmx, gnb = qline(c, 'g')
        re_, rmn, rmx, rnb = qline(c, 'r')
        A(f'| {LAB[c]} | {ge} | {re_} | {gmn:.2f}–{gmx:.2f} | {rmn:.2f}–{rmx:.2f} | {max(gnb, rnb)} |')
    A('')
    A('Points that affect how the numbers should be read:')
    A('')
    A(f'* **Field number.** 3 h wet has 3 fields, 5 h wet has 6, the other conditions have 5. '
      'The protocol asks for at least five fields per coupon; the 3 h wet condition is below that.')
    A('* **Exposure varies inside a condition.** 3 h wet green: 0.5 / 5.005 / 5.5 s; 3.5 h wet green: '
      '0.3 / 0.3 / 0.3 / 1.8 / 1.8 s; 5 h dry: 0.5 s for field 1 and 0.3 s for fields 2–5; 7 h red: '
      '0.3 s for field 1 and 0.2 s for fields 2–5. Because the threshold is an absolute grey level '
      '(mode + 40), the longer exposures make detected objects larger and can add dim objects.')
    A('* **Weak green signal at 3 h and 3.5 h wet.** Mean grey level of the green images is 0.02–2.8 at '
      '3–3.5 h wet in every field except `3-g2` (20.1, the bright mass), against 2.7–17.3 at 5 h wet and '
      '5.3–12.9 at 7 h wet. Field `3-g3` is effectively '
      'empty in green (99.9 % of its pixels are 0, 2 objects detected); fields `3.5-g3` and `3.5-g4` '
      'are also very dim. The low live counts of the early wet conditions therefore rest on a weak '
      'green signal and are less certain than the 5 h and 7 h wet values.')
    A('* **Large saturated objects.** `3-g2` contains one bright green mass covering about 15 % of the '
      'frame (221 000 px in objects larger than 500 px); `3-r1` has 53 000 px in such objects, '
      '`5-g6` 97 000 px and `3.5-r2` 65 000 px. Objects over 500 px are not counted by the 15–500 px rule, '
      'so the counts of these fields are lower bounds.')
    A('* **Sampled area.** The stain was applied as a 5 µL drop covering a central patch of the polished '
      'face (about 3.3 mm diameter from the measured contact angle). The wet and dry images are of the '
      'same coupon and the same stained patch, so the densities of the two states refer to the same area.')
    A('')
    A('---')
    A('')
    A('## 4. Counts, densities and viability')
    A('')
    A('![Figure 1 — left: live (green) and dead (red) densities stacked, pooled viability above each bar; '
      'right: dead fraction, bar = field mean, open circles = individual fields, blue = wet, orange = air-dried. '
      'Error bars = SD across fields.](figures/drycontrol_wet_vs_dry.png)')
    A('')
    A('| Condition | Fields | Live / field | Dead / field | Total / field | Total density (×10⁶ cells cm⁻²) | Mortality, pooled (%) | Mortality, field mean ± SD (pp) | Viability, pooled (%) |')
    A('|---|---|---|---|---|---|---|---|---|')
    for _, r in cond.iterrows():
        A(f"| {r.label} | {int(r.n_fields)} | {fmt_mean_sd(r.live_mean, r.live_sd)} | "
          f"{fmt_mean_sd(r.dead_mean, r.dead_sd)} | {fmt_mean_sd(r.total_mean, r.total_sd)} | "
          f"{r.total_density / 1e6:.2f} ± {r.total_density_sd / 1e6:.2f} | "
          f"{r.pooled_mortality:.1f} | {r.field_mort_mean:.1f} ± {r.field_mort_sd:.1f} | "
          f"{r.pooled_viability:.1f} |")
    A('')
    A('In the wet series the counts rise from 125 to 660 objects per field between 3 h and 7 h. '
      'Mortality is 51.9 % at 3 h, 70.8 % at 3.5 h, then 32.4 % at 5 h and 31.6 % at 7 h; the maximum '
      'at 3.5 h is produced by very low live counts (10–30 per field except field 5) on the weak green '
      'signal described in §3, not by a larger dead population. The air-dried route gives 1.06 × 10⁶ '
      'cells cm⁻² at 3.5 h and 1.38 × 10⁶ at 5 h, with pooled mortality 70.1 % and 40.9 %.')
    A('')
    A('---')
    A('')
    A('## 5. Wet versus fully air-dried mortality')
    A('')
    A('The comparison is possible at the two contact times where both routes were imaged.')
    A('')
    A('| Time | Fields wet / dry | Mortality wet, pooled (%) | Mortality dry, pooled (%) | Difference (pp) | Mortality wet, field mean ± SD (pp) | Mortality dry, field mean ± SD (pp) | Viability wet / dry (%) | Total density wet / dry (×10⁶ cm⁻²) | Field-level Welch p |')
    A('|---|---|---|---|---|---|---|---|---|---|')
    for _, r in cmp.iterrows():
        A(f"| {r.time} h | {int(r.wet_fields)} / {int(r.dry_fields)} | {r.wet_mortality_pooled:.1f} | "
          f"{r.dry_mortality_pooled:.1f} | {r.diff_pp:+.1f} | "
          f"{r.wet_mortality_fieldmean:.1f} ± {r.wet_mortality_field_sd:.1f} | "
          f"{r.dry_mortality_fieldmean:.1f} ± {r.dry_mortality_field_sd:.1f} | "
          f"{r.wet_viability_pooled:.1f} / {r.dry_viability_pooled:.1f} | "
          f"{r.wet_total_density / 1e6:.2f} / {r.dry_total_density / 1e6:.2f} | "
          f"{r.field_level_welch_p:.3f} |")
    A('')
    r35, r5 = cmp.iloc[0], cmp.iloc[1]
    A(f'At 3.5 h the two routes give the same pooled mortality ({r35.wet_mortality_pooled:.1f} % wet vs '
      f'{r35.dry_mortality_pooled:.1f} % dry, difference {r35.diff_pp:+.1f} pp) with a much wider '
      f'field-to-field spread in the dried group (SD {r35.dry_mortality_field_sd:.1f} pp vs '
      f'{r35.wet_mortality_field_sd:.1f} pp; fields from 3.4 % to 55.9 % viability). At 5 h the dried '
      f'fields give a mortality {r5.diff_pp:+.1f} pp higher than the wet fields '
      f'({r5.wet_mortality_pooled:.1f} % to {r5.dry_mortality_pooled:.1f} %, viability '
      f'{r5.wet_viability_pooled:.1f} % to {r5.dry_viability_pooled:.1f} %); the field-level comparison '
      f'is p = {r5.field_level_welch_p:.3f}.')
    A('')
    A('The two matched times therefore point in different directions: no difference at 3.5 h and a higher '
      'dead fraction in the dried group at 5 h. With one coupon and a single run, the present '
      'data do not establish a mortality difference between the wet and air-dried states. No further '
      'repeats were performed, so the 5 h difference remains a descriptive observation.')
    A('')
    A('---')
    A('')
    A('## 6. Limits of this dataset')
    A('')
    A('* One coupon, single run; fields are sub-samples of a single coupon and no further repeats were performed.')
    A('* The dry state covers two contact times (3.5 h, 5 h), the wet state four; no 24 h point.')
    A('* 3 h wet has three fields, one of which (`3-g3`) is empty in green and one (`3-g2`) is dominated '
      'by a bright mass; the 3 h wet mortality is the least supported value in the table.')
    A('* Exposure and green-signal level vary within and between conditions (§3); counts at 3–3.5 h wet '
      'are more sensitive to these settings than counts at 5–7 h.')
    A('* Strain identity is from cell morphology, not from the file names.')
    A('')
    A('---')
    A('')
    A('## Appendix A. Per-field counts')
    A('')
    A('| Condition | Field | Green image | Red image | Live | Dead | Total | Mortality (%) |')
    A('|---|---|---|---|---|---|---|---|')
    for _, r in df.iterrows():
        A(f"| {LAB[r.condition]} | {int(r.field)} | `{r.g_image}` | `{r.r_image}` | {int(r.live)} | "
          f"{int(r.dead)} | {int(r.total)} | {100 * r.dead_fraction:.1f} |")
    A('')

    md = '\n'.join(L)
    md_path = os.path.join(DS, f'drycontrol_report_{STAMP}.md')
    with open(md_path, 'w', encoding='utf-8') as fh:
        fh.write(md)

    # ---------------- docx
    docx_path = os.path.join(DS, f'drycontrol_report_{STAMP}.docx')
    md_to_docx(md_path, docx_path, title=None)

    # ---------------- pdf via Word (copy to ASCII temp first)
    pdf_path = os.path.join(DS, f'drycontrol_report_{STAMP}.pdf')
    try:
        import win32com.client as win32
        tmpdir = os.path.join(tempfile.gettempdir(), 'drycontrol_docx')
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
    os.makedirs(MIRROR, exist_ok=True)
    os.makedirs(PERSONAL, exist_ok=True)
    for p in (md_path, docx_path, pdf_path,
              os.path.join(DS, 'drycontrol_condition_summary.csv'),
              os.path.join(DS, 'drycontrol_wet_vs_dry.csv'),
              os.path.join(DS, 'figures', 'drycontrol_wet_vs_dry.png'),
              os.path.join(OUT, 'livedead_raw_counts.csv'),
              os.path.join(OUT, 'livedead_summary.csv'),
              os.path.join(OUT, 'acquisition_qc.csv')):
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(MIRROR, os.path.basename(p)))
            shutil.copy2(p, os.path.join(PERSONAL, os.path.basename(p)))
    os.makedirs(os.path.join(PERSONAL, 'figures'), exist_ok=True)
    shutil.copy2(os.path.join(DS, 'figures', 'drycontrol_wet_vs_dry.png'),
                 os.path.join(PERSONAL, 'figures', 'drycontrol_wet_vs_dry.png'))

    readme = f"""# LIVE/DEAD 干燥流程对照 (LIVE-DEAD_316L-control-wet-vs-air-dried_20261216)

双语说明 / Bilingual note

## 中文
- 数据: 共享文件夹 `Live_Dead Bacteria Test/LIVE-DEAD_316L-control-wet-vs-air-dried_20261216/repeat 1/` — 58 张 TIFF, 29 对视野,
  仅 316L 抛光不锈钢对照样品, 无 LIPSS / 纳米柱。
- 流程: rinse 后直接加染剂, 通风橱风干 15 min, 直接在显微镜下观察 = wet (文件名不带后缀: 3, 3.5, 5, 7h);
  拍照后放回通风橱彻底风干, 再次拍照 = dry (文件名后缀 dry: 3.5dry, 5hdry)。同一块样品、同一位点。
  `5h-r1.tif` 是 5 h 湿法第 1 视野的红通道图 (漏写 h), 与 `5-g1.tif` 配对。
  本实验只做了一次, 没有其他 repeat。
- 计数: ImageJ 1.54 headless, 宏 count_livedead.ijm, 阈值 = 背景众数 + 40, Analyze Particles 15–500 px,
  40X 视野 46 946.10 µm²。每视野原始计数在 `livedead_raw_counts.csv`, 每张图的曝光/亮度/大团块在 `acquisition_qc.csv`。
- 结果 (池化): 3.5 h 湿法死亡率 {r35.wet_mortality_pooled:.1f}% vs 风干 {r35.dry_mortality_pooled:.1f}%
  (差 {r35.diff_pp:+.1f} pp); 5 h 湿法 {r5.wet_mortality_pooled:.1f}% vs 风干 {r5.dry_mortality_pooled:.1f}%
  (差 {r5.diff_pp:+.1f} pp)。单次实验, 只能作描述性比较, 不能判效应。
- 局限: 3 h 湿法仅 3 视野 (3-g3 绿通道近乎空白, 3-g2 有大亮团); 同条件内曝光不一致 (0.2–5.5 s);
  3/3.5 h 湿法绿信号很弱; 染色液滴只占抛光面中间一小块 (~3.3 mm)。
- 菌种: 文件名没有记录; 图像形态为杆状 (长约 2 µm, 长宽比 2–2.5) → 按 E. coli 记, 待确认。

## English
- Data: shared folder `Live_Dead Bacteria Test/LIVE-DEAD_316L-control-wet-vs-air-dried_20261216/repeat 1/` — 58 TIFF, 29 field pairs,
  316L polished control coupons only, no LIPSS / nanopillar.
- Procedure: after the saline rinse the stain was added directly, the coupon was air-dried in the fume hood for 15 min and
  imaged directly under the microscope = wet (no suffix: 3, 3.5, 5, 7h). After the wet images were taken the coupon was
  returned to the fume hood to dry completely and imaged again = dry (suffix dry: 3.5dry, 5hdry). Same coupon, same patch.
  `5h-r1.tif` is the red-channel image of field 1 of the 5 h wet set (typo in the name); paired with `5-g1.tif`.
  The experiment was run once; no further repeats were performed.
- Counting: ImageJ 1.54 headless, macro count_livedead.ijm, threshold = background mode + 40,
  Analyze Particles 15–500 px, ×40 field 46 946.10 µm². Raw per-field counts in `livedead_raw_counts.csv`;
  per-image exposure / brightness / large-object fraction in `acquisition_qc.csv`.
- Result (pooled): 3.5 h wet mortality {r35.wet_mortality_pooled:.1f}% vs dried {r35.dry_mortality_pooled:.1f}%
  ({r35.diff_pp:+.1f} pp); 5 h wet {r5.wet_mortality_pooled:.1f}% vs dried {r5.dry_mortality_pooled:.1f}%
  ({r5.diff_pp:+.1f} pp). Single run: descriptive comparison, no effect verdict.
- Limits: 3 h wet has 3 fields (3-g3 nearly empty in green, 3-g2 has a large bright mass); exposure varies
  inside conditions (0.2–5.5 s); green signal weak at 3/3.5 h wet; the stain drop covers only a
  small central patch of the polished face (~3.3 mm diameter).
- Strain: not recorded in the file names; rod morphology (~2 µm, aspect ratio 2–2.5) → entered as E. coli,
  to be confirmed.
- Report: `drycontrol_report_{STAMP}.docx` / `.pdf` / `.md` in this folder and in the dataset folder.
"""
    with open(os.path.join(PERSONAL, 'README_CN_EN.md'), 'w', encoding='utf-8-sig') as fh:
        fh.write(readme)
    with open(os.path.join(DS, 'README_drycontrol_20261216.md'), 'w', encoding='utf-8') as fh:
        fh.write(readme)
    print('done')


if __name__ == '__main__':
    main()
