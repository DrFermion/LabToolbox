# -*- coding: utf-8 -*-
"""analyze_r2_3h_small_objects.py — characterise the 5–100 px auto components in repeat 2 / 3 h."""
from __future__ import annotations
import os, json
import numpy as np, pandas as pd, tifffile, cv2
from scipy import ndimage as ndi
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

DS = r"F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/LIVE-DEAD_316L-control-fumehood-20min_20261218"
OUT = r"E:/LabToolbox/output/r2_3h_small_object_audit_20261222"
os.makedirs(OUT, exist_ok=True)


def readc(p, ch):
    a = tifffile.imread(p)
    pref = 1 if ch == 'g' else 0
    c = a if a.ndim == 2 else (a[..., pref] if a[..., pref].max() > 0 else a[..., int(np.argmax([a[..., i].max() for i in range(a.shape[-1])]))])
    return np.ascontiguousarray(c.astype(np.uint8))


def label_img(c):
    mode = int(np.bincount(c.ravel(), minlength=256).argmax())
    lab, n = ndi.label(c >= mode + 40, structure=np.ones((3, 3), dtype=int))
    return lab, n, mode


def features(c, lab, ids):
    rows = []
    objs = ndi.find_objects(lab)
    H, W = c.shape
    for idx in ids:
        sl = objs[idx - 1]
        y0, y1 = max(0, sl[0].start - 2), min(H, sl[0].stop + 2)
        x0, x1 = max(0, sl[1].start - 2), min(W, sl[1].stop + 2)
        yb0, yb1 = max(0, sl[0].start - 6), min(H, sl[0].stop + 6)
        xb0, xb1 = max(0, sl[1].start - 6), min(W, sl[1].stop + 6)
        comp = (lab[sl] == idx).astype(np.uint8)
        area = int(comp.sum())
        cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cnt = max(cnts, key=cv2.contourArea) if cnts else None
        if cnt is not None:
            hull = cv2.convexHull(cnt)
            solidity = float(area / max(1.0, cv2.contourArea(hull)))
            perim = float(cv2.arcLength(cnt, True))
            rect = cv2.minAreaRect(cnt)
            (w, h) = rect[1]
            aspect = float(max(w, h) / max(1e-3, min(w, h)))
        else:
            solidity, perim, aspect = np.nan, np.nan, np.nan
        ys, xs = np.where(comp)
        cy = float(sl[0].start + ys.mean()); cx = float(sl[1].start + xs.mean())
        m = comp.astype(bool)
        vals = c[sl][m].astype(float)
        sub = c[yb0:yb1, xb0:xb1].astype(float)
        msub = np.zeros(sub.shape, bool)
        msub[max(0, sl[0].start - yb0):max(0, sl[0].stop - yb0), max(0, sl[1].start - xb0):max(0, sl[1].stop - xb0)] = m
        ring = ndi.binary_dilation(msub, iterations=3) & ~ndi.binary_dilation(msub, iterations=1)
        rv = sub[ring] if ring.any() else np.array([0.0])
        ring_med = float(np.median(rv)); ring_mad = float(np.median(np.abs(rv - ring_med)) * 1.4826)
        meanI = float(vals.mean()); maxI = float(vals.max())
        # intensity curvature inside component (mean |Laplacian| within eroded mask)
        lap = cv2.Laplacian(c.astype(np.float32), cv2.CV_32F)
        lapm = float(np.abs(lap[sl][m]).mean())
        rows.append(dict(field=None, channel=None, label=int(idx), area=area, bbox_w=int(sl[1].stop - sl[1].start),
                         bbox_h=int(sl[0].stop - sl[0].start), solidity=solidity, perimeter=perim,
                         aspect_ratio=aspect, eq_diam=float(2 * np.sqrt(area / np.pi)),
                         meanI=meanI, maxI=maxI, p90=float(np.percentile(vals, 90)),
                         ring_median=ring_med, ring_mad=ring_mad,
                         contrast_mean=meanI - ring_med, contrast_max=maxI - ring_med,
                         snr_mean=(meanI - ring_med) / max(ring_mad, 1.0), lap_mean=lapm))
    return rows


def montage(c, lab, ids, out_png, title, ncol=10, tile=34, seed=0, mode='raw'):
    rng = np.random.default_rng(seed)
    ids = list(ids)
    k = min(len(ids), ncol * 8)
    ids = rng.choice(ids, size=k, replace=False) if len(ids) > k else np.array(ids)
    nrow = int(np.ceil(k / ncol))
    H, W = c.shape
    vmax = max(60.0, float(np.percentile(c, 99.7)))
    fig, axes = plt.subplots(nrow, ncol, figsize=(ncol * 1.25, nrow * 1.38))
    axes = np.atleast_2d(axes)
    for ax in axes.flat:
        ax.axis('off')
    objs = ndi.find_objects(lab)
    for ax, idx in zip(axes.flat, ids):
        sl = objs[idx - 1]
        cy = (sl[0].start + sl[0].stop) // 2; cx = (sl[1].start + sl[1].stop) // 2
        y0 = max(0, cy - tile // 2); x0 = max(0, cx - tile // 2)
        crop = c[y0:y0 + tile, x0:x0 + tile].astype(float)
        if mode == 'enh':
            lo, hi = np.percentile(crop, 2), max(np.percentile(crop, 99), np.percentile(crop, 2) + 5)
            disp = np.clip((crop - lo) / (hi - lo), 0, 1)
            ax.imshow(disp, cmap='gray', vmin=0, vmax=1, interpolation='nearest')
        else:
            ax.imshow(crop, cmap='gray', vmin=0, vmax=vmax, interpolation='nearest')
        vals = c[sl][lab[sl] == idx]
        ax.set_title(f'#{idx} A{int((lab[sl]==idx).sum())} I{int(vals.mean())}', fontsize=5.8, pad=1.5)
        # draw contour of component
        m = (lab[sl] == idx).astype(np.uint8)
        cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in cnts:
            pts = cnt[:, 0, :].astype(float)
            ax.plot(pts[:, 0] + sl[1].start - x0, pts[:, 1] + sl[0].start - y0, color='#00e5ff', lw=0.5)
    fig.suptitle(title, fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.965), pad=0.25)
    fig.savefig(out_png, dpi=160)
    plt.close(fig)


def overview():
    fields = [1, 2, 3, 4, 5]
    fig, axes = plt.subplots(2, 5, figsize=(15, 6.5))
    for ri, ch in enumerate(('g', 'r')):
        for ci, fld in enumerate(fields):
            c = readc(os.path.join(DS, 'repeat 2', '3h', f'{ch}{fld}.tif'), ch)
            lab, n, m = label_img(c)
            areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
            nsmall = int(((areas >= 5) & (areas <= 100)).sum())
            vmax = max(60, float(np.percentile(c, 99.7)))
            ax = axes[ri, ci]
            ax.imshow(c, cmap='gray', vmin=0, vmax=vmax, interpolation='nearest')
            ax.set_title(f"{'Green' if ch=='g' else 'Red'} f{fld}: {nsmall} small, fg {100*(c>=m+40).mean():.1f}%", fontsize=8)
            ax.axis('off')
    fig.suptitle('Repeat 2 · 3 h raw images — 5–100 px auto counts and foreground fraction (threshold = mode + 40)', fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(OUT, 'r2_3h_raw_overview.png'), dpi=160)
    plt.close(fig)


def main():
    rows = []
    for fld in [1, 2, 3, 4, 5]:
        for ch in ('g', 'r'):
            p = os.path.join(DS, 'repeat 2', '3h', f'{ch}{fld}.tif')
            c = readc(p, ch); lab, n, mode = label_img(c)
            areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
            ids = (np.where((areas >= 5) & (areas <= 100))[0] + 1).tolist()
            rr = features(c, lab, ids)
            for r in rr:
                r['field'] = fld; r['channel'] = ch
            rows.extend(rr)
            if (fld, ch) in ((1, 'g'), (5, 'r'), (4, 'r'), (2, 'g'), (5, 'g')):
                tag = f'r2_3h_f{fld}{ch}_small_montage_raw.png'
                montage(c, lab, ids, os.path.join(OUT, tag),
                        f'R2 3h f{fld} {"green" if ch=="g" else "red"} — {len(ids)} small auto components (random 80; raw display; cyan outline = 5–100 px component; label: id, area px, mean intensity)', seed=fld * 10 + (0 if ch == 'g' else 1))
                montage(c, lab, ids, os.path.join(OUT, f'r2_3h_f{fld}{ch}_small_montage_enh.png'),
                        f'R2 3h f{fld} {"green" if ch=="g" else "red"} — same components (per-tile contrast stretched for morphology)',
                        seed=fld * 10 + (0 if ch == 'g' else 1), mode='enh')
    # reference R2 7h f1g and f5r montages
    for fld, ch in ((1, 'g'), (5, 'r')):
        c = readc(os.path.join(DS, 'repeat 2', '7h', f'{ch}{fld}.tif'), ch); lab, n, mode = label_img(c)
        areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
        ids = (np.where((areas >= 5) & (areas <= 100))[0] + 1).tolist()
        montage(c, lab, ids, os.path.join(OUT, f'r2_7h_f{fld}{ch}_small_montage_raw.png'),
                f'R2 7h f{fld} {"green" if ch=="g" else "red"} — {len(ids)} small auto components (reference; raw display)', seed=99 + fld)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, 'r2_3h_small_component_features.csv'), index=False, encoding='utf-8-sig')
    print('components', len(df), 'written', OUT)
    print(df.groupby(['field', 'channel']).agg(n=('label', 'size'), meanI_med=('meanI', 'median'), area_med=('area', 'median'),
          snr_med=('snr_mean', 'median'), solidity_med=('solidity', 'median')).round(1).to_string())
    overview()


if __name__ == '__main__':
    main()
