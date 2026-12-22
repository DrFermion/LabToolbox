# -*- coding: utf-8 -*-
"""Matplotlib figures for the fumehood20 combined ASTRA-screened report."""
from __future__ import annotations

import textwrap

import numpy as np
import pandas as pd

from .constants import DETECTION_DENSITY_FACTOR as K, LAB, ORDER

DEFAULT_RULE_FOOTER = (
    "Counting: 5–100 px = ASTRA-screened high-confidence candidates only; "
    ">100 px = Flash-vision consensus primary; 100–500 px consensus-artifact regions = 1."
)


def make_combined_figure(fields_df, out_png, rule_footer=DEFAULT_RULE_FOOTER,
                         title="316L polished control, fume-hood 20 min — repeat 1 + repeat 2, obvious outliers removed"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.9), sharex=False)
    colors = {"repeat 1": "#2b6cb0", "repeat 2": "#c05621"}
    x = np.arange(len(ORDER))
    for col, (metric, ylab, panel_title) in enumerate([
            ("total_density", "Total detections cm$^{-2}$",
             "Total detections (fields, mean ± SD; grey × = removed)"),
            ("red_fraction_pct", "Red fraction (%) — dead proxy",
             "Red fraction (fields, mean ± SD; grey × = removed)")]):
        ax = axes[col]
        for i, rep in enumerate(("repeat 1", "repeat 2")):
            means, sds = [], []
            for t in ORDER:
                inc = fields_df[(fields_df.repeat == rep) & (fields_df.time == t) & (fields_df.status == "included")]
                means.append(inc[metric].mean() if len(inc) else np.nan)
                sds.append(inc[metric].std(ddof=1) if len(inc) > 1 else 0)
            if metric == "total_density":
                means = [m / 1e6 for m in means]
                sds = [s / 1e6 for s in sds]
            ax.bar(x + (i - 0.5) * 0.34, means, width=0.32, color=colors[rep], alpha=0.55,
                   edgecolor="black", linewidth=0.5, label=rep)
            ax.errorbar(x + (i - 0.5) * 0.34, means, yerr=sds, fmt="none", ecolor="black", capsize=2.5, lw=0.8)
            for j, t in enumerate(ORDER):
                inc = fields_df[(fields_df.repeat == rep) & (fields_df.time == t) & (fields_df.status == "included")]
                vals = inc[metric].to_numpy(dtype=float)
                if metric == "total_density":
                    vals = vals / 1e6
                if len(vals) > 1:
                    ax.plot(np.full(len(vals), j + (i - 0.5) * 0.34) + np.linspace(-0.07, 0.07, len(vals)),
                            vals, "o", ms=3, mfc="white", mec="black", mew=0.6, ls="none")
                elif len(vals) == 1:
                    ax.plot([j + (i - 0.5) * 0.34], vals, "o", ms=3, mfc="white", mec="black", mew=0.6, ls="none")
                rem = fields_df[(fields_df.repeat == rep) & (fields_df.time == t) & (fields_df.status != "included")]
                if len(rem):
                    ax.plot(np.full(len(rem), j + (i - 0.5) * 0.34),
                            rem[metric].to_numpy(dtype=float) / (1e6 if metric == "total_density" else 1),
                            "x", ms=7, mew=1.8, color="0.35", ls="none")
        ax.set_xticks(x)
        ax.set_xticklabels([LAB[t] for t in ORDER])
        ax.set_ylabel(ylab + (" (×10⁶)" if metric == "total_density" else ""))
        ax.set_title(panel_title, fontsize=10)
        ax.legend(fontsize=8, frameon=False)
        ax.grid(axis="y", ls=":", lw=0.5, color="0.8")
        ax.set_axisbelow(True)
    fig.suptitle(title, fontsize=12)
    foot = textwrap.fill(rule_footer + " Prior R2 exclusions + outlier screen in report field table.", width=120)
    foot += "\nFields are sub-samples of one coupon per time point; error bars = SD across fields."
    fig.text(0.5, 0.015, foot, ha="center", va="bottom", fontsize=8, color="0.3")
    fig.tight_layout(rect=(0, 0.16, 1, 0.92))
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    return out_png


def make_stacked_figure(fields_df, out_png, mode, rule_footer=DEFAULT_RULE_FOOTER):
    """Green+red stacked density bars for one repeat or the equal-weight 1+2 average."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    LIVE_C, DEAD_C = "#2ca02c", "#d62728"
    fig, ax = plt.subplots(figsize=(9.4, 5.5))
    x = np.arange(len(ORDER))
    green_m, red_m, err, gfrac, ns = [], [], [], [], []
    by_rep_dots = {"repeat 1": [], "repeat 2": []}
    ex_all = []
    for j, t in enumerate(ORDER):
        if mode in ("repeat 1", "repeat 2"):
            inc = fields_df[(fields_df.repeat == mode) & (fields_df.time == t) & (fields_df.status == "included")]
            ex = fields_df[(fields_df.repeat == mode) & (fields_df.time == t) & (fields_df.status != "included")]
            gm = inc.live.mean() * K
            rm = inc.dead.mean() * K
            er = inc.total.std(ddof=1) * K if len(inc) > 1 else 0
            dots = [inc.total.to_numpy(dtype=float) * K]
            by_rep_dots[mode].append((j, dots[0]))
            ex_all.append((j, ex.total.to_numpy(dtype=float) * K))
            gf = inc.live.sum() / inc.total.sum() * 100 if inc.total.sum() else np.nan
            nn = len(inc)
        else:
            r1 = fields_df[(fields_df.repeat == "repeat 1") & (fields_df.time == t) & (fields_df.status == "included")]
            r2 = fields_df[(fields_df.repeat == "repeat 2") & (fields_df.time == t) & (fields_df.status == "included")]
            gm = 0.5 * (r1.live.mean() + r2.live.mean()) * K
            rm = 0.5 * (r1.dead.mean() + r2.dead.mean()) * K
            both = pd.concat([r1, r2], ignore_index=True)
            er = both.total.std(ddof=1) * K if len(both) > 1 else 0
            by_rep_dots["repeat 1"].append((j, r1.total.to_numpy(dtype=float) * K))
            by_rep_dots["repeat 2"].append((j, r2.total.to_numpy(dtype=float) * K))
            ex = fields_df[(fields_df.time == t) & (fields_df.status != "included")]
            ex_all.append((j, ex.total.to_numpy(dtype=float) * K))
            gf = gm / (gm + rm) * 100 if (gm + rm) else np.nan
            nn = len(both)
        green_m.append(gm)
        red_m.append(rm)
        err.append(er)
        gfrac.append(gf)
        ns.append(nn)
    green_m = np.array(green_m)
    red_m = np.array(red_m)
    err = np.array(err)
    ax.bar(x, green_m / 1e6, width=0.62, color=LIVE_C, edgecolor="black", linewidth=0.6,
           label="Green-channel detections (SYTO 9) — live proxy")
    ax.bar(x, red_m / 1e6, width=0.62, bottom=green_m / 1e6, color=DEAD_C, edgecolor="black",
           linewidth=0.6, label="Red-channel detections (PI) — dead proxy")
    tot = (green_m + red_m) / 1e6
    ax.errorbar(x, tot, yerr=err / 1e6, fmt="none", ecolor="black", elinewidth=0.9, capsize=3)
    if mode in ("repeat 1", "repeat 2"):
        for j, vals in by_rep_dots[mode]:
            if len(vals):
                off = np.linspace(-0.15, 0.15, len(vals)) if len(vals) > 1 else np.zeros(1)
                ax.plot(j + off, vals / 1e6, "o", ms=3.6, mfc="white", mec="black", mew=0.7, ls="none")
    else:
        for rep, mk, col in (("repeat 1", "o", "#2b6cb0"), ("repeat 2", "s", "#c05621")):
            for j, vals in by_rep_dots[rep]:
                if len(vals):
                    off = np.linspace(-0.20, -0.04, len(vals)) if rep == "repeat 1" else np.linspace(0.04, 0.20, len(vals))
                    if len(vals) == 1:
                        off = np.array([-0.12 if rep == "repeat 1" else 0.12])
                    ax.plot(j + off, vals / 1e6, mk, ms=3.2, mfc="white", mec=col, mew=0.8, ls="none",
                            label=(f"{rep} fields" if j == 0 else None))
    for j, vals in ex_all:
        if len(vals):
            ax.plot(np.full(len(vals), j), vals / 1e6, "x", ms=7.5, mew=1.8, color="0.35", ls="none")
    top = np.maximum(tot + err / 1e6, np.array([
        max([max(v.max(), 0) for _, v in by_rep_dots[m]] or [0]) for m in by_rep_dots
    ]).max(axis=0) / 1e6 if len(by_rep_dots["repeat 1"]) else tot)
    for j, vals in ex_all:
        if len(vals):
            top[j] = max(top[j], vals.max() / 1e6)
    ymax = max(np.nanmax(top) * 1.28, 0.5)
    bar_top = tot + err / 1e6
    for j, (v, nn) in enumerate(zip(gfrac, ns)):
        ax.text(j, bar_top[j] + ymax * 0.03, f"{v:.0f}%", ha="center", va="bottom", fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{LAB[t]}\n(n={ns[i]})" for i, t in enumerate(ORDER)], fontsize=9)
    ax.set_ylabel("Detections cm$^{-2}$ (×10$^6$; green + red)")
    ax.set_ylim(0, ymax)
    if mode in ("repeat 1", "repeat 2"):
        title = f"{mode.capitalize()} — green + red stacked detection density (obvious outliers removed)"
        foot = ("Bars = field mean density; error bars = SD of field totals; open circles = individual field totals; "
                "grey × = excluded fields (user-prior or outlier; not used). Percentage above bar = green fraction (pooled).\n"
                + rule_footer + " One coupon per time point; fields are sub-samples.")
    else:
        title = "Repeat 1 + repeat 2 equal-weight average — green + red stacked detection density"
        foot = ("Bars = equal-weight mean of repeat 1 and repeat 2 group mean densities; error bars = SD across all "
                "included fields from both repeats; open circles/squares = repeat 1 / repeat 2 individual fields; "
                "grey × = excluded fields.\nPercentage above bar = green fraction of the repeat-average density. "
                + rule_footer)
    ax.set_title(title, fontsize=10.5)
    ax.yaxis.grid(True, ls=":", lw=0.6, color="0.75")
    ax.set_axisbelow(True)
    foot = "\n".join(textwrap.fill(line, 84) for line in foot.split("\n"))
    fig.text(0.5, 0.015, foot, ha="center", va="bottom", fontsize=7.8, color="0.35")
    fig.subplots_adjust(left=0.085, right=0.985, top=0.90, bottom=0.32)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    return out_png
