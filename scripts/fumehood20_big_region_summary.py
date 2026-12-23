# -*- coding: utf-8 -*-
"""fumehood20_big_region_summary.py — E/dense-aggregate and >500 px class summary by group.

Reads the frozen Flash-vision annotation table + raw TIFF foreground masks and writes:
  <DS>/fumehood20_big_region_summary_20261221.csv  (long: repeat,time,channel,scope,superclass)
  <DS>/fumehood20_vision_audit_metrics_20261221.csv (independent Sol audit confusion/precision/recall/count error)
Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/fumehood20_big_region_summary.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common

import numpy as np
import pandas as pd
import tifffile

DS = common.DS_ROOT
MIR1 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit'
MIR2 = 'E:/LabToolbox/output/fumehood20_20261218_clumpsplit_repeat2'
IC = {'repeat 1': 'imagej_counts_clumpsplit', 'repeat 2': 'imagej_counts_clumpsplit_repeat2'}
MIR = {'repeat 1': MIR1, 'repeat 2': MIR2}
PX_AREA = 46946.10 / (1392 * 1040)
AUDIT_DIR = os.path.join(common.BIG_VISION_PKG, 'audit')
AUDIT_MAP = os.path.join(AUDIT_DIR, 'audit_sample_map.csv')
AUDIT_SOL_ORIG = os.path.join(AUDIT_DIR, 'sol_audit_results.csv')
AUDIT_SOL_STRICT = os.path.join(AUDIT_DIR, 'sol_audit_strict_results.csv')


def main():
    ann = common.load_big_region_annotations()
    excl = common.load_exclusions(os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv'),
                                  expected=common.EXPECTED_EXCLUSIONS)
    raw = {}
    for rep in ('repeat 1', 'repeat 2'):
        raw[rep] = pd.read_csv(os.path.join(DS, IC[rep], 'livedead_raw_counts.csv'))

    # foreground pixel counts per (rep,time,field,channel)
    fg = {}
    for rep in ('repeat 1', 'repeat 2'):
        for _, r in raw[rep].iterrows():
            for ch in ('g', 'r'):
                img = tifffile.imread(os.path.join(DS, rep, r.time, f'{ch}{int(r.field)}.tif'))[..., 1 if ch == 'g' else 0]
                bg = int(np.bincount(img.ravel()).argmax())
                fg[(rep, r.time, int(r.field), ch)] = int((img >= bg + 40).sum())

    rows = []
    for scope in ('included', 'all'):
        for rep in ('repeat 1', 'repeat 2'):
            for time in ('3h', '5h', '7h'):
                for ch in ('g', 'r'):
                    sub_raw = raw[rep][raw[rep].time == time]
                    if scope == 'included':
                        if rep == 'repeat 2':
                            sub_raw = sub_raw[~sub_raw.field.astype(int).map(lambda f: (time, f) in excl)]
                    fields = [int(f) for f in sub_raw.field]
                    if not fields:
                        continue
                    a = ann[(ann.repeat_key == ('repeat1' if rep == 'repeat 1' else 'repeat2')) &
                            (ann.time == time) & (ann.channel == ch) &
                            (ann.field.isin(fields))]
                    fg_sum = sum(fg[(rep, time, f, ch)] for f in fields)
                    for sup in ('resolved', 'dense_aggregate', 'artifact', 'uncertain'):
                        g = a[a.consensus_superclass == sup]
                        rows.append(dict(repeat=rep, time=time, channel=ch, scope=scope,
                                         n_fields=len(fields), superclass=sup,
                                         n_regions=len(g), area_px=int(g.area_px.sum()),
                                         area_um2=round(float(g.area_px.sum()) * PX_AREA, 2),
                                         fg_px=int(fg_sum),
                                         area_frac_fg_pct=round(float(g.area_px.sum()) / fg_sum * 100, 3) if fg_sum else np.nan,
                                         legacy_peaks_p40=int(g.n_peaks_p40.sum()),
                                         primary_contribution=int(g.primary_contribution.sum()),
                                         option2_contribution=int(g.option2_contribution.sum()),
                                         option3_contribution=int(g.option3_contribution.sum())))
    out = pd.DataFrame(rows)
    out_path = os.path.join(DS, 'fumehood20_big_region_summary_20261221.csv')
    out.to_csv(out_path, index=False, encoding='utf-8-sig')
    for m in (MIR1, MIR2):
        out.to_csv(os.path.join(m, os.path.basename(out_path)), index=False, encoding='utf-8-sig')
    print('saved', out_path, 'rows', len(out))
    print(out[out.scope == 'included'][['repeat', 'time', 'channel', 'superclass', 'n_regions', 'area_frac_fg_pct',
                                        'legacy_peaks_p40', 'primary_contribution']].round(2).to_string(index=False))

    # Independent audit metrics (if scratch audit files exist); both Sol rubrics reported
    for tag, path in (('sol_same_rubric', AUDIT_SOL_ORIG), ('sol_strict_rubric', AUDIT_SOL_STRICT)):
        if not os.path.exists(AUDIT_MAP) or not os.path.exists(path):
            continue
        m = pd.read_csv(AUDIT_MAP); s = pd.read_csv(path)
        d = m.merge(s, on='audit_id')
        sol_sup = d['sol_class'].map({'A': 'resolved', 'F': 'resolved', 'E': 'dense_aggregate',
                                      'B': 'artifact', 'C': 'artifact', 'D': 'artifact', 'G': 'uncertain'})
        y = (sol_sup == 'resolved').to_numpy().astype(bool)
        p = (d['resolved_count_final'].to_numpy() > 0)
        tp = int(np.sum(np.logical_and(y, p))); fp = int(np.sum(np.logical_and(~y, p)))
        fnn = int(np.sum(np.logical_and(y, ~p))); tn = int(np.sum(np.logical_and(~y, ~p)))
        ref_cnt = pd.to_numeric(d['sol_resolved_count'], errors='coerce').fillna(0).to_numpy()
        pred_cnt = d['resolved_count_final'].to_numpy()
        both = np.logical_and(y, p)
        metric = dict(audit=tag, n=len(d), tp=tp, fp=fp, fn=fnn, tn=tn,
                      precision=round(tp / (tp + fp), 4) if tp + fp else np.nan,
                      recall=round(tp / (tp + fnn), 4) if tp + fnn else np.nan,
                      accuracy=round((tp + tn) / len(d), 4),
                      mean_pred=round(float(pred_cnt.mean()), 3), mean_ref=round(float(ref_cnt.mean()), 3),
                      mae_all=round(float(np.abs(pred_cnt - ref_cnt).mean()), 3),
                      mae_both_positive=round(float(np.abs(pred_cnt[both] - ref_cnt[both]).mean()), 3) if both.any() else np.nan,
                      bias_both_positive=round(float((pred_cnt[both] - ref_cnt[both]).mean()), 3) if both.any() else np.nan)
        mp = os.path.join(DS, f'fumehood20_vision_audit_metrics_20261221_{tag}.csv')
        pd.DataFrame([metric]).to_csv(mp, index=False, encoding='utf-8-sig')
        for mdir in (MIR1, MIR2):
            pd.DataFrame([metric]).to_csv(os.path.join(mdir, os.path.basename(mp)), index=False, encoding='utf-8-sig')
        print('audit', metric)


if __name__ == '__main__':
    main()
