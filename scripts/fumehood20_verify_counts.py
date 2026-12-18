# -*- coding: utf-8 -*-
"""fumehood20_verify_counts.py — 独立几何复核: OpenCV 8-连通 (阈值 众数+40, 面积 15–500 px) vs ImageJ 计数

输出: <dataset>/imagej_counts/verify_counts_cv2.csv  (+ mirror)
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/fumehood20_verify_counts.py
"""
from __future__ import annotations

import argparse
import os

import cv2
import numpy as np
import pandas as pd
import tifffile

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
OUT = os.path.join(DS, 'imagej_counts')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218'


def cv2_count(c: np.ndarray, minpx: int = 15) -> int:
    bg = int(np.bincount(c.ravel()).argmax())
    mask = (c >= bg + 40).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    areas = stats[1:, cv2.CC_STAT_AREA]
    return int(((areas >= minpx) & (areas <= 500)).sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ic-dir', default=OUT)
    ap.add_argument('--mirror', default=MIRROR)
    ap.add_argument('--minpx', type=int, default=15)
    a = ap.parse_args()
    raw = pd.read_csv(os.path.join(a.ic_dir, 'livedead_raw_counts.csv'))
    rows = []
    for _, r in raw.iterrows():
        for ch, col, ij in (('g', 'g_image', int(r.live)), ('r', 'r_image', int(r.dead))):
            a_tif = tifffile.imread(os.path.join(DS, 'repeat 1', r[col]))
            c = a_tif[..., 1] if ch == 'g' else a_tif[..., 0]
            rows.append(dict(time=r.time, field=int(r.field), channel=ch, image=r[col],
                             imagej=ij, cv2=cv2_count(c, a.minpx)))
    v = pd.DataFrame(rows)
    v['match'] = v.imagej == v.cv2
    v.to_csv(os.path.join(a.ic_dir, 'verify_counts_cv2.csv'), index=False, encoding='utf-8-sig')
    os.makedirs(a.mirror, exist_ok=True)
    v.to_csv(os.path.join(a.mirror, 'verify_counts_cv2.csv'), index=False, encoding='utf-8-sig')
    print(f'{v.match.sum()}/{len(v)} images match; mismatches:')
    print(v[~v.match].to_string(index=False))


if __name__ == '__main__':
    main()
