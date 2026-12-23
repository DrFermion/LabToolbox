# -*- coding: utf-8 -*-
"""r2_3h_small_object_screen.py — second-stage screening of repeat 2 / 3 h 5–100 px auto components.

Implements ASTRA's recommendations: corrected pixel-based solidity, local ring contrast/SNR, threshold persistence,
local peak count, annulus foreground contamination, sharpness, and a three-way provisional screen
(high-confidence candidate / probable background artifact / ambiguous-review).
"""
from __future__ import annotations
import os
import numpy as np, pandas as pd, tifffile, cv2
from scipy import ndimage as ndi

DS = r"F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218"
OUT = r"E:/LabToolbox/output/r2_3h_small_object_audit_20261222"
OFFSET = 40


def readc(p, ch):
    a = tifffile.imread(p)
    pref = 1 if ch == 'g' else 0
    c = a if a.ndim == 2 else (a[..., pref] if a[..., pref].max() > 0 else a[..., int(np.argmax([a[..., i].max() for i in range(a.shape[-1])]))])
    return np.ascontiguousarray(c.astype(np.uint8))


def comp_features(c, lab, lab_ids, th):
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
        # pixel-based convex hull solidity
        ys, xs = np.where(m)
        pts = np.stack([xs, ys], axis=1).astype(np.int32)
        hull = cv2.convexHull(pts)
        hmask = np.zeros(m.shape, np.uint8)
        cv2.fillConvexPoly(hmask, hull, 1)
        hull_px = int(hmask.sum())
        solidity = float(area / hull_px) if hull_px else 1.0
        if len(pts) >= 5:
            (cx, cy), (w, h), ang = cv2.minAreaRect(pts.astype(np.float32))
            aspect = float(max(w, h) / max(1e-3, min(w, h))) if min(w, h) > 0 else np.nan
        else:
            aspect = 1.0
        extent = float(area / max(1, (y1 - y0) * (x1 - x0)))
        # context crop + ring 2..10 px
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
        # threshold persistence within component pixels
        thr10 = float((vals >= th + 10).mean()); thr20 = float((vals >= th + 20).mean())
        # local peaks inside component (smoothed 3x3 max)
        sm = smooth[sl]; mf = maxfilt[sl]
        pks = (sm == mf) & m & (sm > ring_med + 1)
        n_peaks = int(pks.sum())
        # annulus contamination (wide ring 3–8 px): fraction at/above global threshold and bright threshold
        ann_fg = float((rvw >= th).mean())
        ann_bright = float((rvw >= th + 20).mean())
        lap_mean = float(np.abs(lap[sl][m]).mean())
        grad_mean = float(grad[sl][m].mean())
        rows.append(dict(label=int(idx), area=area, bbox_w=int(x1 - x0), bbox_h=int(y1 - y0),
                         eq_diam=float(2 * np.sqrt(area / np.pi)), solidity_px=solidity, aspect_ratio=aspect,
                         extent=extent, meanI=meanI, maxI=maxI, p90=p90, top25_mean=top,
                         ring_median=ring_med, ring_mad=ring_mad, ring_p75=ring_p75,
                         contrast_mean=contrast_mean, contrast_max=contrast_max,
                         contrast_core=top - ring_med, snr_mean=snr_mean,
                         persist10=thr10, persist20=thr20, n_peaks=n_peaks,
                         ann_fg_frac=ann_fg, ann_bright_frac=ann_bright,
                         lap_mean=lap_mean, grad_mean=grad_mean,
                         cy=float(y0 + ys.mean()), cx=float(x0 + xs.mean())))
    return pd.DataFrame(rows)


def main():
    all_rows = []
    for fld in [1, 2, 3, 4, 5]:
        for ch in ('g', 'r'):
            p = os.path.join(DS, 'repeat 2', '3h', f'{ch}{fld}.tif')
            c = readc(p, ch)
            mode = int(np.bincount(c.ravel(), minlength=256).argmax()); th = mode + OFFSET
            lab, n = ndi.label(c >= th, structure=np.ones((3, 3), dtype=int))
            areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
            ids = (np.where((areas >= 5) & (areas <= 100))[0] + 1).tolist()
            d = comp_features(c, lab, ids, th)
            d.insert(0, 'channel', ch); d.insert(0, 'field', fld)
            d['time'] = '3h'; d['repeat'] = 'repeat 2'
            d['thresh'] = th; d['image_fg_frac'] = float((c >= th).mean())
            all_rows.append(d)
            print(fld, ch, len(d), flush=True)
    df = pd.concat(all_rows, ignore_index=True)
    df.to_csv(os.path.join(OUT, 'r2_3h_small_object_features_v3.csv'), index=False, encoding='utf-8-sig')
    print('total', len(df))


if __name__ == '__main__':
    main()
