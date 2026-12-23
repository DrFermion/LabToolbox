# -*- coding: utf-8 -*-
"""fumehood20_verify_region_counts.py — rebuild and validate the OpenCV region-count
cross-check tables for BOTH repeats (20–500 px 8-connected regions).

Writes <DS>/imagej_counts_clumpsplit/verify_region_counts_cv2.csv (32 rows)
and    <DS>/imagej_counts_clumpsplit_repeat2/verify_region_counts_cv2.csv (36 rows),
plus the mirrors; then re-validates both through fumehood20_common.check_verification.

Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/fumehood20_verify_region_counts.py
"""
from __future__ import annotations

import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fumehood20_common as common  # noqa: E402

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
M1 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit'
M2 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2'


def run(repdir, icdir, mirror, expected: int) -> pd.DataFrame:
    raw = pd.read_csv(os.path.join(icdir, 'livedead_raw_counts.csv'))
    v = common.verify_region_counts(raw, repdir, mirror, minpx=20, expected_rows=expected // 2)
    out = os.path.join(icdir, 'verify_region_counts_cv2.csv')
    v.to_csv(out, index=False, encoding='utf-8-sig')
    v.to_csv(os.path.join(mirror, 'verify_region_counts_cv2.csv'), index=False, encoding='utf-8-sig')
    checked = common.check_verification(out, raw, minpx=20, expected_rows=expected)
    print(os.path.basename(out), f'{int(checked.match.sum())}/{len(checked)} match',
          '| rows', len(checked), '| saved', out)
    return checked


def main() -> None:
    run(os.path.join(DS, 'repeat 1'), os.path.join(DS, 'imagej_counts_clumpsplit'), M1, 32)
    run(os.path.join(DS, 'repeat 2'), os.path.join(DS, 'imagej_counts_clumpsplit_repeat2'), M2, 36)


if __name__ == '__main__':
    main()
