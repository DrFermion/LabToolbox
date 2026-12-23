# -*- coding: utf-8 -*-
"""fumehood20_channel_overlap.py — green/red small-region overlap diagnostic (ASTRA review F3).

For every field of both repeats: compare the 20-500 px connected regions of the green channel with
those of the red channel at native coordinates (same field, no registration).
A red region is "overlapping" if its IoU with any green region is > 0.50.
Outputs: <DS>/fumehood20_channel_overlap.csv (+ mirrors), summary printed.
Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/fumehood20_channel_overlap.py
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
MIR1 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit'
MIR2 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2'
MINPX, MAXPX = 20, 500
BG_OFFSET = 40
IOU_T = 0.50


def small_label(img):
    c = img
    bg = int(np.bincount(c.ravel()).argmax())
    lab, k = ndi.label(c >= bg + BG_OFFSET, structure=np.ones((3, 3)))
    sz = np.bincount(lab.ravel()); sz[0] = 0
    ids = np.nonzero((sz >= MINPX) & (sz <= MAXPX))[0]
    return lab, sz, ids


def overlap_counts(glab, gsz, gids, rlab, rsz, rids):
    """count red regions (and green) with max IoU > IOU_T; returns counts and pair list"""
    r_sl = ndi.find_objects(rlab)
    g_sl = ndi.find_objects(glab)
    r_hit = set()
    g_hit = set()
    pairs = []
    for rid in rids:
        sl = r_sl[rid - 1]
        if sl is None:
            continue
        rr = rlab[sl] == rid
        subg = glab[sl]
        cand = np.unique(subg[rr & (subg > 0)])
        for gid in cand:
            if gid not in set(gids.tolist()):
                continue
            inter = int(np.count_nonzero(rr & (subg == gid)))
            if inter == 0:
                continue
            iou = inter / (rsz[rid] + gsz[gid] - inter)
            if iou > IOU_T:
                r_hit.add(rid)
                g_hit.add(gid)
                pairs.append((int(rid), int(gid), float(iou), inter,
                              int(rsz[rid]), int(gsz[gid])))
    return len(r_hit), len(g_hit), pairs


def main():
    rows = []
    pair_details = []
    for rep, ic, sub in ((1, 'imagej_counts_clumpsplit', 'repeat 1'),
                         (2, 'imagej_counts_clumpsplit_repeat2', 'repeat 2')):
        raw = pd.read_csv(os.path.join(DS, ic, 'livedead_raw_counts.csv'))
        for _, r in raw.iterrows():
            gp = os.path.join(DS, sub, r.g_image)
            rp = os.path.join(DS, sub, r.r_image)
            gi = tifffile.imread(gp)[..., 1]
            ri = tifffile.imread(rp)[..., 0]
            glab, gsz, gids = small_label(gi)
            rlab, rsz, rids = small_label(ri)
            nr, ng, pairs = overlap_counts(glab, gsz, gids, rlab, rsz, rids)
            rows.append(dict(repeat=f'repeat {rep}', time=r.time, field=int(r.field),
                             n_green_small=len(gids), n_red_small=len(rids),
                             n_red_overlap_iou50=nr, n_green_overlap_iou50=ng,
                             frac_red_overlap=nr / len(rids) if len(rids) else np.nan,
                             frac_green_overlap=ng / len(gids) if len(gids) else np.nan))
            for rid, gid, iou, inter, ar, ag in pairs:
                pair_details.append(dict(repeat=f'repeat {rep}', time=r.time, field=int(r.field),
                                         red_label=rid, green_label=gid, iou=round(iou, 3),
                                         intersection_px=inter, area_red_px=ar, area_green_px=ag))
    df = pd.DataFrame(rows)
    out = os.path.join(DS, 'fumehood20_channel_overlap.csv')
    df.to_csv(out, index=False, encoding='utf-8-sig')
    for m in (MIR1, MIR2):
        os.makedirs(m, exist_ok=True)
        df.to_csv(os.path.join(m, 'fumehood20_channel_overlap.csv'), index=False, encoding='utf-8-sig')
    pd.DataFrame(pair_details).to_csv(os.path.join(MIR1, 'fumehood20_channel_overlap_pairs.csv'),
                                     index=False, encoding='utf-8-sig')
    pd.DataFrame(pair_details).to_csv(os.path.join(DS, 'fumehood20_channel_overlap_pairs.csv'),
                                     index=False, encoding='utf-8-sig')
    print('rows', len(df), '| total red small', int(df.n_red_small.sum()),
          '| overlap red', int(df.n_red_overlap_iou50.sum()),
          f'({df.n_red_overlap_iou50.sum() / df.n_red_small.sum() * 100:.1f}%)')
    print(df.groupby('repeat')[['n_green_small', 'n_red_small', 'n_red_overlap_iou50']].sum().to_string())
    print('\nper time/repeat:')
    print(df.groupby(['repeat', 'time'])[['n_red_small', 'n_red_overlap_iou50', 'n_green_small',
                                          'n_green_overlap_iou50']].sum().to_string())
    # examples mentioned in review
    ex = df[(df.repeat == 'repeat 1') & (df.time == '5h') & (df.field == 4)]
    print('\nR1 5h f4:', ex.to_string(index=False))
    ex = df[(df.repeat == 'repeat 2') & (df.time == '5h') & (df.field == 3)]
    print('R2 5h f3:', ex.to_string(index=False))
    print('saved', out)


if __name__ == '__main__':
    main()
