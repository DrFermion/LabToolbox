# -*- coding: utf-8 -*-
"""fumehood20_qc_table.py — LIVE-DEAD_316L-control-fumehood-20min_20261218 (repeat 1): 采集质量表 (曝光 / 亮度 / 大团块占比)

读每张 tif 的 ImageDescription 曝光 + DateTime + 像素统计 (前景掩膜与计数同一口径: 通道直方图众数 + 40, >=, 8-连通):
  mean_gray, p99.9, n_pix_255 / frac_pix_255 (exact pixels at 255), fg_frac (前景像素占比),
  n_big (>500 px 连通域数), big_px_frac (>500 px 占比), n_counted (current livedead_raw_counts live/dead),
  datetime (TIFF DateTime), pair_delay_s / pair_delay_flag (|g - r| capture time gap within a field; flag > 60 s)
2026-12-20 修: 旧版用严格 >40, 与交付计数 (>= mode+40) 不一致 → 67 格差异; 现统一为 >= mode+40。
2026-12-21: 加 n_pix_255/frac_pix_255 与成对采集时间差 (ASTRA review F5/F6); n_counted 跟随当前 raw 计数。
输出: <dataset>/imagej_counts*/acquisition_qc.csv (+ mirror)
"""
from __future__ import annotations

import argparse
import os
import re

import numpy as np
import pandas as pd
import tifffile
from scipy import ndimage as ndi

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218')
REP = os.path.join(DS, 'repeat 1')
OUT = os.path.join(DS, 'imagej_counts')
MIRROR = 'E:/LabToolbox/output/fumehood20_20261218'


def exposure_of(tif):
    with tifffile.TiffFile(tif) as tf:
        d = {t.name: str(t.value) for t in tf.pages[0].tags.values()}
    m = re.search(r'Exposure:\s*([\d\s.:]+)', d.get('ImageDescription', ''))
    if not m:
        return np.nan
    parts = [p for p in m.group(1).replace(' ', '').split(':') if p != '']
    h, mi, sec = int(parts[0]), int(parts[1]), float(parts[2])
    return h * 3600 + mi * 60 + sec


def datetime_of(tif):
    """TIFF DateTime tag e.g. '12/21/2026 06:13:07.717 PM' -> pandas Timestamp."""
    from datetime import datetime
    with tifffile.TiffFile(tif) as tf:
        v = tf.pages[0].tags.get('DateTime')
        raw = str(v.value) if v is not None else ''
    for fmt in ('%m/%d/%Y %I:%M:%S.%f %p', '%m/%d/%Y %I:%M:%S %p', '%Y:%m:%d %H:%M:%S'):
        try:
            return datetime.strptime(raw.strip().replace(chr(13), '').replace(chr(10), ''), fmt)
        except ValueError:
            continue
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ic-dir', default=OUT)
    ap.add_argument('--mirror', default=MIRROR)
    ap.add_argument('--repdir', default=REP)
    a = ap.parse_args()
    out, mirror = a.ic_dir, a.mirror
    raw = pd.read_csv(os.path.join(out, 'livedead_raw_counts.csv'))
    rows = []
    for _, r in raw.iterrows():
        for ch, col in (('g', 'g_image'), ('r', 'r_image')):
            fn = r[col]
            p = os.path.join(a.repdir, fn)
            arr = tifffile.imread(p)
            c = arr[..., 1 if ch == 'g' else 0].astype(np.uint8)
            bg = int(np.bincount(c.ravel()).argmax())
            bw = c >= bg + 40  # same mask as the counting run (2026-12-20)
            lab, k = ndi.label(bw, structure=np.ones((3, 3)))
            nbig = bigpx = 0
            if k:
                sz = np.bincount(lab.ravel())[1:]
                nbig = int((sz > 500).sum())
                bigpx = int(sz[sz > 500].sum())
            rows.append(dict(time=r.time, field=int(r.field), channel=ch,
                             filename=fn, exposure_s=exposure_of(p),
                             mean_gray=float(c.mean()),
                             p999=float(np.percentile(c, 99.9)),
                             n_pix_255=int((c == 255).sum()),
                             frac_pix_255=float((c == 255).mean()),
                             fg_frac=float(bw.mean()),
                             n_big=nbig, big_px_frac=bigpx / c.size,
                             n_counted=int(r.live if ch == 'g' else r.dead),
                             datetime=datetime_of(p)))
    qc = pd.DataFrame(rows)
    # paired acquisition delay: |DateTime(g) - DateTime(r)| for each field
    delays = {}
    for (t, f), g in qc.groupby(['time', 'field']):
        d = {row.channel: row.datetime for _, row in g.iterrows()}
        dg, dr = d.get('g'), d.get('r')
        if dg is not None and dr is not None:
            delays[(t, int(f))] = abs((dg - dr).total_seconds())
        else:
            delays[(t, int(f))] = np.nan
    qc['pair_delay_s'] = [delays.get((row.time, int(row.field)), np.nan) for _, row in qc.iterrows()]
    qc['pair_delay_flag'] = qc['pair_delay_s'] > 60
    qc['datetime'] = qc['datetime'].apply(lambda x: x.strftime('%Y-%m-%d %H:%M:%S.%f') if x is not None else '')
    qc.to_csv(os.path.join(out, 'acquisition_qc.csv'), index=False, encoding='utf-8-sig')
    os.makedirs(mirror, exist_ok=True)
    qc.to_csv(os.path.join(mirror, 'acquisition_qc.csv'), index=False, encoding='utf-8-sig')
    pd.set_option('display.width', 250)
    print(qc.to_string(index=False))
    for (t, ch), g in qc.groupby(['time', 'channel']):
        print(t, ch, 'exposure', sorted(g.exposure_s.round(3).tolist()),
              'mean_gray %.2f-%.2f' % (g.mean_gray.min(), g.mean_gray.max()),
              'n_big max', int(g.n_big.max()))


if __name__ == '__main__':
    main()
