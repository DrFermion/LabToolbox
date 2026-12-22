# -*- coding: utf-8 -*-
"""ASTRA-consulted 5–100 px component screening for the fumehood20 LIVE/DEAD pipeline.

Every threshold component in ``[minpx, maxpx]`` is described by local-ring contrast/SNR,
pixel-based convex-hull solidity, aspect ratio, threshold persistence, local peaks and
sharpness features, and assigned to one of three categories:

* ``high_confidence_candidate`` — contrast_mean ≥ 30, snr_mean ≥ 5, contrast_max ≥ 40,
  solidity_px ≥ 0.75, aspect_ratio ≤ 3.5;
* ``probable_background_artifact`` — contrast_mean < 20 AND snr_mean < 3;
* ``ambiguous_review`` — everything else.

Threshold = channel histogram mode + 40 (8-connected scipy.ndimage.label).
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
from scipy import ndimage as ndi

try:
    import cv2
except Exception:  # noqa: BLE001
    cv2 = None

from .constants import (
    AMBIGUOUS, ASTRA_ARTIFACT_CONTRAST_MAX, ASTRA_ARTIFACT_SNR_MAX,
    ASTRA_ASPECT_MAX, ASTRA_CONTRAST_MAX_MIN, ASTRA_CONTRAST_MEAN_MIN,
    ASTRA_SNR_MAD_FLOOR, ASTRA_SNR_MEAN_MIN, ASTRA_SOLIDITY_MIN,
    BACKGROUND_OFFSET, HIGH_CONFIDENCE, ORDER, PROBABLE_ARTIFACT,
    SCREEN_CATEGORIES, SMALL_MAX_PX, SMALL_MIN_PX,
)
from .imageio import field_pairs, read_channel, repeat_key_from_dir

FEATURE_COLUMNS = [
    "label", "area", "bbox_w", "bbox_h", "eq_diam", "solidity_px", "aspect_ratio",
    "extent", "meanI", "maxI", "p90", "top25_mean", "ring_median", "ring_mad",
    "ring_p75", "contrast_mean", "contrast_max", "contrast_core", "snr_mean",
    "persist10", "persist20", "n_peaks", "ann_fg_frac", "ann_bright_frac",
    "lap_mean", "grad_mean", "cy", "cx",
]


def _require_cv2():
    if cv2 is None:
        raise ImportError("fumehood20 screening requires opencv-python (install labtoolbox[image])")


def component_features(c, lab, lab_ids, th):
    """Per-component features in the exact order of ``lab_ids``.

    Parameters
    ----------
    c : 2-D uint8 array
    lab : 2-D int array from scipy.ndimage.label(..., structure=ones((3,3)))
    lab_ids : iterable of 1-based labels in [minpx, maxpx]
    th : int threshold used to produce ``lab``
    """
    _require_cv2()
    lab_ids = list(lab_ids)
    if not lab_ids:
        return pd.DataFrame(columns=FEATURE_COLUMNS)
    H, W = c.shape
    objs = ndi.find_objects(lab)
    smooth = ndi.gaussian_filter(c.astype(np.float32), 0.6)
    maxfilt = ndi.maximum_filter(smooth, size=3, mode="constant", cval=-1)
    lap = cv2.Laplacian(c.astype(np.float32), cv2.CV_32F)
    gx = cv2.Sobel(c.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(c.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3)
    grad = np.sqrt(gx * gx + gy * gy)
    rows = []
    for idx in lab_ids:
        sl = objs[idx - 1]
        y0, y1 = sl[0].start, sl[0].stop
        x0, x1 = sl[1].start, sl[1].stop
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
            (_, _), (w, h), _ = cv2.minAreaRect(pts.astype(np.float32))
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
        meanI = float(vals.mean())
        maxI = float(vals.max())
        p90 = float(np.percentile(vals, 90))
        top = float(np.mean(np.sort(vals)[-max(1, int(np.ceil(0.25 * len(vals)))):]))
        contrast_mean = meanI - ring_med
        contrast_max = maxI - ring_med
        snr_mean = contrast_mean / max(ring_mad, ASTRA_SNR_MAD_FLOOR)
        thr10 = float((vals >= th + 10).mean())
        thr20 = float((vals >= th + 20).mean())
        sm = smooth[sl]
        mf = maxfilt[sl]
        pks = (sm == mf) & m & (sm > ring_med + 1)
        n_peaks = int(pks.sum())
        ann_fg = float((rvw >= th).mean())
        ann_bright = float((rvw >= th + 20).mean())
        lap_mean = float(np.abs(lap[sl][m]).mean())
        grad_mean = float(grad[sl][m].mean())
        rows.append(dict(
            label=int(idx), area=area, bbox_w=int(x1 - x0), bbox_h=int(y1 - y0),
            eq_diam=float(2 * np.sqrt(area / np.pi)), solidity_px=solidity,
            aspect_ratio=aspect, extent=extent, meanI=meanI, maxI=maxI, p90=p90,
            top25_mean=top, ring_median=ring_med, ring_mad=ring_mad, ring_p75=ring_p75,
            contrast_mean=contrast_mean, contrast_max=contrast_max,
            contrast_core=top - ring_med, snr_mean=snr_mean,
            persist10=thr10, persist20=thr20, n_peaks=n_peaks,
            ann_fg_frac=ann_fg, ann_bright_frac=ann_bright,
            lap_mean=lap_mean, grad_mean=grad_mean,
            cy=float(y0 + ys.mean()), cx=float(x0 + xs.mean()),
        ))
    return pd.DataFrame(rows, columns=FEATURE_COLUMNS)


def classify_screening(df):
    """Add ``screen_category`` using the fixed ASTRA thresholds; returns a copy."""
    out = df.copy()
    hc = ((out.contrast_mean >= ASTRA_CONTRAST_MEAN_MIN) &
          (out.snr_mean >= ASTRA_SNR_MEAN_MIN) &
          (out.contrast_max >= ASTRA_CONTRAST_MAX_MIN) &
          (out.solidity_px >= ASTRA_SOLIDITY_MIN) &
          (out.aspect_ratio <= ASTRA_ASPECT_MAX))
    art = ((out.contrast_mean < ASTRA_ARTIFACT_CONTRAST_MAX) &
           (out.snr_mean < ASTRA_ARTIFACT_SNR_MAX))
    out["screen_category"] = np.where(hc, HIGH_CONFIDENCE, np.where(art, PROBABLE_ARTIFACT, AMBIGUOUS))
    return out


def screen_repeat(repdir, repeat_key=None, repeat_label=None, minpx=SMALL_MIN_PX,
                  maxpx=SMALL_MAX_PX, offset=BACKGROUND_OFFSET, progress=None):
    """Compute features and screen categories for every 5–100 px component of one repeat.

    Returns a DataFrame with columns ``repeat_key, repeat, time, field, channel, image,
    thresh, image_fg_frac`` followed by the feature columns and ``screen_category``.
    """
    _require_cv2()
    repeat_key = repeat_key or repeat_key_from_dir(repdir)
    if repeat_label is None:
        m = repeat_key.replace("repeat", "").strip()
        repeat_label = f"repeat {m}"
    rows = []
    for tok, fld, gp, rp in field_pairs(repdir, order=ORDER):
        for ch, path in (("g", gp), ("r", rp)):
            c = read_channel(path, ch)
            mode = int(np.bincount(c.ravel(), minlength=256).argmax())
            th = mode + int(offset)
            lab, n = ndi.label(c >= th, structure=np.ones((3, 3), dtype=int))
            areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
            ids = (np.where((areas >= minpx) & (areas <= maxpx))[0] + 1).tolist()
            d = component_features(c, lab, ids, th)
            d.insert(0, "channel", ch)
            d.insert(0, "field", int(fld))
            d.insert(0, "time", tok)
            d.insert(0, "repeat_key", repeat_key)
            d.insert(0, "repeat", repeat_label)
            d["image"] = f"{tok}/{ch}{fld}.tif"
            d["thresh"] = th
            d["image_fg_frac"] = float((c >= th).mean())
            rows.append(d)
            if progress:
                progress(tok, fld, ch, len(d))
    if not rows:
        raise ValueError(f"no fields found in {repdir!r}")
    df = pd.concat(rows, ignore_index=True)
    return classify_screening(df)


def screen_dataset(dataset_dir, repeats=(("repeat 1", "repeat1"), ("repeat 2", "repeat2")),
                   minpx=SMALL_MIN_PX, maxpx=SMALL_MAX_PX, offset=BACKGROUND_OFFSET,
                   progress=None):
    """Screen both repeat sub-folders of a fumehood20 dataset directory."""
    frames = []
    for rep_label, rep_key in repeats:
        repdir = os.path.join(str(dataset_dir), rep_label)
        if not os.path.isdir(repdir):
            raise FileNotFoundError(f"repeat folder missing: {repdir}")
        frames.append(screen_repeat(repdir, repeat_key=rep_key, repeat_label=rep_label,
                                    minpx=minpx, maxpx=maxpx, offset=offset, progress=progress))
    return pd.concat(frames, ignore_index=True)


def screening_summary(df):
    """Per repeat/time/field/channel counts of the three screen categories."""
    tab = pd.crosstab([df.repeat_key, df.repeat, df.time, df.field, df.channel], df.screen_category)
    for col in SCREEN_CATEGORIES:
        if col not in tab.columns:
            tab[col] = 0
    tab = tab.reset_index()
    tab["total_original_small"] = tab[list(SCREEN_CATEGORIES)].sum(axis=1)
    tab["hc_pct"] = np.where(tab.total_original_small > 0,
                             np.round(tab[HIGH_CONFIDENCE] / tab.total_original_small * 100, 1), np.nan)
    return tab


def write_screening_outputs(df_or_dir, out_dir, feature_name="fumehood20_small_object_features.csv",
                            summary_name="fumehood20_small_object_screening_summary.csv"):
    """Write the per-component feature CSV and per-field screening summary CSV."""
    os.makedirs(out_dir, exist_ok=True)
    df = df_or_dir
    feat_path = os.path.join(out_dir, feature_name)
    summ_path = os.path.join(out_dir, summary_name)
    df.to_csv(feat_path, index=False, encoding="utf-8-sig")
    summary = screening_summary(df)
    summary.to_csv(summ_path, index=False, encoding="utf-8-sig")
    counts = df.screen_category.value_counts().to_dict()
    return {"features_csv": feat_path, "summary_csv": summ_path,
            "n_components": int(len(df)), "categories": {c: int(counts.get(c, 0)) for c in SCREEN_CATEGORIES},
            "summary": summary}
