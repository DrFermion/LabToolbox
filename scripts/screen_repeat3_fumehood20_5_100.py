# -*- coding: utf-8 -*-
"""screen_repeat3_fumehood20_5_100.py — ASTRA feature screen (5–100 px) for repeat 3.

Same features / thresholds as screen_all_fumehood20_5_100.py (reuses comp_features and add_screen).
Writes repeat-3-only CSVs; the repeat 1+2 feature table is left untouched:
  output/fumehood20_astra_screen_20261222/all_small_object_features_v3_repeat3.csv
  output/fumehood20_astra_screen_20261222/all_small_object_screening_summary_repeat3.csv
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import screen_all_fumehood20_5_100 as S  # noqa: E402

OUT = S.OUT
FEAT_OUT = os.path.join(OUT, 'all_small_object_features_v3_repeat3.csv')
SUM_OUT = os.path.join(OUT, 'all_small_object_screening_summary_repeat3.csv')
REPDIR = os.path.join(S.DS, 'repeat 3')
CATS = ('high_confidence_candidate', 'ambiguous_review', 'probable_background_artifact')


def main():
    os.makedirs(OUT, exist_ok=True)
    fields = S.discover(REPDIR)
    print('repeat 3 fields', fields, flush=True)
    rows = []
    t0 = time.time()
    for tok in ('3h', '5h', '7h'):
        for fld in fields:
            gp = os.path.join(REPDIR, tok, f'g{fld}.tif')
            rp = os.path.join(REPDIR, tok, f'r{fld}.tif')
            if not (os.path.exists(gp) and os.path.exists(rp)):
                continue
            for ch, p in (('g', gp), ('r', rp)):
                c = S.readc(p, ch)
                mode = int(np.bincount(c.ravel(), minlength=256).argmax())
                th = mode + S.OFFSET
                lab, n = ndi.label(c >= th, structure=np.ones((3, 3), dtype=int))
                areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
                ids = (np.where((areas >= 5) & (areas <= 100))[0] + 1).tolist()
                d = S.comp_features(c, lab, ids, th)
                d.insert(0, 'channel', ch)
                d.insert(0, 'field', fld)
                d.insert(0, 'time', tok)
                d.insert(0, 'repeat_key', 'repeat3')
                d.insert(0, 'repeat', 'repeat 3')
                d['image'] = f'{tok}/{ch}{fld}.tif'
                d['thresh'] = th
                d['image_fg_frac'] = float((c >= th).mean())
                rows.append(d)
                print(f'repeat3 {tok} f{fld}{ch}: {len(d)} small ({time.time() - t0:.0f}s)', flush=True)
    df = pd.concat(rows, ignore_index=True)
    df = S.add_screen(df)
    df.to_csv(FEAT_OUT, index=False, encoding='utf-8-sig')
    tab = pd.crosstab([df.repeat_key, df.time, df.field, df.channel], df.screen_category)
    for col in CATS:
        if col not in tab.columns:
            tab[col] = 0
    tab = tab.reset_index()
    tab['total_original_small'] = tab[list(CATS)].sum(axis=1)
    tab['hc_pct'] = (tab['high_confidence_candidate'] / tab['total_original_small'] * 100).round(1)
    tab.to_csv(SUM_OUT, index=False, encoding='utf-8-sig')
    print('TOTAL components', len(df))
    print(df.groupby(['time'])['screen_category'].value_counts().unstack(fill_value=0).to_string())
    print('wrote', FEAT_OUT)
    print('wrote', SUM_OUT)


if __name__ == '__main__':
    main()
