# -*- coding: utf-8 -*-
"""Vision-consensus helpers for >100 px fumehood20 regions.

The heavy image/API freeze tools live in ``scripts/fumehood20_vision_gt100.py``; this
module holds the deterministic consensus rule, the 100–500 px consensus-artifact add-on
rule and a strict loader/validator for the frozen annotation table used by counting.
"""
from __future__ import annotations

import math
import os
import statistics

import numpy as np
import pandas as pd

from .constants import (
    ARTIFACT_BIG_MAX_PX, ARTIFACT_BIG_MIN_PX, ORDER, VISION_SUPER,
)

REQUIRED_COLUMNS = [
    "repeat", "time", "field", "channel", "label", "area_px",
    "consensus_superclass", "primary_contribution",
]


def superclass(cls):
    return VISION_SUPER.get(str(cls).upper(), "uncertain")


def round_half_up(x):
    return int(math.floor(float(x) + 0.5))


def consensus_from_votes(votes):
    """Deterministic Option-1 consensus from parsed vote dicts (3 votes expected).

    Super-class majority needs ≥2 votes; otherwise ``uncertain``. For ``resolved``
    (majority A/F) the count is the median resolved_count of supporting A/F votes,
    rounded half up; every other super-class yields 0 primary contribution.
    """
    votes = [v for v in votes if v.get("status", "ok") == "ok" and v.get("class") in VISION_SUPER]
    classes = [v["class"] for v in votes]
    supers = [superclass(c) for c in classes]
    counts = {s: supers.count(s) for s in set(supers)}
    if counts:
        best = max(counts.items(), key=lambda kv: (kv[1], -["resolved", "dense_aggregate", "artifact", "uncertain"].index(kv[0])))
        cons = best[0] if best[1] >= 2 else "uncertain"
    else:
        cons = "uncertain"
    support = [v for v in votes if superclass(v["class"]) == cons] if cons == "resolved" else []
    if cons == "resolved" and support:
        rc = round_half_up(statistics.median(int(v["resolved_count"]) for v in support))
    else:
        rc = 0
    cc = max(set(classes), key=lambda c: (classes.count(c), -ord(c))) if classes else "G"
    return dict(
        consensus_superclass=cons, consensus_class=cc, resolved_count_final=rc,
        supporting_count=len(support), votes_class="|".join(classes) if classes else "",
        votes_resolved_count="|".join(
            "" if v.get("resolved_count") is None else str(v.get("resolved_count")) for v in votes),
        option2_contribution=rc if cons == "resolved" else 0, option3_contribution=0,
    )


def load_annotations(path):
    """Strictly load a frozen >100 px vision annotation CSV.

    Requires one row per (repeat, time, field, channel, label), integer area/field/label,
    non-negative integer primary_contribution, valid channel and time and a known
    consensus superclass. Duplicate or malformed keys raise ValueError.
    """
    if not path or not os.path.isfile(str(path)):
        raise FileNotFoundError(f"vision annotation table not found: {path}")
    df = pd.read_csv(path, keep_default_na=False)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"vision annotation table missing columns: {missing}")
    for col in ("field", "label", "area_px", "primary_contribution"):
        vals = pd.to_numeric(df[col], errors="raise")
        if vals.isna().any() or not np.all(np.isfinite(vals.to_numpy(dtype=float))):
            raise ValueError(f"vision annotation column {col!r} has non-finite values")
        if not np.all(vals.to_numpy(dtype=float) == np.floor(vals.to_numpy(dtype=float))):
            raise ValueError(f"vision annotation column {col!r} must be integral")
    df = df.copy()
    for col in ("field", "label", "area_px", "primary_contribution"):
        df[col] = df[col].astype(int)
    df["repeat"] = df["repeat"].astype(str).str.strip()
    df["time"] = df["time"].astype(str).str.strip()
    df["channel"] = df["channel"].astype(str).str.strip()
    df["consensus_superclass"] = df["consensus_superclass"].astype(str).str.strip()
    if not df["repeat"].isin(["repeat1", "repeat2"]).all():
        raise ValueError(f"unexpected repeat values: {sorted(df['repeat'].unique())}")
    if not df["time"].isin(ORDER).all():
        raise ValueError(f"unexpected time values: {sorted(df['time'].unique())}")
    if not df["channel"].isin(["g", "r"]).all():
        raise ValueError(f"unexpected channel values: {sorted(df['channel'].unique())}")
    if not df["consensus_superclass"].isin(["resolved", "dense_aggregate", "artifact", "uncertain"]).all():
        raise ValueError("unknown consensus_superclass in annotation table")
    if (df["area_px"] <= 0).any():
        raise ValueError("annotation area_px must be positive")
    if (df["primary_contribution"] < 0).any():
        raise ValueError("negative primary_contribution in annotation table")
    keys = list(zip(df.repeat, df.time, df.field, df.channel, df.label))
    if len(set(keys)) != len(keys):
        dup = pd.Series(keys).duplicated().sum()
        raise ValueError(f"duplicate vision annotation keys: {dup}")
    return df


def apply_artifact_rule(ann):
    """Return a copy with the 100 < area ≤ 500 px artifact-as-one rule applied.

    The input may be the raw frozen table or an already rule-applied table. Existing
    ``primary_contribution_before_art_rule`` values are preserved when present; otherwise
    the current primary values are recorded as the "before" column.
    """
    out = ann.copy()
    for col in ("area_px", "primary_contribution", "field", "label"):
        out[col] = out[col].astype(int)
    if "primary_contribution_before_art_rule" not in out.columns:
        out["primary_contribution_before_art_rule"] = out["primary_contribution"]
    flag = ((out["area_px"] > ARTIFACT_BIG_MIN_PX) & (out["area_px"] <= ARTIFACT_BIG_MAX_PX)
            & (out["consensus_superclass"].astype(str) == "artifact"))
    out["artifact100_500_as_one"] = flag.astype(int)
    out.loc[flag, "primary_contribution"] = 1
    return out


def annotation_map(ann):
    """Map ``(repeat_key, time, field, channel, label) -> row Series``."""
    out = {}
    for _, r in ann.iterrows():
        out[(str(r["repeat"]), str(r["time"]), int(r["field"]), str(r["channel"]), int(r["label"]))] = r
    return out
