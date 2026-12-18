# -*- coding: utf-8 -*-
"""build_fumehood20_clump_note.py — 7 h 绿通道连片分峰计数: 图 + 简短说明文档 (md -> docx -> pdf)

读取 imagej_counts_min3/clump_split_counts.csv + clump_split_summary.csv + livedead_raw_counts.csv
输出: <DS>/figures/clump_split_min3.png
      <DS>/fumehood20_clump_split_note_20261218_min3.md/.docx/.pdf
      Ruinong_Pan_Personal/LIVE-DEAD_fumehood20_repeat1_20261218/ (副本)
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/build_fumehood20_clump_note.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from md_to_docx import md_to_docx  # noqa: E402

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
OUT = os.path.join(DS, 'imagej_counts_min3')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218_min3'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_repeat1_20261218')
STAMP = '20261218'
SFX = '_min3'
ORDER = ['3h', '5h', '7h']
LAB = {'3h': '3 h', '5h': '5 h', '7h': '7 h'}
K_CM2 = 1e8 / 46946.10


def make_fig(df, summ):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.4),
                                   gridspec_kw=dict(width_ratios=[1.15, 1.6], wspace=0.25))
    x = np.arange(len(ORDER))
    a = [df[df.time == t].n_small_3_500.sum() for t in ORDER]
    b = [df[df.time == t].hybrid_p40.sum() for t in ORDER]
    ax1.bar(x - 0.19, a, width=0.36, color='#7f7f7f', edgecolor='black', linewidth=0.6,
            label='Connected components, 3–500 px')
    ax1.bar(x + 0.19, b, width=0.36, color='#1f77b4', edgecolor='black', linewidth=0.6,
            label='Clump-split (maxima in >500 px objects)')
    for i in range(len(x)):
        ax1.text(x[i], max(a[i], b[i]) * 1.02, f'+{(b[i] / a[i] - 1) * 100:.0f}%',
                 ha='center', va='bottom', fontsize=8.5)
    ax1.set_xticks(x)
    ax1.set_xticklabels([LAB[t] for t in ORDER])
    ax1.set_ylabel('Live (green) objects, sum over fields')
    ax1.set_title('Live count by time point', fontsize=10.5)
    ax1.legend(fontsize=7.6, loc='upper left', frameon=False)
    ax1.set_ylim(0, max(b) * 1.18)
    ax1.set_axisbelow(True)
    ax1.yaxis.grid(True, ls=':', lw=0.6, color='0.75')

    g7 = df[df.time == '7h'].sort_values('field')
    xx = np.arange(len(g7))
    ax2.bar(xx - 0.19, g7.n_small_3_500, width=0.36, color='#7f7f7f', edgecolor='black',
            linewidth=0.6, label='Connected components, 3–500 px')
    ax2.bar(xx + 0.19, g7.hybrid_p40, width=0.36, color='#1f77b4', edgecolor='black',
            linewidth=0.6, label='Clump-split')
    for i, (_, r) in enumerate(g7.iterrows()):
        ax2.text(i, max(r.n_small_3_500, r.hybrid_p40) + 15,
                 f"+{(r.hybrid_p40 / r.n_small_3_500 - 1) * 100:.0f}%", ha='center', va='bottom',
                 fontsize=7.6)
    ax2.set_xticks(xx)
    ax2.set_xticklabels([f'field {int(f)}' for f in g7.field], fontsize=9)
    ax2.set_ylabel('Live (green) objects per field')
    ax2.set_title('7 h green channel, per field', fontsize=10.5)
    ax2.legend(fontsize=7.6, loc='upper right', frameon=False)
    ax2.set_ylim(0, g7.hybrid_p40.max() * 1.22)
    ax2.set_axisbelow(True)
    ax2.yaxis.grid(True, ls=':', lw=0.6, color='0.75')

    fig.text(0.5, 0.015,
             '316L polished control, fume-hood 20 min staining, repeat 1 (18 Dec 2026) · ImageJ 1.54: '
             'threshold = background mode + 40; connected regions of ≥3 px; regions >500 px split by Find Maxima '
             '(prominence 40)\nclump-split count = (components 3–500 px) + (maxima inside components >500 px)',
             ha='center', va='bottom', fontsize=7.3, color='0.35')
    fig.subplots_adjust(left=0.075, right=0.985, top=0.90, bottom=0.22)
    out = os.path.join(DS, 'figures', 'clump_split_min3.png')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=200)
    os.makedirs(MIRROR, exist_ok=True)
    fig.savefig(os.path.join(MIRROR, 'clump_split_min3.png'), dpi=200)
    return out


def main():
    df = pd.read_csv(os.path.join(OUT, 'clump_split_counts.csv'))
    summ = pd.read_csv(os.path.join(OUT, 'clump_split_summary.csv'))
    raw = pd.read_csv(os.path.join(OUT, 'livedead_raw_counts.csv'))
    m = df.merge(raw[['time', 'field', 'live', 'dead']], on=['time', 'field'])
    m['hyb_total'] = m.hybrid_p40 + m.dead
    m['hyb_mort'] = m.dead / m.hyb_total * 100

    fig = make_fig(df, summ)

    S = {r.time: r for _, r in summ.iterrows()}
    derived = []
    for t in ORDER:
        g = m[m.time == t]
        derived.append(dict(time=t, live=int(g.hybrid_p40.sum()), dead=int(g.dead.sum()),
                            mort=g.dead.sum() / g.hyb_total.sum() * 100,
                            viab=g.hybrid_p40.sum() / g.hyb_total.sum() * 100,
                            dens=g.hyb_total.mean() * K_CM2 / 1e6,
                            fmort=g.hyb_mort.mean(), fmort_sd=g.hyb_mort.std(ddof=1)))
    D = {r['time']: r for r in derived}

    from scipy import stats
    pw = {}
    for a_, b_ in (('3h', '5h'), ('5h', '7h'), ('3h', '7h')):
        A, B = m[m.time == a_], m[m.time == b_]
        pw[(a_, b_)] = (stats.ttest_ind(A.hyb_total, B.hyb_total, equal_var=False).pvalue,
                        stats.ttest_ind(A.hyb_mort, B.hyb_mort, equal_var=False).pvalue)

    L = []
    A = L.append
    A('# Counting bacteria inside connected green patches — clump-split live counts')
    A('')
    A('## 316L polished control, fume-hood 20 min staining, repeat 1 — supplementary note, 18 December 2026')
    A('')
    A('---')
    A('')
    A('## 0. What this note addresses')
    A('')
    A('In the green (SYTO 9, live) channel at 7 h many bacteria lie in connected patches. With the '
      'threshold used for counting (background mode + 40 grey levels), 300 569 of the green foreground '
      'pixels at 7 h (in 175 regions larger than 500 px) form such patches, against 44 357 px (42 regions) '
      'at 3 h and 130 057 px (91 regions) at 5 h. The standard count treats a connected region of '
      '3–500 px as one object and does not count regions over 500 px, so the live count at 7 h is a '
      'lower bound. This note counts the brightness maxima inside those large regions.')
    A('')
    A('## 1. Definition of the clump-split count')
    A('')
    A('Threshold and connectivity are the same as in the standard count: histogram mode + 40 grey levels, '
      '8-connected regions.')
    A('')
    A('* Each connected region of **3–500 px** is counted as **one** object (same as the standard count).')
    A('* Each connected region **larger than 500 px** is replaced by the number of **brightness maxima** '
      'inside it, found with ImageJ `Find Maxima` at prominence 40 grey levels. Maxima that fall outside '
      'the region, or inside a 3–500 px region, are ignored.')
    A('* **Clump-split count** = number of 3–500 px regions + number of maxima inside the regions >500 px.')
    A('')
    A('The same calculation at prominence 30 and 50 grey levels is reported as the sensitivity range. '
      'A binary watershed of the thresholded image (ImageJ `Watershed`) left most of these regions '
      'unsplit because they are joined by a diffuse halo rather than by a narrow neck.')
    A('')
    A('## 2. Result')
    A('')
    A('| Time point | Fields | 3–500 px regions | Regions >500 px | Clump-split count (prominence 40) | Prominence 30–50 range | Change vs 3–500 px count |')
    A('|---|---|---|---|---|---|---|')
    for t in ORDER:
        s = S[t]
        A(f"| {LAB[t]} | {int(s.n_fields)} | {int(s.n_small_3_500)} | {int(s.n_big_gt500)} | "
          f"{int(s.hybrid_p40)} | {int(s.hybrid_p50)}–{int(s.hybrid_p30)} | +{s.increase_pct:.1f} % |")
    A('')
    A('At 3 h and 5 h the clump-split count is within 7–9 % of the 3–500 px count. At 7 h it is '
      '**3 885 instead of 2 757 (+40.9 %)**, and the result changes little with prominence '
      '(3 771–4 005, ±3 %).')
    A('')
    A('![Figure 1 — left: live (green) count per time point, connected components 3–500 px (grey) versus '
      'clump-split count (blue); right: the six 7 h fields.](figures/clump_split_min3.png)')
    A('')
    A('| Time point | Clump-split live | Dead (3–500 px) | Mortality, pooled (%) | Viability, pooled (%) | Total density (×10⁶ cells cm⁻²) |')
    A('|---|---|---|---|---|---|')
    for t in ORDER:
        d = D[t]
        A(f"| {LAB[t]} | {d['live']} | {d['dead']} | {d['mort']:.1f} | {d['viab']:.1f} | {d['dens']:.2f} |")
    A('')
    A(f"With the clump-split live count the 7 h pooled mortality is {D['7h']['mort']:.1f} % "
      f"(standard count: 22.7 %) and pooled viability {D['7h']['viab']:.1f} % (standard: 77.3 %); "
      f"total density {D['7h']['dens']:.2f} × 10⁶ cells cm⁻² (standard: 1.27). "
      f"At field level the 3 h vs 7 h difference in dead fraction is p = {pw[('3h','7h')][1]:.2f} "
      f"(3 h vs 5 h p = {pw[('3h','5h')][1]:.2f}; 5 h vs 7 h p = {pw[('5h','7h')][1]:.2f}), "
      f"with one coupon per time point.")
    A('')
    A('## 3. Per-field values')
    A('')
    A('| Time point | Field | 3–500 px count | >500 px regions | Maxima in >500 px regions | Clump-split count |')
    A('|---|---|---|---|---|---|')
    for _, r in df.iterrows():
        A(f"| {LAB[r.time]} | {int(r.field)} | {int(r.n_small_3_500)} | {int(r.n_big_gt500)} | "
          f"{int(r.in_big_p40)} | {int(r.hybrid_p40)} |")
    A('')
    A('## 4. What the number is, and its limits')
    A('')
    A('* A maximum is a brightness peak, not a verified cell. Two cells that overlap so closely that they '
      'share one brightness peak are counted once; an elongated cell with two bright nodes can give two peaks.')
    A('* Only regions >500 px are split. A 3–500 px region that contains two touching cells is still '
      'counted once, so the clump-split count is conservative for small clumps.')
    A('* Prominence 40 is a fixed setting; the prominence 30–50 range is given in the table.')
    A('* The dead count is the standard 3–500 px count of the red channel (pooled dead 733 / 666 / 811 at '
      '3 / 5 / 7 h).')
    A('* One coupon per time point; the fields are sub-samples of that coupon and not independent replicates.')
    A('')

    md = '\n'.join(L)
    md_path = os.path.join(DS, f'fumehood20_clump_split_note_{STAMP}{SFX}.md')
    with open(md_path, 'w', encoding='utf-8') as fh:
        fh.write(md)

    docx_path = os.path.join(DS, f'fumehood20_clump_split_note_{STAMP}{SFX}.docx')
    md_to_docx(md_path, docx_path, title=None)

    try:
        from docx import Document
        d = Document(docx_path)
        for par in d.paragraphs:
            if par.text.strip() == '3. Per-field values':
                par.paragraph_format.page_break_before = True
        d.save(docx_path)
    except Exception as exc:  # pragma: no cover
        print('!! heading break fix failed:', exc)

    pdf_path = os.path.join(DS, f'fumehood20_clump_split_note_{STAMP}{SFX}.pdf')
    try:
        import win32com.client as win32
        tmpdir = os.path.join(tempfile.gettempdir(), 'fumehood20_docx')
        os.makedirs(tmpdir, exist_ok=True)
        tmp_docx = os.path.join(tmpdir, 'note.docx')
        tmp_pdf = os.path.join(tmpdir, 'note.pdf')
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

    os.makedirs(PERSONAL, exist_ok=True)
    for p in (md_path, docx_path, pdf_path, fig):
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(MIRROR, os.path.basename(p)))
            shutil.copy2(p, os.path.join(PERSONAL, os.path.basename(p)))
    os.makedirs(os.path.join(PERSONAL, 'figures'), exist_ok=True)
    shutil.copy2(fig, os.path.join(PERSONAL, 'figures', os.path.basename(fig)))
    print('done')


if __name__ == '__main__':
    main()
