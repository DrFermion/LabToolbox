# -*- coding: utf-8 -*-
"""Integrate manual-review click annotations for >100 px regions into fumehood20 counts."""
from __future__ import annotations

import json
import os
import re

import numpy as np
import pandas as pd

from .constants import DETECTION_DENSITY_FACTOR, RULE_TEXT, TIME_HOURS
from .vision import annotation_map, load_annotations


def _small_cols(raw):
    gc = [c for c in raw.columns if re.fullmatch(r"g_small_\d+_\d+", c)]
    rc = [c for c in raw.columns if re.fullmatch(r"r_small_\d+_\d+", c)]
    if len(gc) != 1 or len(rc) != 1:
        raise ValueError(f"raw table must contain one g_small_min_max and one r_small_min_max column; got {gc}, {rc}")
    return gc[0], rc[0]


def load_manual_annotations(ann_dir, repeat="repeat2", time="7h"):
    """Read manual-counter JSON files for one repeat/time.

    Returns ``{(field, channel): {file, points, reviewed_regions, bylab, n_points}}``.
    Files must be named ``{repeat}__{time}__{field}__{channel}.json``.
    """
    out = {}
    if not os.path.isdir(str(ann_dir)):
        raise FileNotFoundError(f"manual annotation directory not found: {ann_dir}")
    prefix = f"{repeat}__{time}__"
    for fn in sorted(os.listdir(ann_dir)):
        if not (fn.startswith(prefix) and fn.endswith(".json")):
            continue
        with open(os.path.join(ann_dir, fn), encoding="utf-8") as fh:
            d = json.load(fh)
        fld = int(d["field"])
        ch = str(d["channel"]).strip()
        if ch not in ("g", "r"):
            raise ValueError(f"manual file {fn}: invalid channel {ch!r}")
        pts = d.get("points", [])
        rev = [int(x) for x in d.get("reviewed_regions", [])]
        bylab = {}
        for p in pts:
            lab = int(p.get("region_label"))
            bylab[lab] = bylab.get(lab, 0) + 1
        out[(fld, ch)] = dict(file=fn, points=pts, reviewed_regions=rev, bylab=bylab, n_points=len(pts))
    return out


def apply_manual_overrides(raw, ann, ann_dir, repeat="repeat2", time="7h", artifact_rule=True):
    """Return ``(adjusted_raw, override_rows)`` for the given repeat/time.

    Reviewed/changed >100 px regions contribute their manual point count (zero clicks in
    a reviewed region = 0); all other regions/fields keep the automated counts. Small
    (5–100 px ASTRA-screened) counts are unchanged.
    """
    if isinstance(ann, pd.DataFrame):
        ann_df = ann.copy()
    else:
        ann_df = load_annotations(ann)
    for col in ("field", "label", "area_px", "primary_contribution"):
        ann_df[col] = ann_df[col].astype(int)
    amap = annotation_map(ann_df)
    prim = {}
    meta = {}
    for (rep, t, f, ch, lab), r in amap.items():
        if rep != repeat or t != time:
            continue
        area = int(r["area_px"])
        sup = str(r["consensus_superclass"])
        p = int(r["primary_contribution"])
        if artifact_rule and (100 < area <= 500) and sup == "artifact":
            p = 1
        prim[(f, t, ch, lab)] = p
        meta[(f, t, ch, lab)] = (area, sup)
    by_fc = load_manual_annotations(ann_dir, repeat=repeat, time=time)
    gsmall, rsmall = _small_cols(raw)
    out = raw.copy()
    out["live_vision_before_manual"] = out["live"]
    out["dead_vision_before_manual"] = out["dead"]
    out["total_vision_before_manual"] = out["total"]
    out["g_big_primary_vision_before_manual"] = out["g_big_primary"]
    out["r_big_primary_vision_before_manual"] = out["r_big_primary"]
    out["manual_changed_regions"] = 0
    out["manual_points"] = 0
    out["manual_files"] = ""
    override_rows = []
    for (f, ch), info in sorted(by_fc.items()):
        all_labels = sorted(k[3] for k in prim if k[0] == f and k[1] == time and k[2] == ch)
        reviewed = set(info["reviewed_regions"]) | set(info["bylab"])
        for lab in sorted(reviewed):
            if lab not in all_labels:
                raise ValueError(f"manual region label not in automated >100 px regions: {repeat} {time} field {f} {ch} L{lab}")
            ai = prim[(f, time, ch, lab)]
            mc = int(info["bylab"].get(lab, 0))
            area, sup = meta[(f, time, ch, lab)]
            override_rows.append(dict(
                repeat=repeat, time=time, field=f, channel=ch, label=lab,
                area_px=area, consensus_superclass=sup,
                ai_primary_before=ai, manual_points=mc, manual_primary=mc,
                changed=int(ai != mc), manual_file=info["file"],
                reviewed_in_file=int(lab in info["reviewed_regions"]),
            ))
        # locate the matching raw row (time/field)
        idx = out.index[(out["time"].astype(str) == time) & (out["field"].astype(int) == f)].tolist()
        if len(idx) != 1:
            raise ValueError(f"raw table must contain exactly one row for {time} field {f}; found {len(idx)}")
        i = idx[0]
        big_new = 0
        for lab in all_labels:
            if lab in reviewed:
                big_new += int(info["bylab"].get(lab, 0))
            else:
                big_new += prim[(f, time, ch, lab)]
        if ch == "g":
            out.at[i, "g_big_primary"] = big_new
            out.at[i, "live"] = int(out.at[i, gsmall]) + big_new
        else:
            out.at[i, "r_big_primary"] = big_new
            out.at[i, "dead"] = int(out.at[i, rsmall]) + big_new
        out.at[i, "manual_changed_regions"] += len(reviewed)
        out.at[i, "manual_points"] += info["n_points"]
        out.at[i, "manual_files"] = (str(out.at[i, "manual_files"]) + " " + info["file"]).strip()
    # refresh totals for all rows (only modified rows change)
    for i in out.index:
        if int(out.at[i, "manual_changed_regions"]) > 0 or str(out.at[i, "manual_files"]):
            out.at[i, "total"] = int(out.at[i, "live"]) + int(out.at[i, "dead"])
            out.at[i, "dead_fraction"] = (out.at[i, "dead"] / out.at[i, "total"]) if out.at[i, "total"] else np.nan
            out.at[i, "viability_pct"] = (out.at[i, "live"] / out.at[i, "total"] * 100) if out.at[i, "total"] else np.nan
            rule = str(out.at[i, "count_rule"]) if "count_rule" in out.columns else ""
            suffix = f" + manual review {repeat} {time} (changed regions override; untouched treated reviewed)"
            if suffix not in rule and "count_rule" in out.columns:
                out.at[i, "count_rule"] = (rule + suffix).strip()
    ov = pd.DataFrame(override_rows)
    if ov.empty:
        ov = pd.DataFrame(columns=[
            "repeat", "time", "field", "channel", "label", "area_px", "consensus_superclass",
            "ai_primary_before", "manual_points", "manual_primary", "changed", "manual_file",
            "reviewed_in_file"])
    return out, ov


def summarize_manual_counts(df, time=None):
    """Per-time summary for a raw count table (used after manual overrides)."""
    from .counts import summarize_counts
    if time is not None:
        df = df[df.time == time]
    summ = summarize_counts(df, minpx=5, maxpx=100, population="all fields")
    # preserve existing behavior: summary includes all times of the table; caller may filter
    return summ


def write_manual_outputs(adjusted, overrides, out_dir, mirror=None):
    """Write manual-adjusted raw counts, summary and overrides CSV."""
    os.makedirs(out_dir, exist_ok=True)
    raw_path = os.path.join(out_dir, "livedead_raw_counts.csv")
    sum_path = os.path.join(out_dir, "livedead_summary.csv")
    ov_path = os.path.join(out_dir, "manual_overrides.csv")
    adjusted.to_csv(raw_path, index=False, encoding="utf-8-sig")
    ov = overrides.copy()
    if not ov.empty:
        ov.to_csv(ov_path, index=False, encoding="utf-8-sig")
    else:
        ov.to_csv(ov_path, index=False, encoding="utf-8-sig")
    summ = summarize_manual_counts(adjusted)
    summ.to_csv(sum_path, index=False, encoding="utf-8-sig")
    if mirror:
        os.makedirs(mirror, exist_ok=True)
        adjusted.to_csv(os.path.join(mirror, "livedead_raw_counts.csv"), index=False, encoding="utf-8-sig")
        summ.to_csv(os.path.join(mirror, "livedead_summary.csv"), index=False, encoding="utf-8-sig")
        ov.to_csv(os.path.join(mirror, "manual_overrides.csv"), index=False, encoding="utf-8-sig")
    return {"raw_csv": raw_path, "summary_csv": sum_path, "overrides_csv": ov_path,
            "overrides": ov, "summary": summ, "fields": adjusted}
