# -*- coding: utf-8 -*-
"""apply_artifact100_500_rule.py — 2026-12-22 add-on rule:
100 < area <= 500 px components whose vision consensus superclass is artifact now count as 1 each
(the whole region treated as one bacterium). Original frozen annotations table is not modified;
writes a rule-applied annotations table with the updated primary_contribution / marker_points_json
plus a flag `artifact100_500_as_one` and `primary_contribution_before_art_rule`.
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import numpy as np
import pandas as pd
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_vision_gt100 as gt

PACKAGE = gt.PACKAGE
SRC = gt.ANN_CSV
DST = os.path.join(PACKAGE, 'fumehood20_vision_gt100_annotations_20261222_art100_500.csv')
MANIFEST_OUT = os.path.join(PACKAGE, 'fumehood20_vision_gt100_manifest_20261222_art100_500.json')


def main():
    ann = pd.read_csv(SRC, keep_default_na=False)
    ann['primary_contribution'] = ann['primary_contribution'].astype(int)
    ann['area_px'] = ann['area_px'].astype(int)
    ann['field'] = ann['field'].astype(int)
    ann['label'] = ann['label'].astype(int)
    flag = ((ann['area_px'] > 100) & (ann['area_px'] <= 500) &
            (ann['consensus_superclass'] == 'artifact'))
    ann['artifact100_500_as_one'] = flag.astype(int)
    ann['primary_contribution_before_art_rule'] = ann['primary_contribution']
    fcs = {(f['repeat_key'], f['time'], f['field'], f['channel']): f for f in gt.field_channels()}
    cache = {}
    new_markers = []
    new_n = []
    for i, r in ann.iterrows():
        if not bool(r['artifact100_500_as_one']):
            new_markers.append(str(r['marker_points_json']))
            new_n.append(int(r['n_markers']))
            continue
        if int(r['primary_contribution']) != 0:
            raise ValueError(f'consensus artifact row has nonzero primary: {r.to_dict()}')
        k = (str(r['repeat']), str(r['time']), int(r['field']), str(r['channel']), int(r['label']))
        fk = k[:4]
        if fk not in cache:
            fc = fcs[fk]
            cimg = gt.read_channel(fc['image'], fc['channel'])
            mode = int(np.bincount(cimg.ravel(), minlength=256).argmax())
            lab, n = ndi.label(cimg >= mode + 40, structure=np.ones((3, 3), dtype=int))
            smooth = ndi.gaussian_filter(cimg.astype(np.float32), 0.8)
            maxfilt = ndi.maximum_filter(smooth, size=5, mode='constant', cval=-1.0)
            cache.clear(); cache[fk] = (cimg, lab, smooth, maxfilt)
        cimg, lab, smooth, maxfilt = cache[fk]
        m = gt.pick_markers(cimg, lab == k[4], 1, smooth=smooth, maxfilt=maxfilt)
        if len(m) != 1:
            raise ValueError(f'marker failed {k}')
        ann.at[i, 'primary_contribution'] = 1
        new_markers.append(json.dumps(m))
        new_n.append(1)
    ann['marker_points_json'] = new_markers
    ann['n_markers'] = new_n
    ann = ann.sort_values(['repeat', 'time', 'field', 'channel', 'label'])
    ann.to_csv(DST, index=False, encoding='utf-8-sig')
    man = json.load(open(gt.MANIFEST, encoding='utf-8'))
    man['rule_art100_500_20261222'] = {
        'description': '100 < area_px <= 500 and consensus_superclass == artifact -> primary_contribution = 1',
        'n_flagged_components': int(flag.sum()),
        'primary_total_before': int(ann['primary_contribution_before_art_rule'].sum()),
        'primary_total_after': int(ann['primary_contribution'].sum()),
        'annotations_csv': os.path.basename(DST),
    }
    with open(MANIFEST_OUT, 'w', encoding='utf-8') as fh:
        json.dump(man, fh, ensure_ascii=False, indent=1)
    print('wrote', DST)
    print('flagged', int(flag.sum()), 'primary_before', int(ann['primary_contribution_before_art_rule'].sum()),
          'after', int(ann['primary_contribution'].sum()))
    print('flagged by repeat/time:')
    print(ann[ann.artifact100_500_as_one == 1].groupby(['repeat', 'time']).size().to_string())


if __name__ == '__main__':
    main()
