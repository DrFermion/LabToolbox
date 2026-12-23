# -*- coding: utf-8 -*-
"""screen_all_fumehood20_5_100.py — compute ASTRA-recommended features and screen categories for EVERY
5–100 px auto component in both fumehood20 repeats.

Feature definitions follow the 2026-12-22 ASTRA consultation (see
`r2_3h_small_object_audit_20261222/ASTRA_consultation_20261222.txt`):
  * threshold = channel histogram mode + 40; 8-connected scipy.ndimage.label
  * local ring = pixels at 2–3 px from the component; contrast_mean = component mean − ring median;
    snr_mean = contrast_mean / max(ring MAD*1.4826, 3); contrast_max = component max − ring median;
  * pixel-based convex-hull solidity, min-area-rect aspect ratio;
  * screen categories (ASTRA standard):
      high_confidence_candidate: contrast_mean >= 30 & snr_mean >= 5 & contrast_max >= 40
                                 & solidity_px >= 0.75 & aspect_ratio <= 3.5
      probable_background_artifact: contrast_mean < 20 & snr_mean < 3
      ambiguous_review: otherwise
Writes all_small_object_features_v3.csv + per-field screening summary under output/fumehood20_astra_screen_20261222.
"""
from __future__ import annotations
import os, sys, time
import numpy as np, pandas as pd, tifffile, cv2
from scipy import ndimage as ndi

DS = r"F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218"
OUT = r"E:/LabToolbox/output/fumehood20_astra_screen_20261222"
OFFSET = 40


def readc(p, ch):
    a = tifffile.imread(p)
    if a.ndim == 2:
        c = a
    else:
        pref = 1 if ch == 'g' else 0
        scores = [int(a[..., i].max()) for i in range(a.shape[-1])]
        c = a[..., pref] if (pref < a.shape[-1] and scores[pref] > 0) else a[..., int(np.argmax(scores))]
    if c.dtype != np.uint8:
        mx = float(c.max())
        c = np.clip(c.astype(np.float32) * (255.0 / mx), 0, 255).astype(np.uint8) if mx > 0 else np.zeros_like(c, np.uint8)
    return np.ascontiguousarray(c)


def comp_features(c, lab, lab_ids, th):
    """Per-component features; returns DataFrame indexed in the same order as lab_ids."""
    H, W = c.shape
    objs = ndi.find_objects(lab)
    smooth = ndi.gaussian_filter(c.astype(np.float32), 0.6)
    maxfilt = ndi.maximum_filter(smooth, size=3, mode='constant', cval=-1)
    lap = cv2.Laplacian(c.astype(np.float32), cv2.CV_32F)
    gx = cv2.Sobel(c.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(c.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3)
    grad = np.sqrt(gx * gx + gy * gy)
    rows = []
    for idx in lab_ids:
        sl = objs[idx - 1]
        y0, y1 = sl[0].start, sl[0].stop; x0, x1 = sl[1].start, sl[1].stop
        m = (lab[sl] == idx)
        area = int(m.sum())
        vals = c[sl][m].astype(float)
        ys, xs = np.where(m)
        pts = np.stack([xs, ys], axis=1).astype(np.int32)
        hull = cv2.convexHull(pts)
        hmask = np.zeros(m.shape, np.uint8)
        cv2.fillConvexPoly(hmask, hull, 1)
        hull_px = int(hmask.sum())
        solidity = float(area / hull_px) if hull_px else 1.0
        if len(pts) >= 2:
            (cx, cy), (w, h), ang = cv2.minAreaRect(pts.astype(np.float32))
            aspect = float(max(w, h) / max(1e-3, min(w, h))) if min(w, h) > 0 else 1.0
        else:
            aspect = 1.0
        extent = float(area / max(1, (y1 - y0) * (x1 - x0)))
        pad = 10
        yb0, yb1 = max(0, y0 - pad), min(H, y1 + pad)
        xb0, xb1 = max(0, x0 - pad), min(W, x1 + pad)
        sub = c[yb0:yb1, xb0:xb1].astype(float)
        ms = np.zeros(sub.shape, bool)
        ms[(y0 - yb0):(y1 - yb0), (x0 - xb0):(x1 - xb0)] = m
        ring_loc = ndi.binary_dilation(ms, iterations=3) & ~ndi.binary_dilation(ms, iterations=1)
        ring_wide = ndi.binary_dilation(ms, iterations=8) & ~ndi.binary_dilation(ms, iterations=3)
        rv = sub[ring_loc] if ring_loc.any() else np.array([0.0])
        rvw = sub[ring_wide] if ring_wide.any() else np.array([0.0])
        ring_med = float(np.median(rv))
        ring_mad = float(np.median(np.abs(rv - ring_med)) * 1.4826)
        ring_p75 = float(np.percentile(rv, 75))
        meanI = float(vals.mean()); maxI = float(vals.max()); p90 = float(np.percentile(vals, 90))
        top = float(np.mean(np.sort(vals)[-max(1, int(np.ceil(0.25 * len(vals)))):]))
        contrast_mean = meanI - ring_med
        contrast_max = maxI - ring_med
        snr_mean = contrast_mean / max(ring_mad, 3.0)
        thr10 = float((vals >= th + 10).mean()); thr20 = float((vals >= th + 20).mean())
        sm = smooth[sl]; mf = maxfilt[sl]
        pks = (sm == mf) & m & (sm > ring_med + 1)
        n_peaks = int(pks.sum())
        ann_fg = float((rvw >= th).mean())
        ann_bright = float((rvw >= th + 20).mean())
        lap_mean = float(np.abs(lap[sl][m]).mean())
        grad_mean = float(grad[sl][m].mean())
        rows.append(dict(label=int(idx), area=area, bbox_w=int(x1 - x0), bbox_h=int(y1 - y0),
                         eq_diam=float(2 * np.sqrt(area / np.pi)), solidity_px=solidity,
                         aspect_ratio=aspect, extent=extent, meanI=meanI, maxI=maxI, p90=p90,
                         top25_mean=top, ring_median=ring_med, ring_mad=ring_mad, ring_p75=ring_p75,
                         contrast_mean=contrast_mean, contrast_max=contrast_max,
                         contrast_core=top - ring_med, snr_mean=snr_mean,
                         persist10=thr10, persist20=thr20, n_peaks=n_peaks,
                         ann_fg_frac=ann_fg, ann_bright_frac=ann_bright,
                         lap_mean=lap_mean, grad_mean=grad_mean,
                         cy=float(y0 + ys.mean()), cx=float(x0 + xs.mean())))
    return pd.DataFrame(rows)


def add_screen(df):
    hc = ((df.contrast_mean >= 30) & (df.snr_mean >= 5) & (df.contrast_max >= 40) &
          (df.solidity_px >= 0.75) & (df.aspect_ratio <= 3.5))
    art = (df.contrast_mean < 20) & (df.snr_mean < 3)
    df['screen_category'] = np.where(hc, 'high_confidence_candidate',
                                     np.where(art, 'probable_background_artifact', 'ambiguous_review'))
    return df


def discover(repdir):
    import re
    fields = set()
    for tok in ('3h', '5h', '7h'):
        d = os.path.join(repdir, tok)
        for fn in os.listdir(d):
            mm = re.match(r'^[gr](\d+)\.tif{1,2}$', fn, re.I)
            if mm:
                fields.add(int(mm.group(1)))
    return sorted(fields)


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    all_rows = []
    for rep_key, repdir, rep_label in (('repeat1', 'repeat 1', 'repeat 1'), ('repeat2', 'repeat 2', 'repeat 2')):
        fields = discover(os.path.join(DS, repdir))
        print(f'{rep_key} fields {fields}', flush=True)
        for tok in ('3h', '5h', '7h'):
            for fld in fields:
                gp = os.path.join(DS, repdir, tok, f'g{fld}.tif')
                rp = os.path.join(DS, repdir, tok, f'r{fld}.tif')
                if not (os.path.exists(gp) and os.path.exists(rp)):
                    continue
                for ch, p in (('g', gp), ('r', rp)):
                    c = readc(p, ch)
                    mode = int(np.bincount(c.ravel(), minlength=256).argmax()); th = mode + OFFSET
                    lab, n = ndi.label(c >= th, structure=np.ones((3, 3), dtype=int))
                    areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
                    ids = (np.where((areas >= 5) & (areas <= 100))[0] + 1).tolist()
                    d = comp_features(c, lab, ids, th)
                    d.insert(0, 'channel', ch); d.insert(0, 'field', fld); d.insert(0, 'time', tok)
                    d.insert(0, 'repeat_key', rep_key); d.insert(0, 'repeat', rep_label)
                    d['image'] = f'{tok}/{ch}{fld}.tif'
                    d['thresh'] = th; d['image_fg_frac'] = float((c >= th).mean())
                    all_rows.append(d)
                    print(f'{rep_key} {tok} f{fld}{ch}: {len(d)} small  ({time.time()-t0:.0f}s)', flush=True)
    df = pd.concat(all_rows, ignore_index=True)
    df = add_screen(df)
    df.to_csv(os.path.join(OUT, 'all_small_object_features_v3.csv'), index=False, encoding='utf-8-sig')
    # per-field summary
    tab = pd.crosstab([df.repeat_key, df.time, df.field, df.channel], df.screen_category)
    for col in ('high_confidence_candidate', 'ambiguous_review', 'probable_background_artifact'):
        if col not in tab.columns:
            tab[col] = 0
    tab = tab.reset_index()
    tab['total_original_small'] = tab['high_confidence_candidate'] + tab['ambiguous_review'] + tab['probable_background_artifact']
    tab['hc_pct'] = (tab['high_confidence_candidate'] / tab['total_original_small'] * 100).round(1)
    tab.to_csv(os.path.join(OUT, 'all_small_object_screening_summary.csv'), index=False, encoding='utf-8-sig')
    print('TOTAL components', len(df))
    print(df.groupby(['repeat_key', 'time'])['screen_category'].value_counts().unstack(fill_value=0).to_string())
    print('wrote', OUT, f'elapsed {time.time()-t0:.0f}s')


if __name__ == '__main__':
    main()
