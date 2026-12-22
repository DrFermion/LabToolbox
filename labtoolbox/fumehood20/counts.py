# -*- coding: utf-8 -*-
"""Count generation for the fumehood20 ASTRA-screened + vision >100 px rule."""
from __future__ import annotations

import os
import re

import numpy as np
import pandas as pd
from scipy import ndimage as ndi

from .constants import (
    AMBIGUOUS, BACKGROUND_OFFSET, BIG_MAX_PX, DETECTION_DENSITY_FACTOR,
    HIGH_CONFIDENCE, ORDER, PROBABLE_ARTIFACT, RULE_TEXT, SMALL_MAX_PX,
    SMALL_MIN_PX, TIME_HOURS,
)
from .imageio import read_channel, repeat_key_from_dir
from .screening import screen_repeat
from .vision import annotation_map, load_annotations

FEATURE_REQUIRED = ["repeat_key", "time", "field", "channel", "label", "area", "screen_category"]


def load_features(path_or_df):
    """Strictly validate a screening feature table (or accept an in-memory DataFrame)."""
    if isinstance(path_or_df, pd.DataFrame):
        df = path_or_df.copy()
    else:
        if not path_or_df or not os.path.isfile(str(path_or_df)):
            raise FileNotFoundError(f"screening feature table not found: {path_or_df}")
        df = pd.read_csv(path_or_df)
    missing = [c for c in FEATURE_REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"feature table missing columns: {missing}")
    for col in ("field", "label", "area"):
        vals = pd.to_numeric(df[col], errors="raise")
        if vals.isna().any() or not np.all(np.isfinite(vals.to_numpy(dtype=float))):
            raise ValueError(f"feature column {col!r} has non-finite values")
        if not np.all(vals.to_numpy(dtype=float) == np.floor(vals.to_numpy(dtype=float))):
            raise ValueError(f"feature column {col!r} must be integral")
        df[col] = vals.astype(int)
    df["repeat_key"] = df["repeat_key"].astype(str).str.strip()
    df["time"] = df["time"].astype(str).str.strip()
    df["channel"] = df["channel"].astype(str).str.strip()
    df["screen_category"] = df["screen_category"].astype(str).str.strip()
    if not df["screen_category"].isin([HIGH_CONFIDENCE, AMBIGUOUS, PROBABLE_ARTIFACT]).all():
        raise ValueError("unknown screen_category in feature table")
    keys = list(zip(df.repeat_key, df.time, df.field, df.channel, df.label))
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate component keys in feature table")
    return df


def _feature_map(features):
    out = {}
    for _, r in features.iterrows():
        out[(str(r["repeat_key"]), str(r["time"]), int(r["field"]), str(r["channel"]), int(r["label"]))] = r
    return out


def count_repeat(repdir, features=None, annotations=None, repeat_key=None,
                 minpx=SMALL_MIN_PX, maxpx=SMALL_MAX_PX, big_max_px=None,
                 offset=BACKGROUND_OFFSET, artifact_rule=True, progress=None):
    """Recompute per-field counts for one repeat directory.

    Parameters
    ----------
    repdir : str
        Repeat folder containing ``3h/``, ``5h/``, ``7h/`` sub-folders with ``g<N>.tif``
        and ``r<N>.tif`` pairs.
    features : DataFrame or path, optional
        ASTRA screening table from :func:`screen_repeat`. When omitted it is computed
        from the images on the fly.
    annotations : DataFrame or path, optional
        Frozen >100 px vision annotation table. Required if any component exceeds
        ``maxpx`` pixels (every >maxpx component must have an annotation row).
    repeat_key : str, optional
        ``repeat1`` or ``repeat2``; inferred from the folder name when omitted.
    artifact_rule : bool
        Apply the 100 < area ≤ 500 px + consensus artifact → 1 rule.

    Returns
    -------
    pandas.DataFrame
        One row per field with green/red small-screen counts, >100 px vision primary
        contributions and total / dead fraction / viability proxy.
    """
    repeat_key = repeat_key or repeat_key_from_dir(repdir)
    if big_max_px is None:
        big_max_px = maxpx
    if features is None:
        feat_df = screen_repeat(repdir, repeat_key=repeat_key, minpx=minpx, maxpx=maxpx, offset=offset)
    else:
        feat_df = load_features(features)
    feat_df = feat_df[feat_df.repeat_key == repeat_key]
    if feat_df.empty:
        raise ValueError(f"feature table has no rows for {repeat_key}")
    fmap = _feature_map(feat_df)
    if annotations is None:
        amap = {}
    elif isinstance(annotations, pd.DataFrame):
        amap = annotation_map(annotations)
    else:
        amap = annotation_map(load_annotations(annotations))

    # ordered (time, field) pairs present in the repeat folder
    pairs = []
    for tok in ORDER:
        d = os.path.join(str(repdir), tok)
        if not os.path.isdir(d):
            continue
        nums = sorted({int(m.group(1)) for fn in os.listdir(d)
                       for m in [re.match(r"^[gr](\d+)\.tif{1,2}$", fn, re.I)] if m})
        for num in nums:
            gp = os.path.join(d, f"g{num}.tif")
            rp = os.path.join(d, f"r{num}.tif")
            if not (os.path.isfile(gp) and os.path.isfile(rp)):
                raise FileNotFoundError(f"missing g/r pair for {tok} field {num} in {repdir}")
            pairs.append((tok, num, gp, rp))
    if not pairs:
        raise ValueError(f"no fields found in {repdir!r}")

    rows = []
    for tok, num, gp, rp in pairs:
        row = dict(time=tok, time_h=TIME_HOURS[tok], field=int(num),
                   g_image=f"{tok}/g{num}.tif", r_image=f"{tok}/r{num}.tif")
        for ch, path in (("g", gp), ("r", rp)):
            c = read_channel(path, ch)
            mode = int(np.bincount(c.ravel(), minlength=256).argmax())
            th = mode + int(offset)
            lab, n = ndi.label(c >= th, structure=np.ones((3, 3), dtype=int))
            areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
            small_ids = np.where((areas >= minpx) & (areas <= maxpx))[0] + 1
            n_hc = n_art = n_amb = 0
            for i in small_ids.tolist():
                k = (repeat_key, tok, int(num), ch, int(i))
                if k not in fmap:
                    raise KeyError(f"missing ASTRA feature row: {k}")
                fr = fmap[k]
                if int(fr["area"]) != int(areas[i - 1]):
                    raise ValueError(f"area mismatch {repeat_key} {k}: feature {fr['area']} vs image {areas[i - 1]}")
                cat = str(fr["screen_category"])
                if cat == HIGH_CONFIDENCE:
                    n_hc += 1
                elif cat == PROBABLE_ARTIFACT:
                    n_art += 1
                elif cat == AMBIGUOUS:
                    n_amb += 1
                else:
                    raise ValueError(f"unknown screen category: {cat}")
            if n_hc + n_art + n_amb != len(small_ids):
                raise AssertionError("screen category sum mismatch")
            big_ids = [i + 1 for i in range(len(areas)) if areas[i] > big_max_px]
            prim = 0
            resolved_regions = 0
            for i in big_ids:
                k = (repeat_key, tok, int(num), ch, int(i))
                if k not in amap:
                    raise KeyError(f"missing >{big_max_px} px vision annotation: {k}")
                ra = amap[k]
                area = int(areas[i - 1])
                if int(ra["area_px"]) != area:
                    raise ValueError(f"area mismatch {k}: annotation {ra['area_px']} vs image {area}")
                superclass = str(ra["consensus_superclass"])
                p = int(ra["primary_contribution"])
                if artifact_rule and (100 < area <= 500) and superclass == "artifact":
                    p = 1
                prim += p
                if p > 0:
                    resolved_regions += 1
            row[f"{ch}_bg"] = mode
            row[f"{ch}_thresh"] = th
            row[f"{ch}_small_{minpx}_{maxpx}"] = n_hc
            row[f"{ch}_small_original"] = int(len(small_ids))
            row[f"{ch}_small_probable_artifact"] = n_art
            row[f"{ch}_small_ambiguous"] = n_amb
            row[f"{ch}_big_gt{maxpx}"] = int(len(big_ids))
            row[f"{ch}_big_primary"] = int(prim)
            row[f"{ch}_big_resolved_regions"] = int(resolved_regions)
        row["live"] = row[f"g_small_{minpx}_{maxpx}"] + row["g_big_primary"]
        row["dead"] = row[f"r_small_{minpx}_{maxpx}"] + row["r_big_primary"]
        row["total"] = row["live"] + row["dead"]
        row["dead_fraction"] = row["dead"] / row["total"] if row["total"] else np.nan
        row["viability_pct"] = row["live"] / row["total"] * 100 if row["total"] else np.nan
        row["count_rule"] = RULE_TEXT
        if progress:
            progress(tok, num)
        rows.append(row)
    return pd.DataFrame(rows)


def summarize_counts(df, minpx=SMALL_MIN_PX, maxpx=SMALL_MAX_PX,
                     population="all fields (no exclusions applied)"):
    """Per-time descriptive summary (mean/SD/density/pooled red fraction)."""
    rows = []
    for tok in ORDER:
        g = df[df.time == tok]
        if len(g) == 0:
            continue
        rows.append(dict(
            time=tok, time_h=TIME_HOURS[tok], n_fields=len(g),
            min_small_px=minpx, max_small_px=maxpx, maxpx=maxpx,
            count_rule=RULE_TEXT, population=population,
            live_mean=g.live.mean(), live_sd=g.live.std(ddof=1) if len(g) > 1 else np.nan,
            dead_mean=g.dead.mean(), dead_sd=g.dead.std(ddof=1) if len(g) > 1 else np.nan,
            total_mean=g.total.mean(), total_sd=g.total.std(ddof=1) if len(g) > 1 else np.nan,
            live_cm2_mean=g.live.mean() * DETECTION_DENSITY_FACTOR,
            live_cm2_sd=(g.live.std(ddof=1) if len(g) > 1 else np.nan) * DETECTION_DENSITY_FACTOR,
            dead_cm2_mean=g.dead.mean() * DETECTION_DENSITY_FACTOR,
            dead_cm2_sd=(g.dead.std(ddof=1) if len(g) > 1 else np.nan) * DETECTION_DENSITY_FACTOR,
            total_cm2_mean=g.total.mean() * DETECTION_DENSITY_FACTOR,
            total_cm2_sd=(g.total.std(ddof=1) if len(g) > 1 else np.nan) * DETECTION_DENSITY_FACTOR,
            dead_fraction_pooled=g.dead.sum() / g.total.sum() if g.total.sum() else np.nan,
            viability_pct_pooled=g.live.sum() / g.total.sum() * 100 if g.total.sum() else np.nan,
        ))
    return pd.DataFrame(rows)


def write_count_outputs(df, out_dir, minpx=SMALL_MIN_PX, maxpx=SMALL_MAX_PX,
                        population="all fields (no exclusions applied)", mirror=None):
    """Write ``livedead_raw_counts.csv`` and ``livedead_summary.csv`` under out_dir(/mirror)."""
    os.makedirs(out_dir, exist_ok=True)
    summary = summarize_counts(df, minpx=minpx, maxpx=maxpx, population=population)
    raw_path = os.path.join(out_dir, "livedead_raw_counts.csv")
    sum_path = os.path.join(out_dir, "livedead_summary.csv")
    df.to_csv(raw_path, index=False, encoding="utf-8-sig")
    summary.to_csv(sum_path, index=False, encoding="utf-8-sig")
    if mirror:
        os.makedirs(mirror, exist_ok=True)
        df.to_csv(os.path.join(mirror, "livedead_raw_counts.csv"), index=False, encoding="utf-8-sig")
        summary.to_csv(os.path.join(mirror, "livedead_summary.csv"), index=False, encoding="utf-8-sig")
    return {"raw_csv": raw_path, "summary_csv": sum_path, "summary": summary, "fields": df}
