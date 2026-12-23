# -*- coding: utf-8 -*-
"""recount_fumehood20_clumpsplit.py — LIVE-DEAD_316L-control-fumehood-20min_20261218, clump-split counting

把「防粘连(clump-split)」算法应用于全部图 (绿 + 红通道), 2026-12-21 晚升级 (>500 px 视觉复核):
  * 阈值 = 通道直方图众数 + 40; 8-连通区域;
  * 20–500 px 的区域各算 1 个对象 (2026-12-21 主人要求最小 20 px, 原为 3 px; --minpx 可改);
  * >500 px 的区域不再直接用 Find Maxima p40 峰数计入: 每个大区由 DeepSeek Flash 视觉复核
    (3 次独立调用取共识; 冻结在 fumehood20_big_region_vision_20261221/ 的标注表里),
    只有共识为 'resolved' (多数票 A/F, 可见离散菌体) 的大区才贡献 resolved_count 中位数;
    dense_aggregate / artifact / uncertain 大区贡献 0 (Option 1, resolved-only 主口径)。
    Find Maxima p40 等峰数保留为 legacy 诊断/敏感性列。
  * 新口径计数 = (20–500 px 区域数) + Σ(>500 px 大区的 primary_contribution).
  * p30/p40/p50 的 Find-Maxima 峰数仍保留在 g_maxima_* / g_max_in_big_* / g_hybrid_* 列中,
    作为 legacy peak sensitivity; live/dead/total 用新口径。
live = 绿通道新口径; dead = 红通道新口径.

输出: <DS>/imagej_counts_clumpsplit/  livedead_raw_counts.csv, livedead_summary.csv
      mirror E:/LabToolbox/output/fumehood20_20261218_clumpsplit/
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/recount_fumehood20_clumpsplit.py \
        --repdir <DS>/repeat\ 1 --out <DS>/imagej_counts_clumpsplit \
        --mirror E:/LabToolbox/output/fumehood20_20261218_clumpsplit --minpx 20
"""
from __future__ import annotations

import argparse
import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common

import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
OUT = os.path.join(DS, 'imagej_counts_clumpsplit')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit'
IJ = 'E:/ImageJ/ImageJ'
MACRO = os.path.join(IJ, 'macros', 'livedead_maxima_coords.ijm')
JAVA = os.path.join(IJ, 'jre', 'bin', 'java.exe')
IJAR = os.path.join(IJ, 'ij.jar')
TIMES = [('3h', 3.0, '3'), ('5h', 5.0, '5'), ('7h', 7.0, '7')]
PROMS = [30, 40, 50]
MAIN_PROM = 40
MINPX, MAXPX = 20, 500
BG_OFFSET = 40
AREA_UM2 = 46946.10
K_CM2 = 1e8 / AREA_UM2
COUNT_RULE = '20px clump-split small + vision-resolved >500 px (Option 1 resolved-only)'


def run_coords(directory, out_csv, prom, ch, expected):
    """Run the ImageJ macro; return (points dict, completion counts, log).

    Requires a zero exit status, the completion banner, a completion record with
    exactly the expected image set (including zero-peak images) and a per-image
    coordinate count equal to that record. Raises RuntimeError otherwise.
    """
    counts_path = out_csv + '.counts.txt'
    for pth in (out_csv, counts_path):
        if os.path.exists(pth):
            os.unlink(pth)
    fd, args_path = tempfile.mkstemp(suffix='.txt', prefix='ijfh20cs_')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(directory.replace('\\', '/') + '\n')
        f.write(out_csv.replace('\\', '/') + '\n')
        f.write(f'{prom}\n{ch}\n')
    env = dict(os.environ, JAVA_TOOL_OPTIONS='-Dfile.encoding=UTF-8')
    try:
        p = subprocess.run([JAVA, '-cp', IJAR, 'ij.ImageJ', '-batch', MACRO, args_path],
                           env=env, capture_output=True, text=True, timeout=3600)
    finally:
        try:
            os.unlink(args_path)
        except OSError:
            pass
    stdout = p.stdout or ''
    stderr = p.stderr or ''
    log = stdout + stderr
    if p.returncode != 0:
        raise RuntimeError(f'ImageJ batch failed (exit {p.returncode}) prom={prom} ch={ch}: {log[-1500:]}')
    if 'MAXIMA COORDS DONE' not in stdout:
        raise RuntimeError(f'ImageJ completion banner missing (prom={prom} ch={ch})')
    if not os.path.exists(counts_path):
        raise RuntimeError(f'ImageJ completion record missing: {counts_path}')
    counts = {}
    with open(counts_path, encoding='utf-8') as fh:
        for line in fh:
            q = line.strip().split('\t')
            if len(q) == 2:
                counts[q[1]] = int(q[0])
    missing = sorted(set(expected) - set(counts))
    extra = sorted(set(counts) - set(expected))
    if missing or extra:
        raise RuntimeError(f'completion record image set mismatch ch={ch} prom={prom}: '
                           f'missing={missing[:5]} extra={extra[:5]}')
    pts = collections.defaultdict(list)
    if os.path.exists(out_csv):
        with open(out_csv, encoding='utf-8') as fh:
            for line in fh:
                q = line.strip().split(',')
                if len(q) == 3 and q[0].lower().endswith('.tif'):
                    pts[q[0]].append((float(q[1]), float(q[2])))
    bad = [(f, len(pts.get(f, [])), counts[f]) for f in expected if len(pts.get(f, [])) != counts[f]]
    if bad:
        raise RuntimeError(f'peak coordinate vs completion count mismatch ch={ch} prom={prom}: {bad[:5]}')
    return {f: pts.get(f, []) for f in expected}, counts, log


def channel_stats(img):
    """returns dict with bg, thresh, label array, size array, n_small, big ids set"""
    bg = int(np.bincount(img.ravel()).argmax())
    th = bg + BG_OFFSET
    mask = img >= th
    lab, k = ndi.label(mask, structure=np.ones((3, 3)))
    sz = np.bincount(lab.ravel())
    sz[0] = 0
    n_small = int(((sz >= MINPX) & (sz <= MAXPX)).sum())
    big = set(np.nonzero(sz > MAXPX)[0].tolist())
    return dict(bg=bg, th=th, lab=lab, sz=sz, n_small=n_small, big=big,
                n_big=len(big), big_px=int(sz[list(big)].sum()) if big else 0)


def peak_label_counts(lab, points, shape):
    """Count saved peak coordinates per connected-component label; bounds-check coordinates."""
    H, W = int(shape[0]), int(shape[1])
    cnt = collections.Counter()
    in_fg = 0
    for x, y in points:
        if not (np.isfinite(x) and np.isfinite(y)):
            raise ValueError(f'non-finite peak coordinate: ({x}, {y})')
        if x < 0 or x > W - 1 or y < 0 or y > H - 1:
            raise ValueError(f'peak coordinate out of image bounds ({W} x {H}): ({x}, {y})')
        yy, xx = int(round(y)), int(round(x))
        if not (0 <= yy < H and 0 <= xx < W):
            raise ValueError(f'peak coordinate out of image bounds after rounding ({W} {H}): ({x}, {y})')
        li = int(lab[yy, xx])
        if li:
            in_fg += 1
            cnt[li] += 1
    return cnt, in_fg


def count_in_big(stats, points, shape):
    """Legacy helper (kept for compatibility/tests): peaks whose label is in big set."""
    cnt, in_fg = peak_label_counts(stats['lab'], points, shape)
    in_big = sum(cnt[l] for l in stats['big'])
    return int(in_big), int(in_fg)


def vision_breakdown(stats, ann_rows_by_label, points_p40, shape, rep_key, time, field, ch):
    """Validate annotation coverage/areas/p40 peaks and return primary/option/superclass sums.

    ann_rows_by_label: dict label -> annotation row dict for this (rep,time,field,ch).
    Raises on missing/extra big labels, area mismatch, or p40 peak count mismatch.
    """
    labels = set(int(x) for x in stats['big'])
    ann_labels = set(int(k) for k in ann_rows_by_label)
    if labels != ann_labels:
        raise ValueError(f'big-region annotation label set mismatch {rep_key} {time} f{field} {ch}: '
                         f'missing={sorted(labels - ann_labels)[:5]} extra={sorted(ann_labels - labels)[:5]}')
    cnt40, _ = peak_label_counts(stats['lab'], points_p40, shape)
    out = dict(primary=0, option2=0, option3=0, resolved_n=0, resolved_px=0,
               dense_n=0, dense_px=0, artifact_n=0, artifact_px=0, uncertain_n=0, uncertain_px=0)
    for lab in labels:
        a = ann_rows_by_label[lab]
        area = int(stats['sz'][lab])
        if int(a['area_px']) != area:
            raise ValueError(f'area mismatch annotation vs mask {rep_key} {time} f{field} {ch} label {lab}: '
                             f'{a["area_px"]} vs {area}')
        if int(a['n_peaks_p40']) != int(cnt40.get(lab, 0)):
            raise ValueError(f'p40 peak count mismatch annotation vs saved peaks {rep_key} {time} f{field} {ch} label {lab}: '
                             f'{a["n_peaks_p40"]} vs {cnt40.get(lab, 0)}')
        out['primary'] += int(a['primary_contribution'])
        out['option2'] += int(a['option2_contribution'])
        out['option3'] += int(a['option3_contribution'])
        sup = str(a['consensus_superclass'])
        if sup == 'resolved':
            out['resolved_n'] += 1; out['resolved_px'] += area
        elif sup == 'dense_aggregate':
            out['dense_n'] += 1; out['dense_px'] += area
        elif sup == 'artifact':
            out['artifact_n'] += 1; out['artifact_px'] += area
        elif sup == 'uncertain':
            out['uncertain_n'] += 1; out['uncertain_px'] += area
        else:
            raise ValueError(f'bad annotation consensus_superclass: {sup!r}')
    return out


def main():
    global MINPX
    ap = argparse.ArgumentParser()
    ap.add_argument('--repdir', default=os.path.join(DS, 'repeat 1'))
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--mirror', default=MIRROR)
    ap.add_argument('--minpx', type=int, default=MINPX)
    ap.add_argument('--annotations', default=common.BIG_VISION_CSV,
                    help='frozen >500 px vision annotation CSV (required)')
    ap.add_argument('--ignore-big', action='store_true',
                    help='ignore all >500 px regions (contribute 0); 20–500 px regions only')
    a = ap.parse_args()
    MINPX = int(a.minpx)
    rule = (COUNT_RULE + '; >500 px ignored (contribution 0)' if a.ignore_big else COUNT_RULE)
    print(f'minpx = {MINPX} px; ignore_big = {a.ignore_big}', flush=True)
    base = os.path.basename(os.path.normpath(a.repdir)).lower().replace('_', ' ')
    mrep = re.search(r'repeat\s*([12])', base)
    if not mrep:
        raise ValueError(f'cannot infer repeat (1/2) from --repdir basename: {a.repdir!r}')
    rep_key = f'repeat{mrep.group(1)}'
    ann = common.load_big_region_annotations(a.annotations)
    ann_map = common.big_component_annotation_map(ann)
    print(f'repeat key = {rep_key}; annotations = {len(ann)} rows', flush=True)

    os.makedirs(a.out, exist_ok=True)
    os.makedirs(a.mirror, exist_ok=True)
    stage = os.path.join(a.mirror, '_staged_cs')
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)

    fields = []
    for tok, t_h, short in TIMES:
        d = os.path.join(a.repdir, tok)
        for f in sorted(os.listdir(d)):
            m = re.match(r'^([gr])(\d+)\.tif$', f, re.I)
            if m:
                ch, num = m.group(1).lower(), int(m.group(2))
                shutil.copy2(os.path.join(d, f), os.path.join(stage, f'{short}-{ch}{num}.tif'))
                fields.append((tok, t_h, short, ch, num))

    coords = {}
    for ch in ('g', 'r'):
        expected = [f'{short}-{ch}{num}.tif' for tok, t_h, short, c, num in fields if c == ch]
        for prom in PROMS:
            tmp = os.path.join(a.mirror, f'_maxcoords_{ch}_{prom}.csv')
            pts, counts, log = run_coords(stage, tmp, prom, ch, expected)
            coords[(ch, prom)] = pts
            npts = sum(len(v) for v in pts.values())
            print(f'channel {ch} prominence {prom}: {npts} peaks in {len(expected)} images', flush=True)

    by_field = collections.OrderedDict()
    for tok, t_h, short, ch, num in fields:
        by_field.setdefault((tok, t_h, short, num), {})[ch] = True

    rows = []
    for (tok, t_h, short, num) in by_field:
        g_path = os.path.join(a.repdir, tok, f'g{num}.tif')
        r_path = os.path.join(a.repdir, tok, f'r{num}.tif')
        g_img = tifffile.imread(g_path)[..., 1]
        r_img = tifffile.imread(r_path)[..., 0]
        gs = channel_stats(g_img)
        rs = channel_stats(r_img)
        row = dict(time=tok, time_h=t_h, field=num,
                   g_image=f'{tok}/g{num}.tif', r_image=f'{tok}/r{num}.tif',
                   g_chan='clump-split', r_chan='clump-split',
                   g_bg=gs['bg'], r_bg=rs['bg'], g_thresh=gs['th'], r_thresh=rs['th'])
        row[f'g_small_{MINPX}_500'] = gs['n_small']
        row['g_big_gt500'] = gs['n_big']
        row['g_big_px'] = gs['big_px']
        row[f'r_small_{MINPX}_500'] = rs['n_small']
        row['r_big_gt500'] = rs['n_big']
        row['r_big_px'] = rs['big_px']
        for ch, st, img in (('g', gs, g_img), ('r', rs, r_img)):
            key = f'{short}-{ch}{num}.tif'
            pts_by_prom = {prom: coords[(ch, prom)][key] for prom in PROMS}
            cnt40, _ = peak_label_counts(st['lab'], pts_by_prom[40], img.shape)
            cnt30, _ = peak_label_counts(st['lab'], pts_by_prom[30], img.shape)
            cnt50, _ = peak_label_counts(st['lab'], pts_by_prom[50], img.shape)
            for prom, cnt in ((30, cnt30), (40, cnt40), (50, cnt50)):
                in_big = int(sum(cnt[l] for l in st['big']))
                row[f'{ch}_maxima_{prom}'] = len(pts_by_prom[prom])
                row[f'{ch}_max_in_big_{prom}'] = in_big
                row[f'{ch}_hybrid_{prom}'] = st['n_small'] + in_big
            # annotation coverage check for this image/channel
            ann_by_label = {}
            for (rk, tt, ff, cc, lab), av in ann_map.items():
                if rk == rep_key and tt == tok and ff == int(num) and cc == ch:
                    ann_by_label[lab] = av
            vb = vision_breakdown(st, ann_by_label, pts_by_prom[40], img.shape, rep_key, tok, int(num), ch)
            row[f'{ch}_big_resolved'] = vb['primary']
            row[f'{ch}_big_option2'] = vb['option2']
            row[f'{ch}_big_option3'] = vb['option3']
            row[f'{ch}_big_resolved_n'] = vb['resolved_n']
            row[f'{ch}_big_resolved_px'] = vb['resolved_px']
            row[f'{ch}_big_dense_n'] = vb['dense_n']
            row[f'{ch}_big_dense_px'] = vb['dense_px']
            row[f'{ch}_big_artifact_n'] = vb['artifact_n']
            row[f'{ch}_big_artifact_px'] = vb['artifact_px']
            row[f'{ch}_big_uncertain_n'] = vb['uncertain_n']
            row[f'{ch}_big_uncertain_px'] = vb['uncertain_px']
            row[f'{ch}_total_resolved'] = st['n_small'] + vb['primary']
            row[f'{ch}_small_only'] = st['n_small']
            if a.ignore_big:
                row[f'{ch}_total_ignorebig'] = st['n_small']
        row['live'] = row[f'g_small_{MINPX}_500'] if a.ignore_big else row['g_total_resolved']
        row['dead'] = row[f'r_small_{MINPX}_500'] if a.ignore_big else row['r_total_resolved']
        row['total'] = row['live'] + row['dead']
        row['dead_fraction'] = row['dead'] / row['total'] if row['total'] else np.nan
        row['viability_pct'] = row['live'] / row['total'] * 100 if row['total'] else np.nan
        row['count_rule'] = rule
        rows.append(row)

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(a.out, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')
    df.to_csv(os.path.join(a.mirror, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')

    srows = []
    for tok, t_h, short in TIMES:
        g = df[df.time == tok]
        srows.append(dict(time=tok, time_h=t_h, n_fields=len(g),
                          min_particle_px=MINPX,
                          count_rule=rule,
                          population='all fields (no exclusions applied)',
                          live_mean=g.live.mean(), live_sd=g.live.std(ddof=1),
                          dead_mean=g.dead.mean(), dead_sd=g.dead.std(ddof=1),
                          total_mean=g.total.mean(), total_sd=g.total.std(ddof=1),
                          live_cm2_mean=g.live.mean() * K_CM2, live_cm2_sd=g.live.std(ddof=1) * K_CM2,
                          dead_cm2_mean=g.dead.mean() * K_CM2, dead_cm2_sd=g.dead.std(ddof=1) * K_CM2,
                          total_cm2_mean=g.total.mean() * K_CM2, total_cm2_sd=g.total.std(ddof=1) * K_CM2,
                          dead_fraction_pooled=g.dead.sum() / g.total.sum(),
                          dead_fraction_fieldmean=g.dead_fraction.mean(),
                          dead_fraction_sd=g.dead_fraction.std(ddof=1),
                          viability_pct_pooled=g.live.sum() / g.total.sum() * 100,
                          viability_pct_fieldmean=g.viability_pct.mean(),
                          viability_pct_sd=g.viability_pct.std(ddof=1)))
    summ = pd.DataFrame(srows)
    summ.to_csv(os.path.join(a.out, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')
    summ.to_csv(os.path.join(a.mirror, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')
    shutil.rmtree(stage, ignore_errors=True)

    pd.set_option('display.width', 250)
    print(summ[['time', 'n_fields', 'live_mean', 'dead_mean', 'total_mean',
                'dead_fraction_pooled', 'viability_pct_pooled']].to_string(index=False))
    sc_g, sc_r = f'g_small_{MINPX}_500', f'r_small_{MINPX}_500'
    print(df[['time', 'field', sc_g, 'g_big_resolved', 'live',
              sc_r, 'r_big_resolved', 'dead', 'dead_fraction']].to_string(index=False))
    for tok, _, _ in TIMES:
        g = df[df.time == tok]
        print(tok, 'live total =', int(g.live.sum()), 'dead total =', int(g.dead.sum()),
              '| legacy p30/p40/p50 g:', int(g.g_hybrid_30.sum()), int(g.g_hybrid_40.sum()), int(g.g_hybrid_50.sum()),
              '| legacy p30/p40/p50 r:', int(g.r_hybrid_30.sum()), int(g.r_hybrid_40.sum()), int(g.r_hybrid_50.sum()))


if __name__ == '__main__':
    main()
