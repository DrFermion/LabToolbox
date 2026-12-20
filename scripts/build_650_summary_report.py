# -*- coding: utf-8 -*-
"""build_650_summary_report.py — one consolidated 650 nm LIVE/DEAD report covering
every repeat (1, 2, 3) plus the combined picture, for the whole set.

Everything numeric is read from the CSVs written by plot_650_multirepeat.py and from the
raw ImageJ count tables (for the Welch tests), so the report cannot disagree with the
figures.

Usage
  python build_650_summary_report.py --figdir <figs> \
      --rep "repeat 1=<imagej_counts>" --rep "repeat 2=<imagej_counts_repeat2>" \
      --rep "repeat 3=<imagej_counts_repeat3>" \
      --out "reports/summary_report.pdf"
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
    from .repeat_reporting import (check_exclusions, evidence_label, exclusion_path, paired_fields,
                                   repeat_dirs, repeat_summary, save_report, sensitivity_summary,
                                   validate_keys, validate_sources, validate_table)
else:
    from repeat_reporting import (check_exclusions, evidence_label, exclusion_path, paired_fields,
                                  repeat_dirs, repeat_summary, save_report, sensitivity_summary,
                                  validate_keys, validate_sources, validate_table)

TIMES = ['3h', '5h', '7h', '24h']
AREAS = ['c', '1', '2']
AREA_LABEL = {'c': 'Control', '1': 'LIPSS', '2': 'Nanopillar'}
SP_DIR = {'E. coli': 'E.coli', 'S. aureus': 'S.aureus'}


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


def add_figure(doc, path, width_cm, caption):
    if os.path.isfile(path):
        doc.add_picture(path, width=Cm(width_cm))
        doc.paragraphs[-1].paragraph_format.keep_with_next = True
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    else:
        raise FileNotFoundError(path)
    add_note(doc, caption)


def grid_table(doc, header, rows, caption=None, fontsize=8):
    if caption:
        doc.add_paragraph(caption, style='Heading 3')
    tb = doc.add_table(rows=1, cols=len(header))
    tb.style = 'Light Grid Accent 1'
    for i, h in enumerate(header):
        cell = tb.rows[0].cells[i]
        cell.text = ''
        run = cell.paragraphs[0].add_run(str(h))
        run.bold = True
        run.font.size = Pt(fontsize)
    for row in rows:
        cells = tb.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ''
            run = cells[i].paragraphs[0].add_run(str(v))
            run.font.size = Pt(fontsize)
    doc.add_paragraph()


def fmt_p(p):
    if p != p:
        return 'n/a'
    if p < 0.001:
        return '<0.001'
    return '%.3f' % p


# ------------------------------------------------------------------ data helpers
def load_counts(dirpath, sp):
    p = os.path.join(dirpath, SP_DIR[sp], 'livedead_raw_counts.csv')
    if not os.path.isfile(p):
        return None
    return paired_fields(p)


def welch(raw, t, area, col='total'):
    if raw is None:
        return np.nan
    c = raw[(raw.time == t) & (raw.area == 'c')][col].astype(float)
    s = raw[(raw.time == t) & (raw.area == area)][col].astype(float)
    if len(c) < 2 or len(s) < 2:
        return np.nan
    return float(stats.ttest_ind(c, s, equal_var=False).pvalue)

# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--figdir', required=True)
    ap.add_argument('--rep', action='append', default=[], help='"label=count dir"')
    ap.add_argument('--out', default='')
    ap.add_argument('--date', default=date.today().strftime('%Y%m%d'))
    ap.add_argument('--minpx', type=int, default=3,
                    help='minimum particle size used in the counting run')

    ap.add_argument('--exclusions', default='',
                    help='exclusion registry CSV (default <figdir>/650nm_exclusions_<date>.csv)')
    ap.add_argument('--no-pdf', action='store_true', help='Write DOCX without launching Word')
    a = ap.parse_args()
    if not 0 < a.minpx <= 500:
        ap.error('minpx must be between 1 and 500')
    fig = a.figdir
    dirs = repeat_dirs(a.rep)
    labels = list(dirs)
    validate_sources(dirs.values(), a.minpx, a.exclusions)
    if os.path.isfile(os.path.join(fig, '650nm_control_inference.csv')):
        raise ValueError('Use measured controls, not an inferred-control export')

    R = {lb: pd.read_csv(os.path.join(fig, '650nm_livedead_%s_summary.csv'
                                      % lb.replace(' ', '')), encoding='utf-8-sig')
         for lb in labels}
    for density in R.values():
        validate_keys(density)
        density['area'] = density['area'].astype(str)
    AA = pd.read_csv(os.path.join(fig, '650nm_livedead_perrepeat_aa.csv'), encoding='utf-8-sig')
    AA['area'] = AA['area'].astype(str)
    validate_table(AA, labels)
    excl_path = exclusion_path(fig, a.exclusions, a.date)
    EX = (pd.read_csv(excl_path, encoding='utf-8-sig') if os.path.isfile(excl_path)
          else pd.DataFrame(columns=['level', 'repeat', 'species', 'time', 'area', 'issue',
                                     'detail', 'evidence']))
    EX = EX[EX['repeat'].isin(labels)].copy()
    check_exclusions(AA, EX, labels)
    raws = {lb: {sp: load_counts(d, sp) for sp in ('E. coli', 'S. aureus')}
            for lb, d in dirs.items()}

    # how many condition groups / AA values each excluded entry removes
    grp = []
    for _, r in EX.iterrows():
        area = '' if pd.isna(r['area']) else str(r['area'])
        try:
            area = str(int(float(area))) if area not in ('', 'c') else area
        except ValueError:
            pass
        if area:
            grp.append(dict(n_grp=1, n_aa=1))
        else:
            grp.append(dict(n_grp=3, n_aa=2))

    # how many fields the objective field-level screen flagged (retained, not removed)
    # A neighbouring screen from a different version is not evidence for this run.
    n_field_flags = 'not recorded'
    screen = os.path.join(os.path.dirname(excl_path), os.path.basename(excl_path).replace(
        '650nm_exclusions_', '650nm_exclusion_screen_'))
    if screen != excl_path and os.path.isfile(screen):
        sc = pd.read_csv(screen, encoding='utf-8-sig')
        n_field_flags = int(((sc['rule'] == 'field') & sc['repeat'].isin(labels)).sum())

    def is_excluded(lb, sp, t, ar):
        """True when the exclusion registry removes this (repeat, species, time, area)."""
        if not len(EX):
            return False
        ex_area = (EX['area'].astype('string').fillna('')
                   .str.replace(r'\.0$', '', regex=True).str.strip())
        m = ((EX['repeat'].astype(str).str.strip() == lb) &
             (EX['species'].astype(str).str.strip() == sp) &
             (EX['time'].astype(str).str.strip() == t) &
             ((ex_area == '') | (ex_area == str(ar))))
        return bool(m.any())

    def rv(lb, sp, t, ar, col):
        df = R[lb]
        g = df[(df.species == sp) & (df.time == t) & (df.area == ar)]
        return float(g[col].iloc[0]) if len(g) else np.nan

    def aav(sp, t, ar, lb, live=False):
        col = '%s_AAlive%%' % lb if live else '%s_AA%%' % lb
        g = AA[(AA.species == sp) & (AA.time == t) & (AA.area == ar)]
        if not len(g) or col not in g.columns:
            return np.nan
        v = g[col].iloc[0]
        return float(v) if np.isfinite(v) else np.nan

    doc = Document()
    doc.styles['Normal'].font.name = 'Calibri'
    doc.styles['Normal'].font.size = Pt(10.5)

    doc.add_heading('650 nm laser-textured stainless steel - bacterial LIVE/DEAD assay', level=0)
    doc.add_paragraph('Consolidated report over %d repeats (%s), generated %s'
                      % (len(labels), ', '.join(labels), a.date))

    # ---------------------------------------------------------------- 1. summary
    doc.add_heading('1. Summary', level=1)
    # values used in the prose, all computed
    rows_consist = []
    for sp in ('E. coli', 'S. aureus'):
        for ar, nm in (('1', 'LIPSS'), ('2', 'Nanopillar')):
            for t in TIMES:
                vals = [aav(sp, t, ar, lb) for lb in labels]
                n, mv, sdv, direction = repeat_summary(vals)
                rows_consist.append(dict(species=sp, area=nm, time=t, mean=mv, sd=sdv,
                                         direction=direction, n=n))
    cons = pd.DataFrame(rows_consist)

    # largest repeat-to-repeat spread of one and the same condition (total density)
    batch_ratio = None
    for sp in ('E. coli', 'S. aureus'):
        for t in TIMES:
            for ar in AREAS:
                v = [rv(lb, sp, t, ar, 'total_cm2') for lb in labels]
                v = [x for x in v if np.isfinite(x) and x > 0]
                if len(v) > 1:
                    batch_ratio = max(batch_ratio or 1, max(v) / min(v))

    def cond_line(sp, nm):
        d = cons[(cons.species == sp) & (cons.area == nm)]
        return '%s / %s: %s.' % (sp, nm, '; '.join(
            '%s: %s (n = %d)' % (r.time, r.direction, r.n) for r in d.itertuples()))

    agreed = cons[cons.direction == 'consistent']
    add_bullets(doc, [
        'Anti-adhesion (AA) compares each treated area with its own control. A positive '
        'value indicates fewer counted objects. The summary below uses total counts.',
        'Direction is consistent in %d of %d conditions: %s. At least two measured '
        'repeats are required and all included values exceed +5 %% or all '
        'are below -5 %%. The check uses unrounded values.'
        % (len(agreed), len(cons), '; '.join('%s %s at %s (%+.1f %%, SD %.1f pp, n = %d)'
                                             % (r.species, r.area, r.time, r['mean'], r.sd, r.n)
                                             for _, r in agreed.iterrows()) or 'none'),
        'Opposite signs outside the neutral interval: %d. Neutral observations without '
        'opposing values outside that interval: %d. Fewer than two measurements: %d.'
        % ((cons.direction == 'opposite').sum(), (cons.direction == 'neutral present').sum(),
           (cons.n < 2).sum()),
        'The registry lists %d exclusions. Direction describes only the retained observations; '
        'it does not test an effect or establish independence of the repeats.' % len(EX),
    ])

    # ---------------------------------------------------------------- 2. methods
    doc.add_heading('2. Samples, counting and statistics', level=1)
    add_bullets(doc, [
        'Coupon: 650 nm laser-textured stainless steel, one coupon per condition per repeat, '
        'three areas per coupon - c = untreated control, 1 = LIPSS, 2 = nanopillar (the treated '
        'areas sit a few micrometres below the control surface).',
        'Four coupons rotate through the four exposure times, one place per repeat '
        '(repeat 1: 1,2,3,4; repeat 2: 2,3,4,1; repeat 3: 3,4,1,2; repeat 4: 4,1,2,3), so a coupon '
        'is imaged at a different timepoint in each repeat. With four repeats the coupon x '
        'timepoint plan forms a 4x4 Latin square. Not all planned contrasts are observed.',
        'E. coli and S. aureus were recorded at 3, 5, 7 and 24 h. The plan was five '
        'paired fields per area. Missing channels are not counted as zeros.',
        'ImageJ object-size interval: %d-500 px. Densities use the recorded 40x field '
        'area of 46 946.10 µm². The pixel calibration is provisional.' % a.minpx,
        'Viability = pooled live / (live + dead) over the available fields of a condition. '
        'Anti-adhesion = (control count - treated count) / control count x 100, computed for total cells '
        '(live + dead) and for live cells separately.',
        'Each retained repeat contributes one AA value with equal weight. Across-repeat '
        'SD is given for n >= 2; pp denotes percentage points. The per-repeat Welch '
        'p-values are unadjusted field comparisons, not tests of a repeat-level effect.',
        'Nothing is borrowed or estimated across repeats: a data point is either measured with '
        'its own control or it is absent from the primary analysis. The excluded points are listed '
        'in section 2.1 and marked with a grey dashed "EXCLUDED" box in the figures.',
    ])

    doc.add_heading('2.1 Observations excluded from the primary analysis', level=1)
    if len(EX):
        exrows, reasons = [], []
        n_grp, n_aa = 0, 0
        for _, r in EX.iterrows():
            area = '' if pd.isna(r['area']) else str(r['area'])
            try:
                area = str(int(float(area))) if area not in ('', 'c') else area
            except ValueError:
                pass
            if area:
                n_grp += 1
                n_aa += 1
            else:
                n_grp += 3
                n_aa += 2
            exrows.append([r['repeat'], r['time'], r['species'],
                           'whole timepoint' if not area else AREA_LABEL.get(area, area),
                           r['issue']])
            reasons.append('%s, %s, %s: %s (%s)'
                           % (r['repeat'], r['time'], r['species'], r['detail'], evidence_label(r['evidence'])))
        add_note(doc, 'Table 2.1 - every point removed from this analysis. "Whole timepoint" = '
                      'the control and both treated areas removed together, so no anti-adhesion '
                      'can be formed. Reasons and evidence follow.')
        tb = doc.add_table(rows=1, cols=5)
        tb.style = 'Light Grid Accent 1'
        for i, h in enumerate(['Run', 'Incubation point', 'Organism', 'Area', 'Issue']):
            cell = tb.rows[0].cells[i]
            cell.text = ''
            run = cell.paragraphs[0].add_run(h)
            run.bold = True
            run.font.size = Pt(8)
        for row in exrows:
            cells = tb.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ''
                run = cells[i].paragraphs[0].add_run(str(v))
                run.font.size = Pt(8)
        doc.add_paragraph()
        add_bullets(doc, reasons)
        add_bullets(doc, [
            'Documented acquisition or control problems are distinguished from exclusions '
            'based on observed AA. Fields retained for inspection by the field screen: %s.'
            % n_field_flags,
            'Exclusions: %d of the %d condition groups (2 organisms x 4 timepoints x 3 '
            'areas x %d runs) are excluded; %d of the %d total-count contrasts are omitted '
            'from the primary analysis.'
            % (int(sum(q['n_grp'] for q in grp)), 2 * 4 * 3 * len(labels), len(labels),
               int(sum(q['n_aa'] for q in grp)), 2 * 4 * 2 * len(labels)),
        ])
    else:
        doc.add_paragraph('No exclusions were applied.')

    # ---------------------------------------------------------------- 3. figures
    doc.add_heading('3. Figures', level=1)
    doc.add_paragraph('Each figure has the same two columns: left = live/dead density with the '
                      'pooled viability over each bar; right = the anti-adhesion rate itself for '
                      'total cells (solid) and live cells (pale). Positive = fewer cells than the '
                      'untreated control area of the same coupon, negative = more cells than the '
                      'control.')
    figs = [(lb, '650nm_livedead_%s_AA.png' % lb.replace(' ', '')) for lb in labels]
    figs.append(('combined', '650nm_livedead_combined_%s_AA.png'
                 % ''.join(lb.replace('repeat', 'r').replace(' ', '') for lb in labels)))
    for k, (lb, fn) in enumerate(figs, start=1):
        is_comb = lb == 'combined'
        doc.add_heading('Figure %d - %s' % (k, 'all repeats combined' if is_comb else lb), level=2)
        if is_comb:
            cap = ('Figure %d. Combined over %s. Right-hand bars = mean of the per-repeat '
                   'anti-adhesion values (each repeat against its own control); empty circle / '
                   'square / triangle = the individual repeat values; error bars = SD across '
                   'repeats; grey x markers are the per-repeat values removed by the registry '
                   '(shown, never pooled). The pooled values use only the points that survive '
                   'Table 2.1. The number of contributing repeats is given for each endpoint.'
                   % (k, ', '.join(labels)))
        else:
            cap = ('Figure %d. %s. Left: live (green) + dead (red) density from the available fields; '
                   '%% over the stack = pooled viability. Right: anti-adhesion for total cells '
                   '(solid) and live cells (pale); error bars = delta-method SD of the field '
                   'means. A grey hatched bar tagged EXCLUDED is a point removed from the '
                   'analysis: plotted with its measured value for completeness, but not used in '
                   'any statistic; where the control itself is unusable the slot is shown as a '
                   'dashed EXCLUDED box instead.' % (k, lb))
            mine = EX[EX['repeat'] == lb] if len(EX) else EX
            if len(mine):
                bits = []
                for _, r in mine.iterrows():
                    area = '' if pd.isna(r['area']) else str(r['area'])
                    try:
                        area = str(int(float(area))) if area not in ('', 'c') else area
                    except ValueError:
                        pass
                    bits.append('%s %s %s (%s)'
                                % (r['time'], r['species'],
                                   'whole timepoint' if not area else AREA_LABEL.get(area, area),
                                   r['issue']))
                cap += ' Excluded here: ' + '; '.join(bits) + '.'
        add_figure(doc, os.path.join(fig, fn), 16.4, cap)

    # ---------------------------------------------------------------- 4. tables
    doc.add_heading('4. Tables', level=1)

    for sp in ('E. coli', 'S. aureus'):
        hdr = ['Time']
        for lb in labels:
            hdr += ['%s c' % lb.replace('repeat ', 'R'), 'LIPSS', 'Nano']
        rows = []
        for t in TIMES:
            row = [t.replace('h', ' h')]
            for lb in labels:
                for ar in AREAS:
                    v = rv(lb, sp, t, ar, 'total_cm2') / 1e5
                    row.append('-' if not np.isfinite(v) else '%.1f' % v)
            rows.append(row)
        grid_table(doc, hdr, rows,
                   caption='Table 4.%d - %s: total cells (live + dead, x1e5 cells/cm2) per repeat '
                   'and area.' % (1 if sp == 'E. coli' else 3, sp))

        rows = []
        for t in TIMES:
            row = [t.replace('h', ' h')]
            for lb in labels:
                for ar in AREAS:
                    v = rv(lb, sp, t, ar, 'viability')
                    row.append('-' if not np.isfinite(v) else '%.0f%%' % v)
            rows.append(row)
        grid_table(doc, hdr, rows,
                   caption='Table 4.%d - %s: pooled viability (live / (live + dead)) per repeat '
                   'and area.' % (2 if sp == 'E. coli' else 4, sp))

    for live, tag, num in ((False, 'total cells', 5), (True, 'live cells', 6)):
        rows = []
        for sp in ('E. coli', 'S. aureus'):
            for ar, nm in (('1', 'LIPSS'), ('2', 'Nanopillar')):
                for t in TIMES:
                    vals = [aav(sp, t, ar, lb, live=live) for lb in labels]
                    n_ok, mv, sdv, check = repeat_summary(vals)
                    rows.append([sp, t.replace('h', ' h'), nm]
                                + ['-' if not np.isfinite(v) else '%+.0f%%' % v for v in vals]
                                + ['-' if not np.isfinite(mv) else '%+.0f%%' % mv,
                                   '-' if not np.isfinite(sdv) else '%.0f' % sdv,
                                   str(n_ok), check])
        grid_table(doc, ['Organism', 'Time', 'Area'] + labels + ['mean', 'SD', 'n', 'sign check'],
                   rows, caption='Table 4.%d - anti-adhesion on %s, per repeat and pooled. '
                   '"-" = that point is excluded (see Table 2.1). n = number of repeats that '
                   'contribute. Positive = fewer cells than the control of the same repeat; the '
                   'sign check requires n >= 2 and all values above +5 %% or all below -5 %%.' % (num, tag), fontsize=7.5)

    rows = []
    for sp in ('E. coli', 'S. aureus'):
        for ar, nm in (('1', 'LIPSS'), ('2', 'Nanopillar')):
            for t in TIMES:
                ps = [np.nan if is_excluded(lb, sp, t, ar)
                      else welch(raws[lb].get(sp), t, ar) for lb in labels]
                vals = [aav(sp, t, ar, lb) for lb in labels]
                mv = repeat_summary(vals).mean
                rows.append([sp, t.replace('h', ' h'), nm]
                            + [fmt_p(p) for p in ps]
                            + ['%d/%d' % (sum(1 for p in ps if np.isfinite(p) and p < 0.05),
                                          sum(1 for p in ps if np.isfinite(p))),
                               '-' if not np.isfinite(mv) else '%+.0f%%' % mv])
    grid_table(doc, ['Organism', 'Time', 'Area'] + ['p %s' % lb for lb in labels]
               + ['p<0.05', 'AA mean'],
               rows, caption='Table 4.7 - Welch t-test on total cells, control vs treated, per '
               'repeat (uncorrected, within-repeat fields); last columns = how many repeats reached '
               'p < 0.05 (out of the repeats with a valid comparison) and the pooled '
               'anti-adhesion. A direction-consistent condition can still '
               'be non-significant within an individual repeat, because the field-to-field SD is '
               'large relative to the effect.', fontsize=7.5)

    # ---------------------------------------------------------------- 5. consistency
    doc.add_heading('5. Repeat consistency and coupon effects', level=1)
    add_bullets(doc, [cond_line(sp, nm) for sp in ('E. coli', 'S. aureus')
                      for nm in ('LIPSS', 'Nanopillar')])

    count, strict, beyond = sensitivity_summary(AA, labels, EX, raws)
    if count:
        doc.add_paragraph(
            'Sensitivity to the response screen. Restoring %d flagged contrasts while keeping '
            'the documented exclusions gives the following counts (n >= 2): one strict sign, %d; '
            'all values beyond the same 5 %% threshold, %d. The main tables and plots use '
            'the original exclusions.' % (count, strict, beyond))

    # coupon Latin-square result (written by coupon_rotation_650_latin.py next to the figs)
    COUPON_DIR = os.path.join(os.path.dirname(os.path.abspath(fig)), 'coupon_latin')
    cpath = os.path.join(COUPON_DIR, 'coupon_latin_tests.csv')
    if os.path.isfile(cpath) and labels == [f'repeat {i}' for i in range(1, 5)]:
        ct = pd.read_csv(cpath, encoding='utf-8-sig')
        COUPON_TXT = ', '.join('%s %s F = %.2f, p = %.3f'
                               % (r['species'], r['area'], r['F'], r['p'])
                               for _, r in ct.iterrows())
    else:
        COUPON_TXT = None
    if COUPON_TXT:
        doc.add_paragraph('The planned rotation is a Latin square. With the registered '
                          'exclusions, the additive model adjusts for repeat and time before '
                          'testing coupon identity: %s. A non-significant test does not '
                          'exclude a coupon effect.' % COUPON_TXT)
    thin = cons[cons.n < len(labels)]

    # ---------------------------------------------------------------- 6. QC
    doc.add_heading('6. Quality control and limitations', level=1)
    add_bullets(doc, [
        'Fields are subsamples of a coupon. Each available repeat contributes one value '
        'with equal weight. Counts refer to objects in the selected size interval; merged '
        'objects can reduce the count relative to the number of attached cells.',
        ('For positive densities with repeated observations, the largest within-condition '
         'ratio of maximum to minimum is %.1f.' % batch_ratio if batch_ratio is not None
         else 'No within-condition density ratio is available.'),
        '%d conditions have fewer than %d retained total-count contrasts. An exclusion based '
        'on the response itself can change the direction of the retained mean.'
        % (len(thin), len(labels)),
    ])

    save_report(doc, fig, '650nm_repeats_summary_report_%s.docx' % a.date, a)


if __name__ == '__main__':
    main()
