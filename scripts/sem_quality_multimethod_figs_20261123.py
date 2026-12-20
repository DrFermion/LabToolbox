# -*- coding: utf-8 -*-
"""Multi-method SEM texture-quality benchmark, stage 2: figures + report.

Reads the stage-1 outputs (tiles_metrics.csv, per_image.csv, calibration.json)
and produces

  maps/<group>/<method>/<image>.png     tile colour map for every localising method
  fig1_maps_representative.png          one field per dataset x six methods
  fig2_composition_stacked.png          stacked green/yellow/red bars, one panel per method
  fig3_method_comparison.png            method-by-dataset stacked comparison
  fig4_global_methods.png               whole-field methods: one decision per image
  fig5_agreement.png                    rank correlation of per-image green fractions
  fig6..fig10 appendix map grids (650 nm LIPSS, all fields, per method)
  report_en.md                          the written report (numbers injected from the data)

Colours: green = regular, yellow = irregular, red = no texture (as requested).
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import matplotlib                                            # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                              # noqa: E402
from matplotlib.colors import ListedColormap                 # noqa: E402
from matplotlib.patches import Patch                          # noqa: E402

from labtoolbox.semtexture import texture as T               # noqa: E402
from labtoolbox.semtexture.benchmark import image_directories, read_tables, spearman  # noqa: E402

GROUP_DIRS = image_directories()
GROUP_TITLE = {
    "515nm_LIPSS": "515 nm LIPSS (reference)",
    "650nm_LIPSS": "650 nm LIPSS",
    "650nm_NP": "650 nm nanopillars",
}
METHODS = {
    "S1": "S1 semtexture composite (own method)",
    "S2": "S2 structure-tensor coherence",
    "S3": "S3 local 2-D FFT prominence",
    "S4": "S4 local 1-D profile FFT",
    "S5": "S5 autocorrelation side-lobe",
    "S6": "S6 orientation dispersion",
}
COL = {"green": "#2aa14a", "yellow": "#f2b705", "red": "#cc2222"}
CLS_COLOR = {2: (0.16, 0.63, 0.28), 1: (0.98, 0.75, 0.10), 0: (0.80, 0.13, 0.13)}


# --------------------------------------------------------------------------- #
def load(out):
    tiles, per, calib = read_tables(out)
    for r in tiles:
        for k in ("y0", "x0", "class_S1", "class_S2", "class_S3", "class_S4", "class_S5", "class_S6"):
            r[k] = int(float(r[k]))
        for k in ("coherence", "ac_strength", "period_nm", "theta_deg", "prom2d", "lam2d",
                  "snr1d", "lam1d", "sdtheta"):
            try:
                r[k] = float(r[k])
            except (TypeError, ValueError):
                r[k] = float("nan")
    return tiles, per, calib


def coupon_key(group, row):
    """Coupon label that does not collide: 650 nm sets use the coupon folder, the
    515 nm set uses the file stem (all its fields sit in one folder)."""
    if group == "515nm_LIPSS":
        return os.path.splitext(row["image"])[0].replace("_e", "")
    return row["coupon"] or os.path.basename(os.path.dirname(row["field"]))


def find_image_file(group, field):
    """Resolve only the exact relative path, never a namesake on another coupon."""
    direct = os.path.join(GROUP_DIRS[group], field.replace("/", os.sep))
    return direct if os.path.isfile(direct) else None


def tiles_of(tiles, group, field):
    return [t for t in tiles if t["group"] == group and t["field"] == field]


def map_axes(ax, img, tiles, key, tile_px, title=None, cmap_img="gray"):
    size = int(tiles[0].get("tile_px", tile_px))
    classes = ({"x0": t["x0"], "y0": t["y0"], "class": t[key]} for t in tiles)
    grid = T._rasterise_classes(classes, img.shape, size)
    ax.imshow(img, cmap=cmap_img)
    cmap = ListedColormap([CLS_COLOR[0], CLS_COLOR[1], CLS_COLOR[2]])
    ax.imshow(np.ma.masked_less(grid, 0), cmap=cmap, vmin=-0.5, vmax=2.5,
              alpha=0.45, interpolation="nearest")
    ax.set_xticks([]); ax.set_yticks([])
    if title:
        ax.set_title(title, fontsize=8)


def representative(per):
    """One field per dataset: the median-ordered field of that dataset (S1 basis)."""
    rep = {}
    for g in GROUP_DIRS:
        rows = [r for r in per if r["group"] == g]
        if not rows:
            continue
        vals = [(float(r["S1_green"]), r) for r in rows]
        vals.sort(key=lambda t: t[0])
        rep[g] = vals[len(vals) // 2][1]["field"]
    return rep


# --------------------------------------------------------------------------- #
def fig_maps(out, tiles, per, tile_px):
    rep = representative(per)
    groups = [g for g in GROUP_DIRS if g in rep]
    fig, axes = plt.subplots(len(METHODS), len(groups), squeeze=False,
                             figsize=(3.1 * len(groups), 2.5 * len(METHODS)))
    for j, g in enumerate(groups):
        img_p = find_image_file(g, rep[g])
        if img_p is None:
            raise FileNotFoundError(f"Missing field {g}: {rep[g]}")
        img = T._crop_scalebar(T._load_gray(img_p))
        tl = tiles_of(tiles, g, rep[g])
        for i, m in enumerate(METHODS):
            ax = axes[i, j]
            map_axes(ax, img, tl, f"class_{m}", tile_px,
                     title=(f"{m} | {GROUP_TITLE[g]}\n{rep[g]}" if i == 0 else f"{m} | {rep[g]}"))
    handles = [Patch(color=COL["green"], label="regular"),
               Patch(color=COL["yellow"], label="irregular"),
               Patch(color=COL["red"], label="no texture")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9,
               bbox_to_anchor=(0.5, 0.005))
    fig.suptitle("Tile-level quality maps, median field of each dataset; "
                 "rows S1 semtexture, S2 coherence, S3 local 2-D FFT, "
                 "S4 local 1-D FFT, S5 autocorrelation, S6 orientation dispersion", fontsize=9.5)
    fig.tight_layout(rect=(0, 0.05, 1, 0.93))
    p = os.path.join(out, "fig1_maps_representative.png")
    fig.savefig(p, dpi=170, bbox_inches="tight"); plt.close(fig)
    return p


def _stacked(ax, labels, green, yellow, red, width=0.8):
    x = np.arange(len(labels))
    ax.bar(x, green, width, color=COL["green"], label="regular")
    ax.bar(x, green, width, bottom=green, color=COL["yellow"], label="irregular")
    ax.bar(x, red, width, bottom=np.array(green) + np.array(yellow), color=COL["red"], label="no texture")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=90, fontsize=6)
    ax.set_ylim(0, 1)


def fig_composition(out, per):
    """One panel per method; bars = coupons (mean area fraction over its fields)."""
    groups = [g for g in GROUP_DIRS if any(r["group"] == g for r in per)]
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 7.2), sharey=True)
    axes = axes.ravel()
    for ax, m in zip(axes, METHODS):
        labels, gg, yy, rr = [], [], [], []
        for g in groups:
            by_coupon = defaultdict(list)
            for r in per:
                if r["group"] != g:
                    continue
                cp = coupon_key(g, r)
                by_coupon[cp].append(r)
            for cp in sorted(by_coupon):
                rows = by_coupon[cp]
                labels.append(f"{g.split('_')[0]}\n{cp}")
                gg.append(np.mean([float(x[f"{m}_green"]) for x in rows]))
                yy.append(np.mean([float(x[f"{m}_yellow"]) for x in rows]))
                rr.append(np.mean([float(x[f"{m}_red"]) for x in rows]))
        _stacked(ax, labels, gg, yy, rr)
        ax.set_title(METHODS[m], fontsize=10)
        for i, lab in enumerate(labels):
            if lab != labels[0] and lab.split("\n")[0] != labels[i - 1].split("\n")[0]:
                ax.axvline(i - 0.5, color="0.6", lw=0.8, ls=":")
        ax.set_ylim(0, 1)
    for ax in axes[3:]:
        ax.set_xlabel("coupon (dataset on top line)", fontsize=8)
    for ax in axes[::3]:
        ax.set_ylabel("area fraction", fontsize=9)
    handles = [Patch(color=COL["green"], label="regular"),
               Patch(color=COL["yellow"], label="irregular"),
               Patch(color=COL["red"], label="no texture")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=10)
    fig.suptitle("Composition of the field area per coupon, by method", fontsize=12)
    fig.tight_layout(rect=(0, 0.045, 1, 0.96))
    p = os.path.join(out, "fig2_composition_stacked.png")
    fig.savefig(p, dpi=165); plt.close(fig)
    return p


def fig_compare(out, per):
    """Dataset-mean composition per method (grouped stacked bars)."""
    groups = [g for g in GROUP_DIRS if any(r["group"] == g for r in per)]
    n = len(groups)
    fig, ax = plt.subplots(figsize=(10.5, 5.0))
    w = 0.13
    for j, g in enumerate(groups):
        rows = [r for r in per if r["group"] == g]
        for i, m in enumerate(METHODS):
            base = j * 1.0 + (i - (len(METHODS) - 1) / 2) * w
            gr = np.mean([float(r[f"{m}_green"]) for r in rows])
            ye = np.mean([float(r[f"{m}_yellow"]) for r in rows])
            re = np.mean([float(r[f"{m}_red"]) for r in rows])
            ax.bar(base, gr, w * 0.92, color=COL["green"])
            ax.bar(base, q := ye, w * 0.92, bottom=gr, color=COL["yellow"])
            ax.bar(base, re, w * 0.92, bottom=gr + q, color=COL["red"])
            ax.text(base, 1.02, m, ha="center", va="bottom", fontsize=6, rotation=90)
    ax.set_xticks(range(n)); ax.set_xticklabels([GROUP_TITLE[g] for g in groups], fontsize=10)
    ax.set_ylim(0, 1.14); ax.set_ylabel("mean area fraction over fields")
    handles = [Patch(color=COL["green"], label="regular"),
               Patch(color=COL["yellow"], label="irregular"),
               Patch(color=COL["red"], label="no texture")]
    ax.legend(handles=handles, ncol=3, frameon=False, loc="upper center")
    ax.set_title("Method comparison: what each rule calls regular / irregular / absent", fontsize=11)
    fig.tight_layout()
    p = os.path.join(out, "fig3_method_comparison.png")
    fig.savefig(p, dpi=170); plt.close(fig)
    return p


def fig_global(out, per):
    """G1/G2 make one decision per image: show that as full-width single-colour rows."""
    groups = [g for g in GROUP_DIRS if any(r["group"] == g for r in per)]
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.6), sharey=True)
    for ax, key, name in zip(axes, ("G1_class", "G2_class"),
                             ("G1 whole-field 2-D radial FFT", "G2 mean window prominence")):
        y = 0
        ticks, labels = [], []
        for g in groups:
            rows = [r for r in per if r["group"] == g]
            for r in sorted(rows, key=lambda x: x["field"]):
                c = int(float(r[key]))
                ax.barh(y, 1.0, color=[COL["red"], COL["yellow"], COL["green"]][c], height=0.85)
                labels.append(f"{g.split('_')[0]}:{r['field']}"); ticks.append(y)
                y += 1
            ax.axhline(y - 0.5, color="0.5", lw=0.8)
        ax.set_yticks(ticks); ax.set_yticklabels(labels, fontsize=4.5)
        ax.set_xlim(0, 1); ax.set_title(name, fontsize=10)
        ax.set_xlabel("area fraction (one decision per field = 0 or 1)")
        ax.invert_yaxis()
    handles = [Patch(color=COL["green"], label="regular"),
               Patch(color=COL["yellow"], label="irregular"),
               Patch(color=COL["red"], label="no texture")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=10)
    fig.suptitle("Whole-field methods cannot localise: every field is entirely one class", fontsize=11)
    fig.tight_layout(rect=(0, 0.05, 1, 0.94))
    p = os.path.join(out, "fig4_global_methods.png")
    fig.savefig(p, dpi=150); plt.close(fig)
    return p


def fig_agreement(out, per):
    keys = list(METHODS)
    M = np.full((len(keys), len(keys)), np.nan)
    vecs = {k: [float(r[f"{k}_green"]) for r in per] for k in keys}
    for i, a in enumerate(keys):
        for j, b in enumerate(keys):
            M[i, j] = spearman(vecs[a], vecs[b])
    fig, ax = plt.subplots(figsize=(5.6, 4.8))
    im = ax.imshow(M, vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(len(keys))); ax.set_xticklabels(keys)
    ax.set_yticks(range(len(keys))); ax.set_yticklabels(keys)
    for i in range(len(keys)):
        for j in range(len(keys)):
            ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=8,
                    color="black" if abs(M[i, j]) > 0.35 else "0.25")
    fig.colorbar(im, ax=ax, label="Spearman rho of per-field regular fraction")
    ax.set_title("Rank agreement between methods (all fields)", fontsize=10)
    fig.tight_layout()
    p = os.path.join(out, "fig5_agreement.png")
    fig.savefig(p, dpi=170); plt.close(fig)
    return p, M


def fig_appendix_maps(out, tiles, per, tile_px, group="650nm_LIPSS"):
    files = sorted({t["field"] for t in tiles if t["group"] == group})
    if not files:
        return []
    made = []
    for m in METHODS:
        n = len(files)
        ncol = min(5, n)
        nrow = int(np.ceil(n / ncol))
        fig, axes = plt.subplots(nrow, ncol, figsize=(2.5 * ncol, 2.2 * nrow))
        axes = np.atleast_1d(axes).ravel()
        for ax, im_name in zip(axes, files):
            p_img = find_image_file(group, im_name)
            if p_img is None:
                raise FileNotFoundError(f"Missing field {group}: {im_name}")
            img = T._crop_scalebar(T._load_gray(p_img))
            map_axes(ax, img, tiles_of(tiles, group, im_name), f"class_{m}", tile_px,
                     title=im_name.replace(".bmp", ""))
        for ax in axes[len(files):]:
            ax.axis("off")
        handles = [Patch(color=COL["green"], label="regular"),
                   Patch(color=COL["yellow"], label="irregular"),
                   Patch(color=COL["red"], label="no texture")]
        fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=9)
        fig.suptitle(f"{METHODS[m]} — {GROUP_TITLE[group]}, all fields", fontsize=11)
        fig.tight_layout(rect=(0, 0.04, 1, 0.95))
        p = os.path.join(out, f"figA_{m}_{group}_maps.png")
        fig.savefig(p, dpi=140); plt.close(fig)
        made.append(p)
    return made


# --------------------------------------------------------------------------- #
def write_report(out, tiles, per, calib, fig_paths, rho):
    calib_rows = [
        ("local 2-D FFT prominence (S3)", f"prom2d ≥ {calib['prom2d_green']:.2f}",
         f"25th pct of {calib['n_reference_tiles']} reference windows"),
        ("local 1-D profile FFT (S4)", f"snr1d ≥ {calib['snr1d_green']:.2f}", "same anchoring"),
        ("autocorrelation side-lobe (S5)", f"ac ≥ {calib['ac_green']:.3f}", "same anchoring"),
        ("structure-tensor coherence (S2)", f"C ≥ {calib['coherence_green']:.2f}",
         "module preset (calibrated 2026-11-03); soft floor 0.15"),
        ("orientation dispersion (S6)", f"sigma_theta ≤ {calib['sdtheta_green_deg']:.0f} deg",
         "Sladek 2023 (DLOA < 10 deg = highly regular); yellow to 25 deg"),
        ("semtexture composite (S1)", "conjunction of the module gates",
         "coherence, period match to the field family, angle tolerance, AC floor"),
    ]

    def table(header, rows):
        s = "| " + " | ".join(header) + " |\n|" + "|".join(["---"] * len(header)) + "|\n"
        for r in rows:
            s += "| " + " | ".join(str(c) for c in r) + " |\n"
        return s

    groups = [g for g in GROUP_DIRS if any(r["group"] == g for r in per)]
    comp = []
    for g in groups:
        rows = [r for r in per if r["group"] == g]
        cells = [GROUP_TITLE[g], len(rows)]
        for m in METHODS:
            cells.append(f"{np.mean([float(r[f'{m}_green']) for r in rows]) * 100:.0f} / "
                         f"{np.mean([float(r[f'{m}_yellow']) for r in rows]) * 100:.0f} / "
                         f"{np.mean([float(r[f'{m}_red']) for r in rows]) * 100:.0f}")
        comp.append(cells)

    glob = []
    for g in groups:
        rows = [r for r in per if r["group"] == g]
        c1 = [int(float(r["G1_class"])) for r in rows]
        c2 = [int(float(r["G2_class"])) for r in rows]
        glob.append([GROUP_TITLE[g], len(rows),
                     f"{c1.count(2)}/{c1.count(1)}/{c1.count(0)}",
                     f"{c2.count(2)}/{c2.count(1)}/{c2.count(0)}"])

    rho_pairs = []
    keys = list(METHODS)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            rho_pairs.append((f"{a}-{b}", rho[i, keys.index(b)]))
    rho_pairs.sort(key=lambda t: t[1])

    tile_um = float(calib["tile_um"])
    reference = GROUP_TITLE[calib["reference_group"]]
    covered = len({(t["group"], t["field"]) for t in tiles})
    md = f"""# Multi-method quality assessment of laser-textured SEM fields

**Scope.** {len(per)} fields, {covered} analysed tile-by-tile. The local rules
share {len(tiles)} valid, non-overlapping windows with a target side length of
{tile_um:g} µm. The number of pixels per window is recorded separately for each field.
Uncovered margins and excluded windows do not contribute to the local fractions.

## 1 Methods

| rule | measure | domain | regular | irregular | no texture | map |
|---|---|---|---|---|---|---|
| S1 | semtexture composite | {tile_um:g} µm window | order **and** period **and** angle **and** autocorrelation all inside tolerance | directional texture, one gate outside tolerance | no directional texture | yes, per window |
| S2 | structure-tensor coherence | {tile_um:g} µm window | C ≥ 0.45 | 0.15 ≤ C < 0.45 | C < 0.15 | yes |
| S3 | local 2-D FFT prominence | {tile_um:g} µm window, Hann | band peak / median ≥ {calib['prom2d_green']:.2f} | 1 ≤ ratio < threshold | no peak above the band background | yes |
| S4 | local 1-D profile FFT | {tile_um:g} µm window, mean profile along the ripple normal | band peak / median ≥ {calib['snr1d_green']:.2f} | as above | as above | yes |
| S5 | autocorrelation side-lobe | {tile_um:g} µm window, mean profile | AC side-lobe ≥ {calib['ac_green']:.3f} | 0.10 ≤ AC < threshold | AC < 0.10 | yes |
| S6 | orientation dispersion | {tile_um:g} µm window, tensor angles | sigma_theta ≤ 10 deg | 10–25 deg | > 25 deg | yes |
| G1 | whole-field 2-D radial FFT | full field | same prominence thresholds | — | — | **no** |
| G2 | mean of window prominences | full field | same prominence thresholds | — | — | **no** |

### 1.1 Units and calibration

S1 combines coherence, period, orientation and autocorrelation using the
morphology-dependent criteria of the texture module. S2–S6 evaluate related
properties separately. G1 operates on the entire field; G2 is the mean of
finite 2-D spectral prominences of valid windows, not a mean periodogram.
Neither G1 nor G2 estimates an area fraction.

The reference group is {reference}. Thresholds for S3, S4 and S5 use the 25th
percentiles of the respective reference statistics. They are not external
pass/fail standards.

{table(["threshold", "value", "origin"], calib_rows)}

## 2 Results

### 2.1 Composition per dataset

Mean area fraction, regular / irregular / no texture (%), per method:

{table(["dataset", "fields"] + list(METHODS), comp)}

![maps]({os.path.basename(fig_paths['f1']) if fig_paths.get('f1') else ''})

**Tile maps.** Representative fields were selected by S1 regular fraction.
Each field has equal weight in the mean; these are not coupon-level averages.

![composition]({os.path.basename(fig_paths['f2']) if fig_paths.get('f2') else ''})

![comparison]({os.path.basename(fig_paths['f3']) if fig_paths.get('f3') else ''})

### 2.2 Whole-field rules

Field counts, regular / irregular / no texture:

{table(["dataset", "fields", "G1", "G2"], glob)}

![global]({os.path.basename(fig_paths['f4']) if fig_paths.get('f4') else ''})

### 2.3 Agreement between rules

Spearman rank correlation of the per-field regular fraction. Equal observations
receive average ranks; a constant vector has no defined rank correlation.

{table(["pair", "rho"], [(pair, f"{r:+.2f}" if np.isfinite(r) else "n/a")
                           for pair, r in rho_pairs])}

## 3 Interpretation

Agreement here refers to the same fields viewed under different rules.
It does not establish absolute accuracy or independent replication. The results
depend on window size, pixel calibration, the reference set and the criterion.
"""
    p = os.path.join(out, "report_en.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(md)
    return p


def main(argv=None):
    ap = argparse.ArgumentParser(description="Use the same LABTOOLBOX_SEM_ROOT and group overrides as stage 1.")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    tiles, per, calib = load(args.out)
    tp = None  # per-field pixel size is stored in the window table
    fig_paths = {}
    fig_paths["f1"] = fig_maps(args.out, tiles, per, tp)
    fig_paths["f2"] = fig_composition(args.out, per)
    fig_paths["f3"] = fig_compare(args.out, per)
    fig_paths["f4"] = fig_global(args.out, per)
    fig_paths["f5"], rho = fig_agreement(args.out, per)
    for g in ("515nm_LIPSS", "650nm_LIPSS", "650nm_NP"):
        fig_appendix_maps(args.out, tiles, per, tp, group=g)
    rep = write_report(args.out, tiles, per, calib, fig_paths, rho)
    print("figures:", fig_paths)
    print("report:", rep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
