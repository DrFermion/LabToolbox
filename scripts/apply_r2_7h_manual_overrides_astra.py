# -*- coding: utf-8 -*-
"""apply_r2_7h_manual_overrides_astra.py — integrate manual review of repeat 2 / 7 h onto ASTRA-screened counts.

Manual counter annotations live in Ruinong_Pan_Personal/Manual_counter_fumehood20_20261222/annotations.
For every repeat2 7h field/channel file present:
  * reviewed/changed regions (listed in reviewed_regions or containing click points) override the automated
    >100 px vision primary contribution with the manual point count;
  * all other regions (and all fields/channels without a manual file) are treated as reviewed and keep their
    automated counts (5–100 px auto + >100 px vision consensus incl. 100–500 px artifact = 1).
Writes:
  <DS>/r2_7h_manual_overrides_20261222.csv  (one row per changed region)
  <DS>/imagej_counts_5_100_vision_repeat2_manual7h_20261222/livedead_raw_counts.csv & livedead_summary.csv
  mirror E:/LabToolbox/output/fumehood20_20261218_5_100_astra_repeat2_manual7h_20261222/
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import numpy as np
import pandas as pd

DS = r"F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218"
ANN = os.path.join(DS, 'fumehood20_vision_gt100_20261222', 'fumehood20_vision_gt100_annotations_20261222_art100_500.csv')
RAW = os.path.join(DS, 'imagej_counts_5_100_astra_repeat2', 'livedead_raw_counts.csv')
MDIR = r"F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/Manual_counter_fumehood20_20261222/annotations"
OUT = os.path.join(DS, 'imagej_counts_5_100_astra_repeat2_manual7h_20261222')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218_5_100_astra_repeat2_manual7h_20261222'
K = 1e8 / 46946.10


def main():
    ann = pd.read_csv(ANN, keep_default_na=False)
    prim = {}
    meta = {}
    for _, r in ann[ann.repeat == 'repeat2'].iterrows():
        key = (int(r.field), str(r.time), str(r.channel), int(r.label))
        prim[key] = int(r.primary_contribution)
        meta[key] = (int(r.area_px), str(r.consensus_superclass))
    raw = pd.read_csv(RAW)
    raw['repeat_key'] = 'repeat2'
    # load manual files for repeat2 7h
    by_fc = {}
    for fn in sorted(os.listdir(MDIR)):
        if not (fn.startswith('repeat2__7h') and fn.endswith('.json')):
            continue
        d = json.load(open(os.path.join(MDIR, fn), encoding='utf-8'))
        f = int(d['field']); ch = str(d['channel'])
        pts = d.get('points', [])
        rev = [int(x) for x in d.get('reviewed_regions', [])]
        bylab = {}
        for p in pts:
            lab = int(p.get('region_label'))
            bylab[lab] = bylab.get(lab, 0) + 1
        by_fc[(f, ch)] = dict(file=fn, reviewed=rev, bylab=bylab, n_points=len(pts))
    override_rows = []
    for (f, ch), info in sorted(by_fc.items()):
        all_labels = sorted(k[3] for k in prim if k[0] == f and k[1] == '7h' and k[2] == ch)
        reviewed = set(info['reviewed']) | set(info['bylab'])
        for lab in sorted(reviewed):
            if lab not in all_labels:
                raise ValueError(f'manual region label not in automated big regions: field {f} {ch} L{lab}')
            ai = prim[(f, '7h', ch, lab)]
            mc = int(info['bylab'].get(lab, 0))
            area, sup = meta[(f, '7h', ch, lab)]
            override_rows.append(dict(repeat='repeat 2', time='7h', field=f, channel=ch, label=lab,
                                      area_px=area, consensus_superclass=sup,
                                      ai_primary_before=ai, manual_points=mc, manual_primary=mc,
                                      changed=int(ai != mc), manual_file=info['file'],
                                      reviewed_in_file=int(lab in info['reviewed'])))
    ov = pd.DataFrame(override_rows)
    ov.to_csv(os.path.join(DS, 'r2_7h_manual_overrides_20261222.csv'), index=False, encoding='utf-8-sig')
    # new counts table
    out = raw.copy()
    out['live_vision_before_manual'] = out['live']
    out['dead_vision_before_manual'] = out['dead']
    out['total_vision_before_manual'] = out['total']
    out['g_big_primary_vision_before_manual'] = out['g_big_primary']
    out['r_big_primary_vision_before_manual'] = out['r_big_primary']
    out['manual_changed_regions'] = 0
    out['manual_points'] = 0
    out['manual_files'] = ''
    for i, r in out.iterrows():
        if r['time'] != '7h':
            continue
        f = int(r['field'])
        for ch in ('g', 'r'):
            if (f, ch) not in by_fc:
                continue
            info = by_fc[(f, ch)]
            biglabs = sorted(k[3] for k in prim if k[0] == f and k[1] == '7h' and k[2] == ch)
            reviewed = set(info['reviewed']) | set(info['bylab'])
            big_new = 0
            for lab in biglabs:
                if lab in reviewed:
                    big_new += int(info['bylab'].get(lab, 0))
                else:
                    big_new += prim[(f, '7h', ch, lab)]
            if ch == 'g':
                out.at[i, 'g_big_primary'] = big_new
                out.at[i, 'live'] = int(r['g_small_5_100']) + big_new
            else:
                out.at[i, 'r_big_primary'] = big_new
                out.at[i, 'dead'] = int(r['r_small_5_100']) + big_new
            out.at[i, 'manual_changed_regions'] += len(reviewed)
            out.at[i, 'manual_points'] += info['n_points']
            out.at[i, 'manual_files'] = (str(out.at[i, 'manual_files']) + ' ' + info['file']).strip()
        out.at[i, 'total'] = int(out.at[i, 'live']) + int(out.at[i, 'dead'])
        out.at[i, 'dead_fraction'] = (out.at[i, 'dead'] / out.at[i, 'total']) if out.at[i, 'total'] else np.nan
        out.at[i, 'viability_pct'] = (out.at[i, 'live'] / out.at[i, 'total'] * 100) if out.at[i, 'total'] else np.nan
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(MIRROR, exist_ok=True)
    for d in (OUT, MIRROR):
        out.to_csv(os.path.join(d, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')
    # summary
    rows = []
    for t in ['3h', '7h', '5h']:
        g = out[out.time == t]
        rows.append(dict(time=t, n_fields=len(g),
                         live_mean=g.live.mean(), live_sd=g.live.std(ddof=1),
                         dead_mean=g.dead.mean(), dead_sd=g.dead.std(ddof=1),
                         total_mean=g.total.mean(), total_sd=g.total.std(ddof=1),
                         live_cm2_mean=g.live.mean() * K, live_cm2_sd=g.live.std(ddof=1) * K,
                         dead_cm2_mean=g.dead.mean() * K, dead_cm2_sd=g.dead.std(ddof=1) * K,
                         total_cm2_mean=g.total.mean() * K, total_cm2_sd=g.total.std(ddof=1) * K,
                         dead_fraction_pooled=g.dead.sum() / g.total.sum(),
                         viability_pct_pooled=g.live.sum() / g.total.sum() * 100,
                         count_rule='ASTRA-screened 5-100 px (high-confidence candidate only) + >100 px vision (100-500 artifact=1) + manual review R2 7h (changed regions override; untouched treated reviewed)',
                         population='all fields'))
    rows = sorted(rows, key=lambda x: ['3h', '5h', '7h'].index(x['time']))
    summ = pd.DataFrame(rows)
    for d in (OUT, MIRROR):
        summ.to_csv(os.path.join(d, 'livedead_summary.csv'), index=False, encoding='utf-8-sig')
    print('manual files:', len(by_fc), 'changed regions:', len(ov), 'changed (ai!=manual):', int(ov.changed.sum()),
          'manual points:', int(ov.manual_points.sum()))
    print('repeat2 7h before (live/dead/total):')
    old = raw[raw.time == '7h'].sort_values('field')
    print(old[['field', 'live', 'dead', 'total']].to_string(index=False))
    print('after:')
    print(out[out.time == '7h'].sort_values('field')[['field', 'live', 'dead', 'total', 'manual_changed_regions', 'manual_points']].to_string(index=False))
    print('R2 7h totals before', int(old.total.sum()), 'after', int(out[out.time=='7h'].total.sum()))
    print(summ[['time', 'n_fields', 'live_mean', 'dead_mean', 'total_mean', 'dead_fraction_pooled']].to_string(index=False))


if __name__ == '__main__':
    main()
