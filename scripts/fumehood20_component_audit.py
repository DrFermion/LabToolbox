# -*- coding: utf-8 -*-
"""fumehood20_component_audit.py — per-region audit of the clump-split counter (ASTRA review F4).

For every channel image of both repeats, every connected region of the counting mask
(threshold = histogram mode + 40, 8-connected) with area >= 20 px is exported with geometry,
p40 peak count and its actual contribution to the count.

Audit flags (operational screening rules, not ground truth):
  streak              major_axis_length >= 250 px and eccentricity >= 0.97
  diffuse_large       area >= 5000 px and solidity < 0.60
  zero_peak_large     area > 500 px and 0 saved p40 peaks inside (contribution 0)
  multipeak_small     20-500 px and >= 2 saved p40 peaks inside (still counted once)

Outputs:
  <DS>/fumehood20_component_audit_repeat1.csv, ..._repeat2.csv (+ mirror copies)
  <DS>/fumehood20_streak_sensitivity.csv  — pooled red with / without flagged streak peaks
  figures/audit_*.png annotated examples
Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/fumehood20_component_audit.py
"""
from __future__ import annotations

import collections
import os
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common
import shutil

import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi
from skimage.measure import regionprops
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
MIR1 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit'
MIR2 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2'
IC = {'repeat 1': 'imagej_counts_clumpsplit', 'repeat 2': 'imagej_counts_clumpsplit_repeat2'}
MIR = {'repeat 1': MIR1, 'repeat 2': MIR2}
MINPX, MAXPX = 20, 500
BG_OFFSET = 40
AREA_UM2 = 46946.10
PX_AREA = AREA_UM2 / (1392 * 1040)
EXCL_PATH = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')


def load_pts(mirror, ch, expected_images, prom=40):
    pts, counts = common.load_saved_peaks(mirror, ch, prom, expected_images, shape=(1040, 1392))
    return {k: list(v) for k, v in pts.items()}


def audit_image(img, pts, rep, time, field, ch, ann_by_label):
    bg = int(np.bincount(img.ravel()).argmax())
    mask = img >= bg + BG_OFFSET
    lab, k = ndi.label(mask, structure=np.ones((3, 3)))
    sz = np.bincount(lab.ravel()); sz[0] = 0
    cnt = collections.Counter()
    for x, y in pts:
        if not (np.isfinite(x) and np.isfinite(y)):
            raise ValueError(f'non-finite peak coordinate: ({x}, {y})')
        yy, xx = int(round(y)), int(round(x))
        if not (0 <= yy < lab.shape[0] and 0 <= xx < lab.shape[1]):
            raise ValueError(f'peak coordinate out of bounds: ({x}, {y})')
        li = lab[yy, xx]
        if li:
            cnt[int(li)] += 1
    big_labels = set(int(v) for v in np.nonzero(sz > MAXPX)[0].tolist())
    if big_labels != set(int(k) for k in ann_by_label):
        raise ValueError(f'audit annotation coverage mismatch {rep} {time} f{field} {ch}: '
                         f'mask big={sorted(big_labels)[:4]} ann={sorted(ann_by_label)[:4]}')
    rows = []
    for p in regionprops(lab, intensity_image=img.astype(np.float32)):
        a = int(p.area)
        if a < MINPX:
            continue
        npk = int(cnt.get(int(p.label), 0))
        small = a <= MAXPX
        if small:
            contrib = 1
            vision_sup = ''
            vision_res = ''
            vision_primary = ''
            vision_opt2 = ''
            vision_opt3 = ''
            crop_file = ''
        else:
            ar = ann_by_label[int(p.label)]
            if int(ar['area_px']) != a:
                raise ValueError(f'audit area mismatch {rep} {time} f{field} {ch} label {p.label}: '
                                 f'{ar["area_px"]} vs {a}')
            if int(ar['n_peaks_p40']) != npk:
                raise ValueError(f'audit p40 mismatch {rep} {time} f{field} {ch} label {p.label}: '
                                 f'{ar["n_peaks_p40"]} vs {npk}')
            contrib = int(ar['primary_contribution'])
            vision_sup = str(ar['consensus_superclass'])
            vision_res = int(ar['resolved_count_final'])
            vision_primary = int(ar['primary_contribution'])
            vision_opt2 = int(ar['option2_contribution'])
            vision_opt3 = int(ar['option3_contribution'])
            crop_file = str(ar.get('crop_file', ''))
        major = float(p.axis_major_length)
        ecc = float(p.eccentricity)
        sol = float(p.solidity)
        flags = []
        if major >= 250 and ecc >= 0.97:
            flags.append('streak')
        if a >= 5000 and sol < 0.60:
            flags.append('diffuse_large')
        if (not small) and npk == 0:
            flags.append('zero_peak_large')
        if small and npk >= 2:
            flags.append('multipeak_small')
        rows.append(dict(repeat=rep, time=time, field=int(field), channel=ch,
                         image=f'{time}/{ch}{int(field)}.tif', label=int(p.label),
                         bbox_x0=int(p.bbox[1]), bbox_y0=int(p.bbox[0]),
                         bbox_x1=int(p.bbox[3]), bbox_y1=int(p.bbox[2]),
                         area_px=a, area_um2=round(a * PX_AREA, 3),
                         major_px=round(major, 1), minor_px=round(float(p.axis_minor_length), 1),
                         eccentricity=round(ecc, 3), solidity=round(sol, 3),
                         extent=round(float(p.extent), 3),
                         mean_gray=round(float(p.intensity_mean), 2),
                         max_gray=int(np.max(img[lab == p.label])) if a else 0,
                         n_peaks_p40=npk,
                         counted_contribution=contrib,
                         vision_superclass=vision_sup,
                         vision_resolved_count=vision_res,
                         vision_primary_contribution=vision_primary,
                         vision_option2_contribution=vision_opt2,
                         vision_option3_contribution=vision_opt3,
                         vision_crop_file=crop_file,
                         flag_streak=('streak' in flags),
                         flag_diffuse_large=('diffuse_large' in flags),
                         flag_zero_peak_large=('zero_peak_large' in flags),
                         flag_multipeak_small=('multipeak_small' in flags),
                         flags=';'.join(flags)))
    return rows


def assert_title_fits(ax, fig, fname: str) -> None:
    fig.canvas.draw()
    tb = ax.title.get_window_extent(fig.canvas.get_renderer())
    fb = fig.bbox
    if tb.x0 < 0 or tb.x1 > fb.x1 or tb.y0 < 0 or tb.y1 > fb.y1:
        raise RuntimeError(f'audit figure title clipped for {fname}: title bbox {tb} vs figure {fb}')


def main():
    EXCL = {('repeat 2', t, f) for t, f in common.load_exclusions(EXCL_PATH, expected=common.EXPECTED_EXCLUSIONS)}
    ann_df = common.load_big_region_annotations()
    ann_map = common.big_component_annotation_map(ann_df)
    all_rows = []
    for rep in ('repeat 1', 'repeat 2'):
        rep_key = 'repeat1' if rep == 'repeat 1' else 'repeat2'
        raw = pd.read_csv(os.path.join(DS, IC[rep], 'livedead_raw_counts.csv'))
        pts = {ch: load_pts(MIR[rep], ch, common.expected_image_keys(raw, ch)) for ch in ('g', 'r')}
        rows = []
        for _, r in raw.iterrows():
            for ch in ('g', 'r'):
                img = tifffile.imread(os.path.join(DS, rep, r.time, f'{ch}{int(r.field)}.tif'))[..., 1 if ch == 'g' else 0]
                key = f'{r.time[0]}-{ch}{int(r.field)}.tif'
                if key not in pts[ch]:
                    raise KeyError(f'saved peak image missing: {rep} {key}')
                ann_by_label = {}
                for (rk, tt, ff, cc, lab), av in ann_map.items():
                    if rk == rep_key and tt == r.time and ff == int(r.field) and cc == ch:
                        ann_by_label[lab] = av
                rows += audit_image(img, pts[ch][key], rep, r.time, r.field, ch, ann_by_label)
        d = pd.DataFrame(rows)
        out = os.path.join(DS, f'fumehood20_component_audit_{rep.replace(" ", "")}.csv')
        d.to_csv(out, index=False, encoding='utf-8-sig')
        d.to_csv(os.path.join(MIR[rep], os.path.basename(out)), index=False, encoding='utf-8-sig')
        all_rows.append(d)
        print(rep, 'rows', len(d), '| small', int((d.area_px <= 500).sum()),
              '| big', int((d.area_px > 500).sum()))
        print('  flags:', {c: int(d[c].sum()) for c in ('flag_streak', 'flag_diffuse_large',
                                                        'flag_zero_peak_large', 'flag_multipeak_small')})
        print(d.groupby(['time', 'channel'])[['flag_streak', 'flag_diffuse_large', 'flag_zero_peak_large',
                                              'flag_multipeak_small']].sum().to_string())
        print('  saved', out)

    # ---------------- streak-withheld sensitivity (by group, exclusions as documented)
    sens_rows = []
    for rep in ('repeat 1', 'repeat 2'):
        raw = pd.read_csv(os.path.join(DS, IC[rep], 'livedead_raw_counts.csv'))
        d = pd.read_csv(os.path.join(DS, f'fumehood20_component_audit_{rep.replace(" ", "")}.csv'))
        for _, r in raw.iterrows():
            rk = (rep, r.time, int(r.field))
            if rk in EXCL:
                continue
            dg = d[(d.time == r.time) & (d.field == int(r.field)) & (d.channel == 'g')]
            dr = d[(d.time == r.time) & (d.field == int(r.field)) & (d.channel == 'r')]
            sens_rows.append(dict(repeat=rep, time=r.time, field=int(r.field),
                                  live=int(r.live), dead=int(r.dead),
                                  streak_peaks_g=int(dg.loc[dg.flag_streak, 'counted_contribution'].sum()),
                                  streak_peaks_r=int(dr.loc[dr.flag_streak, 'counted_contribution'].sum())))
    s = pd.DataFrame(sens_rows)
    g = s.groupby(['repeat', 'time'], sort=False).agg(
        n_fields=('field', 'nunique'), live=('live', 'sum'), dead=('dead', 'sum'),
        streak_peaks_g=('streak_peaks_g', 'sum'), streak_peaks_r=('streak_peaks_r', 'sum')).reset_index()
    g['dead_withheld'] = g.dead - g.streak_peaks_r
    g['live_withheld'] = g.live - g.streak_peaks_g
    g['pooled_red_primary_pct'] = g.dead / (g.live + g.dead) * 100
    g['pooled_red_streak_withheld_pct'] = g.dead_withheld / (g.live_withheld + g.dead_withheld) * 100
    out = os.path.join(DS, 'fumehood20_streak_sensitivity.csv')
    g.to_csv(out, index=False, encoding='utf-8-sig')
    for m in (MIR1, MIR2):
        g.to_csv(os.path.join(m, os.path.basename(out)), index=False, encoding='utf-8-sig')
    print('\n=== streak-withheld sensitivity ===')
    print(g.round(2).to_string(index=False))
    # specific example from the review: withhold only the two R1 7 h field-6 streak regions
    ex_rows = []
    for rep in ('repeat 1', 'repeat 2'):
        d = pd.read_csv(os.path.join(DS, f'fumehood20_component_audit_{rep.replace(" ", "")}.csv'))
        raw = pd.read_csv(os.path.join(DS, IC[rep], 'livedead_raw_counts.csv'))
        if rep == 'repeat 1':
            tt = '7h'
            dr = raw[raw.time == tt]
            inc = dr
            dd = d[(d.time == tt) & (d.channel == 'r')]
            ex = dd[(dd.field == 6) & (dd.label.isin([4, 70]))]
            pk = int(ex.counted_contribution.sum())
            dead6 = int(raw[(raw.time == tt) & (raw.field == 6)].dead.iloc[0])
            dead6w = dead6 - pk
            dead_tot = int(inc.dead.sum()); live_tot = int(inc.live.sum())
            ex_rows.append(dict(case='R1 7h field 6 two streak regions (labels 4, 70)', field_peaks_withheld=pk,
                                field_dead_primary=dead6, field_dead_withheld=dead6w,
                                group_dead_primary=dead_tot, group_dead_withheld=dead_tot - pk,
                                group_live=live_tot,
                                pooled_red_primary_pct=round(dead_tot / (dead_tot + live_tot) * 100, 2),
                                pooled_red_withheld_pct=round((dead_tot - pk) / (dead_tot - pk + live_tot) * 100, 2)))
    exdf = pd.DataFrame(ex_rows)
    print('=== example: R1 7h field-6 streaks withheld ===')
    print(exdf.to_string(index=False))
    exdf.to_csv(os.path.join(DS, 'fumehood20_streak_sensitivity_example_r1_7h_field6.csv'), index=False,
                encoding='utf-8-sig')
    for m in (MIR1, MIR2):
        exdf.to_csv(os.path.join(m, 'fumehood20_streak_sensitivity_example_r1_7h_field6.csv'), index=False,
                    encoding='utf-8-sig')

    # ---------------- annotated examples
    figdir = os.path.join(DS, 'figures')
    os.makedirs(figdir, exist_ok=True)

    def annotate(rep, time, field, ch, fname, flag_only=None):
        raw = pd.read_csv(os.path.join(DS, IC[rep], 'livedead_raw_counts.csv'))
        r = raw[(raw.time == time) & (raw.field == field)].iloc[0]
        img = tifffile.imread(os.path.join(DS, rep, time, f'{ch}{field}.tif'))[..., 1 if ch == 'g' else 0]
        bg = int(np.bincount(img.ravel()).argmax())
        mask = img >= bg + BG_OFFSET
        lab, k = ndi.label(mask, structure=np.ones((3, 3)))
        sz = np.bincount(lab.ravel()); sz[0] = 0
        pts_all = load_pts(MIR[rep], ch, common.expected_image_keys(raw, ch))
        key = f'{time[0]}-{ch}{field}.tif'
        if key not in pts_all:
            raise KeyError(f'saved peak image missing: {rep} {key}')
        pts = pts_all[key]
        d = pd.read_csv(os.path.join(DS, f'fumehood20_component_audit_{rep.replace(" ", "")}.csv'))
        dd = d[(d.time == time) & (d.field == field) & (d.channel == ch)]
        if flag_only:
            dd = dd[dd['flags'].str.contains(flag_only, na=False)]
            dd = dd.sort_values('area_px', ascending=False)
        if len(dd) == 0:
            raise ValueError(f'no audit rows for {rep} {time} field {field} {ch} flag {flag_only}')
        unit = 'red' if ch == 'r' else 'green'
        shown = dd.head(4) if flag_only == 'multipeak_small' else dd
        def _part(q):
            if int(q.area_px) > 500:
                sup = str(q.get('vision_superclass', '') or '')
                return (f'label {int(q.label)}: {int(q.area_px):,} px, legacy p40 {int(q.n_peaks_p40)}, '
                        f'{sup} -> {int(q.counted_contribution)}')
            return f'label {int(q.label)}: {int(q.area_px):,} px, {int(q.n_peaks_p40)} p40 peaks'
        parts = '; '.join(_part(q) for _, q in shown.iterrows())
        if flag_only == 'multipeak_small' and len(dd) > len(shown):
            parts += f'; … +{len(dd) - len(shown)} more highlighted (all {len(dd)} counted once)'
        lines = [f'{rep} {time} field {field} {unit} ({ch} channel): {flag_only} region(s) — {parts}']
        if flag_only == 'streak':
            tot_ch = int(r.dead if ch == 'r' else r.live)
            lines.append(f'{int(dd.counted_contribution.sum())} of {tot_ch} {ch} detections come from these '
                         f'{len(dd)} highlighted region(s)')
        elif flag_only == 'diffuse_large':
            lines.append(f'all {len(dd)} highlighted region(s); contribution {int(dd.counted_contribution.sum())}')
        elif flag_only == 'multipeak_small':
            lines.append(f'all {len(dd)} highlighted regions count once each (each contains >= 2 p40 peaks)')
        elif flag_only == 'zero_peak_large':
            lines.append(f'contribution {int(dd.counted_contribution.sum())} (0 peaks inside)')
        title = '\n'.join(textwrap.fill(x, width=105) for x in lines)
        title += f'\n{rep} · {time} field {field} · {ch} channel · highlighted flagged regions'
        fig, ax = plt.subplots(figsize=(11.5, 9.0))
        ax.imshow(img, cmap='gray', vmin=0, vmax=max(60, float(np.percentile(img, 99.7))), interpolation='nearest')
        for _, q in dd.iterrows():
            ax.add_patch(Rectangle((q.bbox_x0 - 4, q.bbox_y0 - 4),
                                   q.bbox_x1 - q.bbox_x0 + 8, q.bbox_y1 - q.bbox_y0 + 8,
                                   fill=False, ec='#ff6d00' if q[ 'area_px'] > 500 else '#3d7dff', lw=1.6))
        px = [p[0] for p in pts]; py = [p[1] for p in pts]
        if px:
            ax.plot(px, py, '+', color='#00e5ff', ms=6, mew=1.0)
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(title, fontsize=10.5 if flag_only == 'multipeak_small' else 11)
        fig.tight_layout(rect=(0, 0, 1, 0.92))
        assert_title_fits(ax, fig, fname)
        p = os.path.join(figdir, fname)
        fig.savefig(p, dpi=170); plt.close(fig)
        # copy to mirrors
        for m in (MIR1, MIR2):
            os.makedirs(os.path.join(m, 'figures'), exist_ok=True)
            shutil.copy2(p, os.path.join(m, 'figures', fname))
        print('saved', p)

    annotate('repeat 1', '7h', 6, 'r', 'audit_repeat1_7h_r6_streaks.png', flag_only='streak')
    annotate('repeat 1', '7h', 5, 'r', 'audit_repeat1_7h_r5_streak.png', flag_only='streak')
    annotate('repeat 2', '5h', 4, 'g', 'audit_repeat2_5h_g4_diffuse.png', flag_only='diffuse_large')
    annotate('repeat 2', '5h', 3, 'g', 'audit_repeat2_5h_g3_multipeak_small.png', flag_only='multipeak_small')
    annotate('repeat 2', '3h', 1, 'g', 'audit_repeat2_3h_g1_zero_peak_large.png', flag_only='zero_peak_large')

    # overlap example: R1 5h field 4, red region overlapping green region with IoU > 0.50
    raw = pd.read_csv(os.path.join(DS, IC['repeat 1'], 'livedead_raw_counts.csv'))
    gi = tifffile.imread(os.path.join(DS, 'repeat 1', '5h', 'g4.tif'))[..., 1].astype(np.uint8)
    ri = tifffile.imread(os.path.join(DS, 'repeat 1', '5h', 'r4.tif'))[..., 0].astype(np.uint8)
    gb = gi >= (int(np.bincount(gi.ravel()).argmax()) + BG_OFFSET)
    rb = ri >= (int(np.bincount(ri.ravel()).argmax()) + BG_OFFSET)
    fig, ax = plt.subplots(figsize=(11.0, 8.6))
    ax.imshow(gi, cmap='gray', vmin=0, vmax=max(60, float(np.percentile(gi, 99.7))), interpolation='nearest')
    ax.contour(gb.astype(float), levels=[0.5], colors=['#00c853'], linewidths=0.6)
    ax.contour(rb.astype(float), levels=[0.5], colors=['#ff1744'], linewidths=0.6)
    ax.set_xticks([]); ax.set_yticks([])
    ovd = pd.read_csv(os.path.join(DS, 'fumehood20_channel_overlap.csv'))
    o14 = ovd[(ovd.repeat == 'repeat 1') & (ovd.time == '5h') & (ovd.field == 4)].iloc[0]
    ax.set_title('R1 5 h field 4: green-mask contours (green) vs red-mask contours (red) at native coordinates\n'
                 f'{int(o14.n_red_overlap_iou50)} of {int(o14.n_red_small)} red 20–500 px regions have IoU > 0.50 '
                 'with a green region', fontsize=11)
    fig.tight_layout()
    p = os.path.join(figdir, 'audit_repeat1_5h_g4_channel_overlap.png')
    fig.savefig(p, dpi=170); plt.close(fig)
    for m in (MIR1, MIR2):
        os.makedirs(os.path.join(m, 'figures'), exist_ok=True)
        shutil.copy2(p, os.path.join(m, 'figures', os.path.basename(p)))
    print('saved', p)


if __name__ == '__main__':
    main()
