# -*- coding: utf-8 -*-
"""build_r2_7h_fullfield_report.py — short comparison report for repeat 2 / 7 h whole-image vision scan."""
from __future__ import annotations

import os
import shutil
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fumehood20_combined_outlier_report as oldrep
from md_to_docx import md_to_docx

DS = oldrep.DS
OUT = os.path.join(DS, 'r2_7h_fullfield_vision_20261222')
COMP = os.path.join(OUT, 'r2_7h_wholeimage_vs_current_20261222.csv')
RESP = os.path.join(OUT, 'r2_7h_wholeimage_vision_responses_20261222.csv')
STEM = 'r2_7h_wholeimage_vision_comparison_20261222'
MIRROR = 'E:/LabToolbox/output/r2_7h_wholeimage_vision_20261222'
PERSONAL = 'F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/LIVE-DEAD_r2_7h_wholeimage_vision_20261222'


def make_fig(df, png):
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.9))
    cols = {'g': '#1b8a3a', 'r': '#c62828'}
    titles = {'g': 'Green (SYTO 9, live proxy)', 'r': 'Red (PI, dead proxy)'}
    for ax, ch in zip(axes, ('g', 'r')):
        s = df[df.channel == ch].sort_values('field')
        x = s.current_total.astype(float).values
        y = s.vision_median.astype(float).values
        ax.scatter(x, y, s=46, color=cols[ch], edgecolor='black', linewidth=0.5, zorder=3)
        for _, r in s.iterrows():
            ax.annotate(f"f{int(r.field)}", (r.current_total, r.vision_median), xytext=(4, 3),
                        textcoords='offset points', fontsize=7.5)
        lim = max(x.max(), y.max()) * 1.12
        ax.plot([0, lim], [0, lim], ls='--', color='0.55', lw=1)
        ax.set_xlim(0, lim); ax.set_ylim(0, lim)
        r = np.corrcoef(x, y)[0, 1]
        ratio = y.sum() / x.sum()
        ax.set_xlabel('Current pipeline count (5–100 px auto + >100 px vision)')
        ax.set_ylabel('Whole-image vision AI median count')
        ax.set_title(f"{titles[ch]}\nΣ current {int(x.sum())} vs Σ vision {int(y.sum())} · pooled ratio {ratio:.2f} · r = {r:.2f}", fontsize=9.3)
        ax.grid(alpha=0.25)
    fig.suptitle('Repeat 2 · 7 h — whole original images (n = 7 fields per channel) vs current count', fontsize=11.5)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(png, dpi=180)
    plt.close(fig)


def main():
    df = pd.read_csv(COMP)
    resp = pd.read_csv(RESP)
    fig = os.path.join(OUT, f'{STEM}_scatter.png')
    make_fig(df, fig)
    # summaries
    lines = []; A = lines.append
    A('# Repeat 2 · 7 h — whole-image vision AI scan vs current counting pipeline')
    A('')
    A('22 December 2026 · 7 fields × green/red = 14 original images (1392 × 1040 px), whole image sent to vision AI '
      '(no crops, no threshold, no regions).')
    A('')
    A('## Method')
    A('')
    A('All 14 original repeat 2 / 7 h images were converted channel-by-channel to grayscale PNG with display contrast '
      'stretch only (per-channel 99.7th percentile, floor 60) and sent as a whole field of view to DeepSeek Flash '
      'vision (3 independent calls per image; temperature 0; thinking disabled; 42/42 calls successful). The prompt '
      'asks for the number of distinct fluorescent bacterial objects visible in the entire image (sharp puncta, '
      'bright coccoid/rod shapes, individually distinguishable cells in clusters) and instructs to ignore diffuse '
      'haze, broad glow, out-of-focus halos/rings, streaks and single-pixel noise. The whole-image vision result is '
      'the median of the 3 calls. The current count is the 2026-12-22 pipeline: auto 5–100 px components (each 1) + '
      '>100 px Flash-vision consensus primary contribution, including 100–500 px consensus-artifact regions counted '
      'as 1. Whole-image vision is descriptive and has no human ground truth; it does not use the region table.')
    A('')
    A('## Per-field comparison')
    A('')
    A('| Field | Channel | Current total (small + big vision) | Whole-image vision runs | Vision median | Δ (vision − current) | Ratio (vision / current) |')
    A('|---|---|---|---|---|---|---|')
    for _, r in df.sort_values(['field', 'channel']).iterrows():
        chn = 'Green' if r.channel == 'g' else 'Red'
        A(f"| {int(r.field)} | {chn} | {int(r.current_total)} ({int(r.current_small_5_100)} + {int(r.current_big_primary)}) | "
          f"{str(r.vision_counts).replace('|', ' / ')} | {r.vision_median:.0f} | {r.diff_vision_minus_current:+.0f} | "
          f"{r.ratio_vision_over_current:.2f} |")
    A('')
    A('## Summary')
    A('')
    A('| Channel | Images | Σ current | Σ vision median | Pooled ratio (vision / current) | Mean ratio per image | Mean Δ | Pearson r | Spearman ρ |')
    A('|---|---|---|---|---|---|---|---|---|')
    for ch, name in (('g', 'Green'), ('r', 'Red')):
        s = df[df.channel == ch]
        pr = s.vision_median.sum() / s.current_total.sum()
        mean_ratio = (s.vision_median / s.current_total).mean()
        mean_diff = (s.vision_median - s.current_total).mean()
        pear = np.corrcoef(s.current_total, s.vision_median)[0, 1]
        spear = stats.spearmanr(s.current_total, s.vision_median).correlation
        A(f"| {name} | {len(s)} | {int(s.current_total.sum())} | {s.vision_median.sum():.0f} | {pr:.3f} | {mean_ratio:.3f} | "
          f"{mean_diff:+.1f} | {pear:.3f} | {spear:.3f} |")
    A(f"| All | {len(df)} | {int(df.current_total.sum())} | {df.vision_median.sum():.0f} | "
      f"{df.vision_median.sum()/df.current_total.sum():.3f} | {(df.vision_median/df.current_total).mean():.3f} | "
      f"{(df.vision_median-df.current_total).mean():+.1f} | {np.corrcoef(df.current_total, df.vision_median)[0,1]:.3f} | "
      f"{stats.spearmanr(df.current_total, df.vision_median).correlation:.3f} |")
    A('')
    A('### What the comparison shows')
    A('')
    A('* Whole-image vision counts track the current pipeline across fields (green r = 0.95, red r = 0.81; Spearman 0.95 for green), '
      'with a modest negative pooled bias overall (1,957 current vs 1,808 whole-image median, −7.6%; green −4.4%, red −12.3%).')
    A('* Largest gaps: red field 4 (173 current vs 118 vision, 0.68×), red field 5 (176 vs 118, 0.67×), green field 5 '
      '(256 vs 214, 0.84×); the opposite direction occurs at red field 3 (84 vs 108, 1.29×) and green field 4 (129 vs 148, 1.15×).')
    A('* Run-to-run variation exists despite temperature 0 (e.g. green field 1: 112/118/112; green field 4: 148/118/148; '
      'red field 5: 148/118/118; red field 7: 108/78/86), so whole-image counts should be treated as approximate descriptors, not exact counts.')
    A('* The whole-image prompt tells the model to ignore diffuse/out-of-focus/streak artifacts, whereas the current '
      'pipeline counts 100–500 px consensus-artifact regions as 1 by the 22 Dec add-on rule; this rule difference, crowded '
      'clusters, and model counting limits can all contribute to the gaps, especially in the red channel.')
    A('')
    A('![Figure 1. Whole-image vision AI median count vs current pipeline count, repeat 2 / 7 h. Dashed line = y = x.](figures/r2_7h_wholeimage_vision_comparison_20261222_scatter.png)')
    A('')
    A('## Files and limits')
    A('')
    A('* Raw vision replies (42 rows) and the per-image comparison table are saved in `r2_7h_fullfield_vision_20261222/`.')
    A('* No human ground truth exists for these fields; whole-image vision counts were not used to change the current counts. '
      'Image contrast stretch was display-only and identical in spirit to the per-field QC panels.')
    A('')
    md = '\n'.join(lines) + '\n'
    md_path = os.path.join(OUT, STEM + '.md')
    with open(md_path, 'w', encoding='utf-8') as fh: fh.write(md)
    docx_path = os.path.join(OUT, STEM + '.docx')
    md_to_docx(md_path, docx_path, title=None)
    pdf_path = os.path.join(OUT, STEM + '.pdf')
    oldrep.to_pdf(docx_path, pdf_path)
    # copy figure into figures folder in OUT
    os.makedirs(os.path.join(OUT, 'figures'), exist_ok=True)
    shutil.copy2(fig, os.path.join(OUT, 'figures', os.path.basename(fig)))
    for d in (MIRROR, PERSONAL):
        os.makedirs(os.path.join(d, 'figures'), exist_ok=True)
        for p in [md_path, docx_path, pdf_path, fig, COMP, RESP,
                  os.path.join(OUT, 'r2_7h_wholeimage_vision_responses_20261222.csv')]:
            if os.path.exists(p):
                shutil.copy2(p, os.path.join(d, os.path.basename(p)))
        shutil.copy2(fig, os.path.join(d, 'figures', os.path.basename(fig)))
    print('saved', pdf_path)


if __name__ == '__main__':
    main()
