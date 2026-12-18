# -*- coding: utf-8 -*-
"""fumehood20_compare_minpx.py — 最小像素 15 px vs 3 px 计数口径对比 (LIVE-DEAD_316L-control-fumehood-20min_20261218 repeat 1)

输入: <dataset>/imagej_counts/livedead_raw_counts.csv (15 px)
      <dataset>/imagej_counts_min3/livedead_raw_counts.csv (3 px)
输出: <dataset>/fumehood20_minpx15_vs_3_comparison.csv  (+ personal + mirror)
"""
from __future__ import annotations

import os

import pandas as pd

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218_min3'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_repeat1_20261218')
ORDER = ['3h', '5h', '7h']


def main():
    a = pd.read_csv(os.path.join(DS, 'imagej_counts', 'livedead_raw_counts.csv'))
    b = pd.read_csv(os.path.join(DS, 'imagej_counts_min3', 'livedead_raw_counts.csv'))
    rows = []
    for t in ORDER:
        A, B = a[a.time == t], b[b.time == t]
        for name, fa, fb in (
            ('live/field', A.live, B.live), ('dead/field', A.dead, B.dead),
            ('total/field', A.total, B.total),
            ('mortality pooled %', A.dead.sum() / A.total.sum() * 100,
             B.dead.sum() / B.total.sum() * 100),
            ('viability pooled %', A.live.sum() / A.total.sum() * 100,
             B.live.sum() / B.total.sum() * 100)):
            ma = float(fa.mean()) if hasattr(fa, 'mean') else float(fa)
            mb = float(fb.mean()) if hasattr(fb, 'mean') else float(fb)
            rows.append(dict(time=t, metric=name, min15=ma, min3=mb,
                             diff=mb - ma, pct_change=(mb - ma) / ma * 100 if ma else float('nan')))
    # per-field sign agreement of field-level mortality
    m = a[['time', 'field', 'dead_fraction']].merge(
        b[['time', 'field', 'dead_fraction']], on=['time', 'field'], suffixes=('_15', '_3'))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(DS, 'fumehood20_minpx15_vs_3_comparison.csv'), index=False,
              encoding='utf-8-sig')
    for d in (MIRROR, PERSONAL):
        os.makedirs(d, exist_ok=True)
        df.to_csv(os.path.join(d, 'fumehood20_minpx15_vs_3_comparison.csv'), index=False,
                  encoding='utf-8-sig')
    pd.set_option('display.width', 200)
    print(df.round(2).to_string(index=False))
    print('\nfield-level mortality correlation 15 vs 3 px:',
          m.dead_fraction_15.corr(m.dead_fraction_3).round(3))


if __name__ == '__main__':
    main()
