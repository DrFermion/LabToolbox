# -*- coding: utf-8 -*-
"""统计工具: ANOVA, 汇总"""
import numpy as np
import pandas as pd


def _values(series, log10):
    values = series.astype(float)
    present = values.dropna()
    if not np.isfinite(present).all():
        raise ValueError("Non-finite observations")
    if log10 and (present <= 0).any():
        raise ValueError("log10 requires strictly positive observations")
    return np.log10(values) if log10 else values


def summarize(df, value_col, group_col=None, log10=False):
    """n counts nonmissing observations, as do the mean, sample SD and SEM."""
    values = _values(df[value_col], log10)
    groups = df[group_col] if group_col is not None else pd.Series("all", index=df.index, name="_g")
    return values.groupby(groups, observed=True).agg(
        n="count", mean="mean", sd="std", sem="sem").reset_index()


def anova_two_way(df, value_col, factor1, factor2, log10=False, *, typ=3):
    """Full factorial ANOVA. Sum coding gives marginal Type III tests, not simple effects.

    Rows must be independent observational units. Reject missing cells and
    saturated designs rather than silently substituting a different test.
    """
    from statsmodels.formula.api import ols
    from statsmodels.stats.anova import anova_lm

    columns = [value_col, factor1, factor2]
    if len(set(columns)) != 3 or not set(columns).issubset(df.columns):
        raise ValueError("Invalid design: specify distinct response and factor columns")
    if typ not in (2, 3):
        raise ValueError("Use Type II or Type III ANOVA")
    data = df[columns].dropna().copy()
    # Formula names are fixed, even when user headings have spaces, punctuation or 'C'.
    data.columns = ["_y", "_a", "_b"]
    data["_y"] = _values(data["_y"], log10)
    for key in ("_a", "_b"):
        data[key] = pd.Categorical(data[key]).remove_unused_categories()
    levels = data[["_a", "_b"]].nunique()
    cells = data.groupby(["_a", "_b"], observed=True).ngroups
    if levels.min() < 2 or cells != levels.prod() or len(data) <= cells:
        raise ValueError("Incomplete design: need two levels per factor, all cells and residual df")
    if data.groupby(["_a", "_b"], observed=True)["_y"].nunique().max() <= 1:
        raise ValueError("Non-estimable design: zero within-cell variance")
    a, b = "C(_a, Sum)", "C(_b, Sum)"
    model = ols(f"_y ~ {a} * {b}", data=data).fit()
    labels = {a: f"C({factor1})", b: f"C({factor2})", f"{a}:{b}": f"C({factor1}):C({factor2})"}
    aov = anova_lm(model, typ=typ)
    if not np.isfinite(aov.loc[list(labels), "PR(>F)"]).all():
        raise ValueError("Non-estimable design: undefined ANOVA statistic")
    return {
        "table": aov.rename(index=labels),
        "factor1_p": float(aov.at[a, "PR(>F)"]),
        "factor2_p": float(aov.at[b, "PR(>F)"]),
        "interaction_p": float(aov.at[f"{a}:{b}", "PR(>F)"]),
        "model": model,
    }
