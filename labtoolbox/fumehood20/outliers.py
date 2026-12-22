# -*- coding: utf-8 -*-
"""Outlier screening, condition summaries, repeat averages and Welch tests."""
from __future__ import annotations

import os
import re

import numpy as np
import pandas as pd
from scipy import stats

from .constants import (
    DETECTION_DENSITY_FACTOR, LAB, MIN_FIELDS_PER_GROUP, ORDER,
    OUTLIER_RATIO_HIGH, OUTLIER_RATIO_LOW, OUTLIER_Z_ABS,
)


def _norm_rep(v):
    s = str(v).strip().lower().replace(" ", "")
    if s in ("repeat1", "repeat2"):
        return "repeat 1" if s == "repeat1" else "repeat 2"
    if s in ("1", "2"):
        return f"repeat {s}"
    raise ValueError(f"invalid repeat label: {v!r}")


def load_exclusions(path):
    """Strictly load a cell-level exclusion registry.

    Returns a set of ``(repeat_label, time, int(field))`` keys. Missing file,
    duplicate/invalid keys or non-cell rows raise.
    """
    if not path or not os.path.isfile(str(path)):
        raise FileNotFoundError(f"exclusion registry missing: {path}")
    df = pd.read_csv(path, keep_default_na=False)
    for col in ("level", "repeat", "time", "field"):
        if col not in df.columns:
            raise ValueError(f"exclusion registry missing column {col!r}")
    out = set()
    for i, r in df.iterrows():
        lvl = str(r["level"]).strip().lower()
        if lvl != "cell":
            raise ValueError(f"exclusion row {i}: level must be 'cell', got {r['level']!r}")
        rep = _norm_rep(r["repeat"])
        t = str(r["time"]).strip()
        if t not in ORDER:
            raise ValueError(f"exclusion row {i}: invalid time {r['time']!r}")
        fs = str(r["field"]).strip()
        if not re.fullmatch(r"\d+", fs):
            raise ValueError(f"exclusion row {i}: field must be an integer, got {r['field']!r}")
        key = (rep, t, int(fs))
        if key in out:
            raise ValueError(f"duplicate exclusion key: {key}")
        out.add(key)
    return out


def _normalize_prior(prior):
    out = set()
    for k in prior or set():
        if len(k) == 3:
            out.add((_norm_rep(k[0]), str(k[1]), int(k[2])))
        elif len(k) == 2:
            # legacy (time, field) tuple = repeat 2 post-hoc exclusions
            out.add(("repeat 2", str(k[0]), int(k[1])))
        else:
            raise ValueError(f"invalid prior exclusion key: {k!r}")
    return out


def detect_outliers(raw_by_rep, prior_exclusions=(), ratio_low=OUTLIER_RATIO_LOW,
                    ratio_high=OUTLIER_RATIO_HIGH, z_abs=OUTLIER_Z_ABS,
                    min_fields=MIN_FIELDS_PER_GROUP):
    """Flag post-hoc outliers within each repeat × time group.

    Rule: total count outside ``[ratio_low, ratio_high] × group median`` or
    ``|modified z| > z_abs`` (0.6745 × (x − median)/MAD×1.4826). At most
    ``n − min_fields`` fields are removed per group (most extreme first). Prior exclusion
    registry keys are honoured and reported with a prior-exclusion status.
    """
    prior = _normalize_prior(prior_exclusions)
    rows = []
    for rep, df in raw_by_rep.items():
        rep = _norm_rep(rep)
        for t in ORDER:
            g = df[df.time.astype(str) == t].copy().sort_values("field")
            if g.empty:
                continue
            avail = g[~g.field.astype(int).map(lambda f: (rep, t, f) in prior)]
            if avail.empty:
                for _, r in g.iterrows():
                    rows.append(_field_row(rep, t, r, np.nan, np.nan, np.nan, np.nan,
                                           "prior exclusion (post hoc, user instruction)", np.nan))
                continue
            vals = avail.total.astype(float).to_numpy()
            med = float(np.median(vals))
            mad = float(np.median(np.abs(vals - med)) * 1.4826)
            z = 0.6745 * (vals - med) / mad if mad > 0 else np.zeros_like(vals)
            ratio = vals / med if med > 0 else np.ones_like(vals)
            flag = (ratio < ratio_low) | (ratio > ratio_high) | (np.abs(z) > z_abs)
            n_allow = max(0, len(avail) - int(min_fields))
            if int(flag.sum()) > n_allow:
                idx = sorted(np.where(flag)[0], key=lambda i: -max(abs(z[i]), abs(np.log(max(ratio[i], 1e-9)))))
                flag = np.zeros_like(flag)
                if idx[:n_allow]:
                    flag[idx[:n_allow]] = True
            zmap = {int(f): float(z[i]) for i, f in enumerate(avail.field.astype(int))}
            rmap = {int(f): float(ratio[i]) for i, f in enumerate(avail.field.astype(int))}
            fmap = {int(f): bool(flag[i]) for i, f in enumerate(avail.field.astype(int))}
            for _, r in g.iterrows():
                f = int(r.field)
                if (rep, t, f) in prior:
                    st = "prior exclusion (post hoc, user instruction)"
                elif fmap.get(f, False):
                    st = "outlier (ASTRA-screened total count outside 0.4–2.5 × median or |modified z| > 3.5)"
                else:
                    st = "included"
                rows.append(_field_row(rep, t, r, med, mad, zmap.get(f, np.nan), rmap.get(f, np.nan), st,
                                       (r.dead / r.total * 100 if r.total else np.nan)))
    return pd.DataFrame(rows)


def _field_row(rep, t, r, med, mad, z, ratio, status, red_pct):
    total = int(r.total)
    return dict(
        repeat=rep, time=t, field=int(r.field), live=int(r.live), dead=int(r.dead), total=total,
        total_density=float(total) * DETECTION_DENSITY_FACTOR,
        red_fraction_pct=float(red_pct) if red_pct is not None else np.nan,
        group_median_total=med, group_mad_total=mad, modified_z=z, ratio_to_median=ratio,
        status=status,
    )


def summarize_conditions(fields, repeats=("repeat 1", "repeat 2"), order=ORDER):
    """Mean ± SD per repeat × time over included fields (same schema as old report)."""
    rows = []
    for rep in repeats:
        for t in order:
            g = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status == "included")]
            if len(g) == 0:
                continue
            live = g.live.astype(float)
            dead = g.dead.astype(float)
            total = g.total.astype(float)
            rf = dead / total * 100
            rows.append(dict(
                repeat=rep, time=t, label=LAB.get(t, t), n_fields=len(g),
                fields=",".join(str(int(x)) for x in g.field),
                live_mean=live.mean(), live_sd=live.std(ddof=1) if len(g) > 1 else np.nan,
                dead_mean=dead.mean(), dead_sd=dead.std(ddof=1) if len(g) > 1 else np.nan,
                total_mean=total.mean(), total_sd=total.std(ddof=1) if len(g) > 1 else np.nan,
                total_density=total.mean() * DETECTION_DENSITY_FACTOR,
                total_density_sd=(total.std(ddof=1) if len(g) > 1 else np.nan) * DETECTION_DENSITY_FACTOR,
                pooled_red=dead.sum() / total.sum() * 100 if total.sum() else np.nan,
                field_red_mean=rf.mean(),
                field_red_sd=rf.std(ddof=1) if len(g) > 1 else np.nan,
                pooled_viability=live.sum() / total.sum() * 100 if total.sum() else np.nan,
            ))
    return pd.DataFrame(rows)


def untrimmed_summary(raw_by_rep, prior_exclusions=()):
    prior = _normalize_prior(prior_exclusions)
    rows = []
    for rep, d in raw_by_rep.items():
        rep = _norm_rep(rep)
        for t in ORDER:
            g = d[d.time.astype(str) == t]
            g = g[~g.field.astype(int).map(lambda f: (rep, t, f) in prior)]
            if g.empty:
                continue
            rows.append(dict(
                repeat=rep, time=t, n_fields=len(g),
                total_density=g.total.mean() * DETECTION_DENSITY_FACTOR,
                total_density_sd=(g.total.std(ddof=1) if len(g) > 1 else np.nan) * DETECTION_DENSITY_FACTOR,
                pooled_red=g.dead.sum() / g.total.sum() * 100 if g.total.sum() else np.nan,
            ))
    return pd.DataFrame(rows)


def equal_weight_average(fields, repeats=("repeat 1", "repeat 2"), order=ORDER):
    """Equal-weight mean of the two repeat group means at each time point."""
    rows = []
    for t in order:
        sub = {}
        for rep in repeats:
            sub[rep] = fields[(fields.repeat == rep) & (fields.time == t) & (fields.status == "included")]
        if any(len(sub[r]) == 0 for r in repeats):
            continue
        g_avg = float(np.mean([sub[r].live.mean() for r in repeats])) * DETECTION_DENSITY_FACTOR
        d_avg = float(np.mean([sub[r].dead.mean() for r in repeats])) * DETECTION_DENSITY_FACTOR
        both = pd.concat([sub[r] for r in repeats], ignore_index=True)
        rows.append(dict(
            time=t, label=LAB.get(t, t),
            n_fields_r1=len(sub[repeats[0]]), n_fields_r2=len(sub[repeats[1]]),
            n_total=len(both), green_density=g_avg, red_density=d_avg,
            total_density=g_avg + d_avg,
            red_fraction_pct=d_avg / (g_avg + d_avg) * 100 if (g_avg + d_avg) else np.nan,
            green_fraction_pct=g_avg / (g_avg + d_avg) * 100 if (g_avg + d_avg) else np.nan,
            field_total_sd=both.total.std(ddof=1) * DETECTION_DENSITY_FACTOR if len(both) > 1 else np.nan,
        ))
    return pd.DataFrame(rows)


def welch_tests(fields, repeats=("repeat 1", "repeat 2"), order=ORDER):
    """Unadjusted exploratory field-level Welch tests (same pair set as combined report)."""
    out = []
    for rep in repeats:
        for a, b in ((order[0], order[1]), (order[0], order[2]), (order[1], order[2])):
            A = fields[(fields.repeat == rep) & (fields.time == a) & (fields.status == "included")]
            B = fields[(fields.repeat == rep) & (fields.time == b) & (fields.status == "included")]
            if len(A) == 0 or len(B) == 0:
                continue
            row = dict(scope=rep, pair=f"{LAB[a]} vs {LAB[b]}", n_a=len(A), n_b=len(B))
            for col, colname in (("total", "p_total"), ("live", "p_live"), ("dead", "p_dead")):
                row[colname] = float(stats.ttest_ind(B[col].astype(float), A[col].astype(float), equal_var=False).pvalue)
            row["p_red_fraction"] = float(stats.ttest_ind(
                (B.dead / B.total).astype(float), (A.dead / A.total).astype(float), equal_var=False).pvalue)
            out.append(row)
    for t in order:
        A = fields[(fields.repeat == repeats[0]) & (fields.time == t) & (fields.status == "included")]
        B = fields[(fields.repeat == repeats[1]) & (fields.time == t) & (fields.status == "included")]
        if len(A) == 0 or len(B) == 0:
            continue
        row = dict(scope="repeat 1 vs repeat 2", pair=LAB.get(t, t), n_a=len(A), n_b=len(B))
        for col, colname in (("total", "p_total"), ("live", "p_live"), ("dead", "p_dead")):
            row[colname] = float(stats.ttest_ind(B[col].astype(float), A[col].astype(float), equal_var=False).pvalue)
        row["p_red_fraction"] = float(stats.ttest_ind(
            (B.dead / B.total).astype(float), (A.dead / A.total).astype(float), equal_var=False).pvalue)
        out.append(row)
    return pd.DataFrame(out)
