# -*- coding: utf-8 -*-
"""build_650_repeat3_report.py — short report for the NEWEST 650 nm repeat + the N-repeat
combined figure (generalised from build_650_repeat2_report.py, which was hard-wired to
"repeat 1 vs repeat 2").

Every number in the text and tables is read from the CSVs written by
plot_650_multirepeat.py (+ the raw ImageJ count tables for the Welch tests); nothing is
typed in by hand, so the report cannot drift away from the figures.

Usage
  python build_650_repeat3_report.py --figdir <figs> \
      --focus "repeat 3" \
      --counts "repeat 1=<...>/imagej_counts" --counts "repeat 2=<...>/imagej_counts_repeat2" \
      --counts "repeat 3=<...>/imagej_counts_repeat3" \
      --out "reports/repeat3_summary.pdf"
"""
from __future__ import annotations

import argparse
from datetime import date
import os

import numpy as np
import pandas as pd
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from scipy import stats

if __package__:
    from .repeat_reporting import paired_fields, repeat_dirs, repeat_summary, save_report, validate_keys, validate_sources, validate_table
else:
    from repeat_reporting import paired_fields, repeat_dirs, repeat_summary, save_report, validate_keys, validate_sources, validate_table

TIMES = ['3h', '5h', '7h', '24h']
AREAS = ['c', '1', '2']
AREA_LABEL = {'c': 'Control', '1': 'LIPSS', '2': 'Nanopillar'}


# ------------------------------------------------------------------ docx helpers
def add_bullets(doc, lines):
    for line in lines:
        doc.add_paragraph(line, style='List Bullet')


def add_note(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.font.size = Pt(8.5)
    r.italic = True
    r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    return p


def add_figure(doc, path, width_cm, caption):
    if os.path.isfile(path):
        doc.add_picture(path, width=Cm(width_cm))
        doc.paragraphs[-1].paragraph_format.keep_with_next = True
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    else:
        raise FileNotFoundError(path)
    add_note(doc, caption)


def grid_table(doc, header, rows, caption=None):
    if caption:
        doc.add_paragraph(caption, style='Heading 3')
    tb = doc.add_table(rows=1, cols=len(header))
    tb.style = 'Light Grid Accent 1'
    for i, h in enumerate(header):
        tb.rows[0].cells[i].text = h
    for row in rows:
        cells = tb.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = str(v)
    doc.add_paragraph()


def fmt_p(p):
    if p != p:
        return 'n/a'
    if p < 0.001:
        return '<0.001'
    return '%.3f' % p


# ------------------------------------------------------------------ data helpers
def load_counts(dirpath, sp_dir):
    p = os.path.join(dirpath, sp_dir, 'livedead_raw_counts.csv')
    if not os.path.isfile(p):
        return None
    return paired_fields(p)


def welch_rows(raw, sp, repeat_label):
    """Welch t (control vs each treated area) on live and total cells, per timepoint."""
    out = []
    if raw is None:
        return out
    for t in TIMES:
        c = raw[(raw.time == t) & (raw.area == 'c')]
        if len(c) < 2:
            out.append([t, 'n/a', 'control missing', '', ''])
            continue
        for ar in ('1', '2'):
            s = raw[(raw.time == t) & (raw.area == ar)]
            if len(s) < 2:
                continue
            ct, st_ = c['total'].astype(float), s['total'].astype(float)
            p_t = stats.ttest_ind(ct, st_, equal_var=False).pvalue
            cl, sl = c.dropna(subset=['live'])['live'].astype(float), s.dropna(subset=['live'])['live'].astype(float)
            p_l = stats.ttest_ind(cl, sl, equal_var=False).pvalue if len(cl) > 1 and len(sl) > 1 else np.nan
            out.append([t, AREA_LABEL[ar], '%.0f vs %.0f' % (ct.mean(), st_.mean()),
                        fmt_p(p_t), fmt_p(p_l)])
    return out


def aa_lookup(aa, label):
    out = {}
    col = '%s_AA%%' % label
    if col not in aa.columns:
        return out
    for _, r in aa.iterrows():
        v = r[col]
        if np.isfinite(v):
            out[(r['species'], r['time'], r['area'])] = float(v)
    return out


def aa_series(aa, sp, ar, label):
    lut = aa_lookup(aa, label)
    return [lut.get((sp, t, ar), np.nan) for t in TIMES]


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--figdir', required=True)
    ap.add_argument('--focus', default='repeat 3')
    ap.add_argument('--counts', action='append', default=[], help='"label=count dir"')
    ap.add_argument('--out', default='')
    ap.add_argument('--minpx', type=int, default=3)
    ap.add_argument('--date', default=date.today().strftime('%Y%m%d'))
    ap.add_argument('--no-pdf', action='store_true', help='Write DOCX without launching Word')
    a = ap.parse_args()
    if not 0 < a.minpx <= 500:
        ap.error('minpx must be between 1 and 500')
    fig = a.figdir
    focus = a.focus
    focus_tag = focus.replace(' ', '')
    label_map = repeat_dirs(a.counts) if a.counts else {}

    R = pd.read_csv(os.path.join(fig, '650nm_livedead_%s_summary.csv' % focus_tag),
                    encoding='utf-8-sig')
    validate_keys(R)
    AA = pd.read_csv(os.path.join(fig, '650nm_livedead_perrepeat_aa.csv'), encoding='utf-8-sig')
    AA['area'] = AA['area'].astype(str)     # the CSV round-trip turns '1'/'2' into ints
    R['area'] = R['area'].astype(str)
    est_path = os.path.join(fig, '650nm_control_inference.csv')
    if os.path.isfile(est_path):
        raise ValueError('Use measured controls, not an inferred-control export')
    repeats = [c.replace('_AA%', '') for c in AA.columns if c.endswith('_AA%')
               and c != 'combined_AA%']

    validate_table(AA, repeats)
    validate_sources(label_map.values(), a.minpx)
    if focus not in repeats or not set(label_map).issubset(repeats):
        raise ValueError('Requested repeat not in the comparison table')
    raws = {lb: {sp: load_counts(d, sp) for sp in ('E.coli', 'S.aureus')}
            for lb, d in label_map.items()}

    def rv(sp, t, ar, col):
        g = R[(R.species == sp) & (R.time == t) & (R.area == ar)]
        return float(g[col].iloc[0]) if len(g) else np.nan

    doc = Document()
    st = doc.styles['Normal']
    st.font.name = 'Calibri'
    st.font.size = Pt(10.5)

    doc.add_heading('650 nm textured stainless steel - bacterial LIVE/DEAD, %s' % focus, level=0)
    doc.add_paragraph('Combined with %s  |  report generated %s'
                      % (' + '.join(r for r in repeats if r != focus), a.date))

    doc.add_heading('1. Scope', level=1)
    doc.add_paragraph('The focal repeat is presented alongside the individual and combined '
                      'observations. Each contrast uses the control from its own repeat.')
    # 2 --------------------------------------------------------------
    doc.add_heading('2. Samples and counting rule', level=1)
    add_bullets(doc, [
        'One 650 nm coupon carries three areas: c = untreated control, 1 = LIPSS, '
        '2 = nanopillar (the treated areas sit a few micrometres below the control surface).',
        'ImageJ object-size interval: %d-500 px. Densities use the recorded 40x field '
        'area of 46 946.10 µm². The pixel calibration is provisional.' % a.minpx,
        'Viability of a condition = pooled live / (live + dead) over its available fields; '
        'anti-adhesion AA = (control count - treated count) / control count x 100, computed for total cells '
        '(live + dead) and separately for live cells.',
        'Fields are subsamples of a coupon. Each available repeat contributes one value '
        'with equal weight. Counts refer to objects in the selected size interval; merged '
        'objects can reduce the count relative to the number of attached cells.',
    ])

    # 3 --------------------------------------------------------------
    doc.add_heading('3. Figures', level=1)
    doc.add_paragraph('Every figure has the same two columns: left = live/dead density '
                      '(cells/cm2) with the pooled viability over each bar; right = the '
                      'anti-adhesion rate itself, (control count - treated count)/N_control x 100, for '
                      'total cells (solid bars) and live cells (pale bars). Positive = fewer cells '
                      'than the untreated control area of the same coupon, negative = more cells '
                      'than the control. Figures 1-3 are the individual repeats, Figure 4 is all '
                      'repeats pooled.')
    aa_files = [(r, '650nm_livedead_%s_AA.png' % r.replace(' ', '')) for r in repeats]
    aa_files.append(('combined', '650nm_livedead_combined_%s_AA.png'
                     % ''.join(r.replace('repeat', 'r').replace(' ', '') for r in repeats)))
    for k, (r, fn) in enumerate(aa_files, start=1):
        is_comb = r == 'combined'
        doc.add_heading('Figure %d - %s' % (k, 'all repeats combined' if is_comb else r), level=2)
        if is_comb:
            cap = ('Figure %d. Combined over %s. Bars on the right = mean of the per-repeat '
                   'anti-adhesion values (each repeat against its OWN control); empty circle / '
                   'square / triangle = the individual repeat values; error bars = SD across '
                   'repeats. The left panels show the mean density with the same per-repeat '
                   'markers.' % (k, ', '.join(repeats)))
        else:
            cap = ('Figure %d. %s. Left: live (green) + dead (red) density from the available fields, '
                   '%% over the stack = pooled viability. Right: anti-adhesion for total cells '
                   '(solid) and live cells (pale); error bars = delta-method SD of the field '
                   'means. Bars near zero mean no difference from the control.'
                   % (k, r))
        add_figure(doc, os.path.join(fig, fn), 16.4, cap)

    # 4 --------------------------------------------------------------
    doc.add_heading('4. Tables', level=1)
    for sp in ('E. coli', 'S. aureus'):
        rows = []
        for t in TIMES:
            row = [t.replace('h', ' h')]
            for ar in AREAS:
                v = rv(sp, t, ar, 'total_cm2') / 1e5
                row.append('%.1f' % v if np.isfinite(v) else '-')
            for ar in AREAS:
                v = rv(sp, t, ar, 'viability')
                row.append('-' if v != v else '%.0f%%' % v)
            rows.append(row)
        grid_table(doc, ['Time', 'Control', 'LIPSS', 'Nano', 'V. control', 'V. LIPSS', 'V. Nano'],
                   rows, caption='Table %s - %s, %s: total cells (x1e5 cells/cm2) and pooled '
                   'viability (V.) per area.' % ('4.1' if sp == 'E. coli' else '4.2', sp, focus))

    rows = []
    for sp in ('E. coli', 'S. aureus'):
        for ar, nm in (('1', 'LIPSS'), ('2', 'Nanopillar')):
            for t in TIMES:
                vals = [aa_lookup(AA, lb).get((sp, t, ar), np.nan) for lb in repeats]
                n, cval, csd, direction = repeat_summary(vals)
                rows.append([sp, t.replace('h', ' h'), nm]
                            + ['-' if v != v else '%+.0f%%' % v for v in vals]
                            + ['-' if cval != cval else '%+.0f%%' % cval,
                               '-' if csd != csd else '%.0f' % csd,
                               str(n), direction])
    grid_table(doc, ['Organism', 'Time', 'Area'] + repeats + ['mean', 'SD', 'n', 'sign check'],
               rows, caption='Table 4.3 - anti-adhesion on total cells, per repeat and combined. '
               'Positive = fewer cells than the control. Sign check compares the %d repeats '
               'using unrounded values; consistent requires n >= 2, all above +5 %% or all below -5 %%.' % len(repeats))

    if focus in raws:
        for sp, sp_dir in (('E. coli', 'E.coli'), ('S. aureus', 'S.aureus')):
            fields = raws[focus].get(sp_dir)
            if fields is not None:
                used = aa_lookup(AA, focus)
                mask = [(ar == 'c' or (sp, t, ar) in used) for t, ar in zip(fields.time, fields.area)]
                fields = fields.loc[mask]
            rows = welch_rows(fields, sp, focus)
            if rows:
                grid_table(doc, ['Time', 'Area', 'mean total (ctrl vs treated)', 'Welch p (total)',
                                 'Welch p (live)'], rows,
                           caption='Table %s - %s, %s: Welch t-test control vs treated '
                           '(uncorrected; within-repeat fields).'
                           % ('4.4' if sp == 'E. coli' else '4.5', sp, focus))

    # 5 --------------------------------------------------------------
    doc.add_heading('5. Findings', level=1)

    def series(sp, ar, lb):
        return aa_series(AA, sp, ar, lb)

    L = []
    for sp in ('E. coli', 'S. aureus'):
        for ar, nm in (('1', 'LIPSS'), ('2', 'nanopillar')):
            per = []
            for lb in repeats:
                per.append('%s %s' % (lb.replace('repeat ', 'R'),
                                      ', '.join('-' if v != v else '%+.0f%%' % v
                                                for v in series(sp, ar, lb))))
            results = [repeat_summary(series(sp, ar, lb)[ti] for lb in repeats)
                       for ti in range(len(TIMES))]
            comb = [r.mean for r in results]
            verdict = '; '.join('%s: %s (n = %d)' % (t, r.direction, r.n)
                                for t, r in zip(TIMES, results))
            L.append('%s %s, total-cell anti-adhesion at 3/5/7/24 h: %s; mean of the per-repeat '
                     'AA values %s - %s.'
                     % (sp, nm, '; '.join(per),
                        ', '.join('-' if v != v else '%+.0f%%' % v for v in comb), verdict))
    add_bullets(doc, L)

    doc.add_heading('6. Quality control and limitations', level=1)
    doc.add_paragraph('Field contrasts within one observation session do not measure '
                      'variation across independently treated coupons.')

    save_report(doc, fig, '650nm_%s_report_%s.docx' % (focus_tag, a.date), a)


if __name__ == '__main__':
    main()
