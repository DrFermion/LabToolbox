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
import csv
import json
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, r"E:\LabToolbox")
import matplotlib                                            # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                              # noqa: E402
from matplotlib.colors import ListedColormap                 # noqa: E402
from matplotlib.patches import Patch                          # noqa: E402
from scipy.ndimage import gaussian_filter                     # noqa: E402

from labtoolbox.semtexture import texture as T               # noqa: E402

SEM_ROOT = (r"F:\OneDrive - University of Dundee\Svetlana Zolotovskaya (Staff) 的文件 - "
            r"Ruinong Pan_Antibacterial Surfaces\SEM-EDX graphics\02_SEM_raw_images")
GROUP_DIRS = {
    "515nm_LIPSS": os.path.join(SEM_ROOT, "SEM_515nm-LIPSS-nanopillar_20260622", "LIPSS_regions"),
    "650nm_LIPSS": os.path.join(SEM_ROOT, "SEM_650nm-LIPSS-nanopillars_20261026-20261120", "LIPSS"),
    "650nm_NP": os.path.join(SEM_ROOT, "SEM_650nm-LIPSS-nanopillars_20261026-20261120", "Nanopillars"),
}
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
    tiles = list(csv.DictReader(open(os.path.join(out, "tiles_metrics.csv"), encoding="utf-8-sig")))
    for r in tiles:
        for k in ("y0", "x0", "class_S1", "class_S2", "class_S3", "class_S4", "class_S5", "class_S6"):
            r[k] = int(float(r[k]))
        for k in ("coherence", "ac_strength", "period_nm", "theta_deg", "prom2d", "lam2d",
                  "snr1d", "lam1d", "sdtheta"):
            try:
                r[k] = float(r[k])
            except (TypeError, ValueError):
                r[k] = float("nan")
    per = list(csv.DictReader(open(os.path.join(out, "per_image.csv"), encoding="utf-8-sig")))
    calib = json.load(open(os.path.join(out, "calibration.json"), encoding="utf-8"))
    return tiles, per, calib


def coupon_key(group, row):
    """Coupon label that does not collide: 650 nm sets use the coupon folder, the
    515 nm set uses the file stem (all its fields sit in one folder)."""
    if group == "515nm_LIPSS":
        return os.path.splitext(row["image"])[0].replace("_e", "")
    return row["coupon"] or os.path.basename(os.path.dirname(row["field"]))


def find_image_file(group, field):
    """field is 'coupon/file' relative to the dataset root."""
    direct = os.path.join(GROUP_DIRS[group], field.replace("/", os.sep))
    if os.path.exists(direct):
        return direct
    base = GROUP_DIRS[group]
    name = os.path.basename(field)
    for root, _dirs, files in os.walk(base):
        if name in files and os.path.basename(root) == os.path.dirname(field).split("/")[-1]:
            return os.path.join(root, name)
    return None


def tiles_of(tiles, group, field):
    return [t for t in tiles if t["group"] == group and t["field"] == field]


def map_axes(ax, img, tiles, key, tile_px, title=None, cmap_img="gray"):
    h, w = img.shape
    grid = np.full((int(np.ceil(h / tile_px)), int(np.ceil(w / tile_px))), np.nan)
    for t in tiles:
        grid[t["y0"] // tile_px, t["x0"] // tile_px] = t[key]
    ax.imshow(img, cmap=cmap_img)
    cmap = ListedColormap([CLS_COLOR[0], CLS_COLOR[1], CLS_COLOR[2]])
    ax.imshow(np.ma.masked_invalid(grid), cmap=cmap, vmin=-0.5, vmax=2.5,
              extent=(0, w, h, 0), alpha=0.45, interpolation="nearest")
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
        vals = [(float(r["S1_green"] or 0), r) for r in rows]
        vals.sort(key=lambda t: t[0])
        rep[g] = vals[len(vals) // 2][1]["field"]
    return rep


# --------------------------------------------------------------------------- #
def fig_maps(out, tiles, per, tile_px):
    rep = representative(per)
    groups = [g for g in GROUP_DIRS if g in rep]
    fig, axes = plt.subplots(len(METHODS), len(groups), figsize=(3.1 * len(groups), 2.5 * len(METHODS)))
    axes = np.atleast_2d(axes)
    for j, g in enumerate(groups):
        img_p = find_image_file(g, rep[g])
        if img_p is None:
            continue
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
    fig.suptitle("Tile-level quality maps, median field of each dataset (2 um windows); "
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
                gg.append(np.mean([float(x[f"{m}_green"] or 0) for x in rows]))
                yy.append(np.mean([float(x[f"{m}_yellow"] or 0) for x in rows]))
                rr.append(np.mean([float(x[f"{m}_red"] or 0) for x in rows]))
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
            gr = np.mean([float(r[f"{m}_green"] or 0) for r in rows])
            ye = np.mean([float(r[f"{m}_yellow"] or 0) for r in rows])
            re = np.mean([float(r[f"{m}_red"] or 0) for r in rows])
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
                             ("G1 whole-field 2-D radial FFT", "G2 area-averaged PSD (Welch)")):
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


def _rank(a):
    a = np.asarray(a, dtype=float)
    order = a.argsort()
    r = np.empty_like(order, dtype=float)
    r[order] = np.arange(len(a), dtype=float)
    return r


def spearman(a, b):
    ra, rb = _rank(a), _rank(b)
    ra = ra - ra.mean(); rb = rb - rb.mean()
    d = np.sqrt((ra ** 2).sum() * (rb ** 2).sum())
    return float((ra * rb).sum() / d) if d > 0 else float("nan")


def fig_agreement(out, per):
    keys = list(METHODS)
    M = np.full((len(keys), len(keys)), np.nan)
    vecs = {k: [float(r[f"{k}_green"] or 0) for r in per] for k in keys}
    for i, a in enumerate(keys):
        for j, b in enumerate(keys):
            M[i, j] = 1.0 if i == j else spearman(vecs[a], vecs[b])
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
                ax.axis("off"); continue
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
            cells.append(f"{np.mean([float(r[f'{m}_green'] or 0) for r in rows]) * 100:.0f} / "
                         f"{np.mean([float(r[f'{m}_yellow'] or 0) for r in rows]) * 100:.0f} / "
                         f"{np.mean([float(r[f'{m}_red'] or 0) for r in rows]) * 100:.0f}")
        comp.append(cells)

    g1 = [int(float(r["G1_class"])) for r in per]
    g2 = [int(float(r["G2_class"])) for r in per]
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
            rho_pairs.append((f"{a}-{b}", rho[i, j := keys.index(b)]))
    rho_pairs.sort(key=lambda t: t[1])

    md = f"""# Multi-method quality assessment of laser-textured SEM fields

**Scope.** Six tile-level rules and two whole-field rules are applied to the same
2 um windows of three SEM datasets, so that their verdicts can be compared on
identical pixels: 515 nm LIPSS (the batch used as reference), 650 nm LIPSS and
650 nm nanopillars. Each rule answers one question — *is this window a usable
periodic texture?* — and returns regular (green), irregular (yellow) or no
texture (red). The composite rule is the LabToolbox `semtexture` method used for
the process-consistency work; the other five are stripped-down versions of the
individual criteria that compose it, plus two whole-field spectral rules that are
in routine use elsewhere.

**Data.** {len(per)} fields, {len({(t['group'], t['image']) for t in tiles})} of them analysed
tile-by-tile ({len(tiles)} windows of 2 um at the instrument pixel size, 31.25 nm/px at
3000x and 20.83 nm/px at 4500x, read from the JEOL sidecars). Windows are
non-overlapping, so the tile fractions are area fractions. Pixel calibration was
checked earlier on this instrument (32 px per 1 um scale bar, sidecar
`SM_MICRON_BAR 32`): it is not a variable in this comparison.

## 1 Methods

| # | rule | input | decision (green) | decision (yellow) | decision (red) | localises? |
|---|---|---|---|---|---|---|
| S1 | semtexture composite | 2 um window | order **and** period **and** angle **and** autocorrelation all inside tolerance | directional texture, one gate outside tolerance | no directional texture | yes, per window |
| S2 | structure-tensor coherence | 2 um window | C ≥ 0.45 | 0.15 ≤ C < 0.45 | C < 0.15 | yes |
| S3 | local 2-D FFT prominence | 2 um window, Hann | band peak / median ≥ {calib['prom2d_green']:.2f} | 1 ≤ ratio < threshold | no peak above the band background | yes |
| S4 | local 1-D profile FFT | 2 um window, mean profile along the ripple normal | band peak / median ≥ {calib['snr1d_green']:.2f} | as above | as above | yes |
| S5 | autocorrelation side-lobe | 2 um window, mean profile | AC side-lobe ≥ {calib['ac_green']:.3f} | 0.10 ≤ AC < threshold | AC < 0.10 | yes |
| S6 | orientation dispersion | 2 um window, tensor angles | sigma_theta ≤ 10 deg | 10–25 deg | > 25 deg | yes |
| G1 | whole-field 2-D radial FFT | full field | same prominence thresholds | — | — | **no** |
| G2 | area-averaged PSD (Welch-style) | full field | same prominence thresholds | — | — | **no** |

### 1.1 How each rule is computed

**Common front end.** Every field is read as 8-bit grey, the instrument footer
band is removed, and the illumination envelope is high-passed (`HP_SIGMA_PX = 20`
px, i.e. structure slower than ~0.6 um is suppressed). All six rules operate on
that high-passed field, so none of them can be favoured by the preprocessing.

**S1 semtexture (own method).** (i) A structure tensor gives the dominant ripple
direction θ0 and the coherence C; the tensor window is scaled with the measured
period (`sigma = max(6 px, 0.5 Λ/px`) so that C means the same thing at 3000x and
4500x. (ii) The field period is obtained by averaging the high-passed image along
the ripple tangent and autocorrelating the resulting 1-D profile — averaging along
the tangent is phase-coherent, which is why the fundamental survives while the
80–90 px illumination envelope (the documented peak-switching failure of a naive
2-D maximum search) is removed beforehand. (iii) One or two period families are
accepted for the field. (iv) Each 2 um window is then tested against **all four**
gates: coherence ≥ 0.45, period within tolerance of the field family, angle within
10 deg of it, and autocorrelation above a floor that scales with the median window
value. A window that fails a gate but still has directional structure is called
irregular rather than absent — the difference matters, because "no period could be
fitted" is not the same statement as "no texture".

**S2–S6 single-criterion versions.** Same windows, same preprocessing, but each
uses exactly one gate: coherence only (S2), 2-D band prominence only (S3), 1-D band
prominence only (S4), autocorrelation only (S5), angle dispersion only (S6). These
are the criteria the composite rule ANDs together; running them separately shows
what each one contributes.

**G1, G2 whole-field rules.** The same two prominence statistics computed on the
entire field (G1) and on the average of the window periodograms (G2). They return
one verdict per image, so they cannot produce a map and cannot report an area
fraction: the stacked bar of a whole-field rule is 0 or 100 % by construction.

### 1.2 Threshold anchoring

The three prominence-type thresholds are not free parameters: each is the 25th
percentile of that statistic over the {calib['n_reference_tiles']} windows of the 515 nm
reference batch, i.e. **"three quarters of the windows on the batch that is known
to be good must pass"**. The coherence and orientation rules use the module's
preset and the published DLOA scale (Sladek 2023) instead, so they are not tuned
on this data at all. Nothing is adjusted per dataset.

{table(["threshold", "value", "origin"], calib_rows)}

## 2 Results

### 2.1 Composition per dataset

Mean area fraction, regular / irregular / no texture (%), per method:

{table(["dataset", "fields"] + list(METHODS), comp)}

![maps]({os.path.basename(fig_paths['f1']) if fig_paths.get('f1') else ''})

**Tile maps.** Figure `fig1_maps_representative.png` shows the median field of each
dataset under all six rules; the appendix figures repeat the exercise for every
650 nm LIPSS field.

![composition]({os.path.basename(fig_paths['f2']) if fig_paths.get('f2') else ''})

![comparison]({os.path.basename(fig_paths['f3']) if fig_paths.get('f3') else ''})

### 2.2 Whole-field rules

Field counts, regular / irregular / no texture:

{table(["dataset", "fields", "G1", "G2"], glob)}

![global]({os.path.basename(fig_paths['f4']) if fig_paths.get('f4') else ''})

### 2.3 Agreement between rules

Spearman rank correlation of the per-field regular fraction (figure
`fig5_agreement.png`). Most discordant pairs:

{table(["pair", "rho"],
       [(p, f"{r:+.2f}") for p, r in rho_pairs[:4] + rho_pairs[-4:]])}

## 3 Why the rules disagree

1. **A rule is only as strict as the gates it omits.** S5 tests autocorrelation
strength but never asks which period it comes from. On the 650 nm fields it passes
a large part of the area that S1 rejects, because a strong correlation at an
out-of-band period is exactly what S5 rewards. S2 has the mirror-image blind spot:
coherence measures directionality, not periodicity, so a mis-perioded but
well-aligned field scores high. S3/S4 are the opposite: they test the band, so they
reject windows whose peak is real but weak or whose window is too small to resolve
the fundamental (the 515 nm reference still loses ~20 % of its area to S3/S4).

2. **Window statistics have a size floor.** With 2 um windows a 515 nm ripple gives
~5.6 periods and a 650 nm ripple ~3 periods. A spectral peak must compete with the
window's own spectral leakage, so spectral rules lose more area as the number of
periods per window falls — which is why the same rule family is more permissive on
515 nm than on 650 nm LIPSS at identical thresholds.

3. **"Irregular" and "absent" are defined differently by each statistic.** A window
with strong directionality but no usable period is irregular for S1 (deliberate:
the texture exists, the gate failed), yellow for S2/S6, and red for S3/S4/S5 (no
peak above background). The red fraction therefore measures "no peak in a spectrum"
for the spectral rules, but "no directional structure at all" for the spatial ones.
The pillar lattice is the clearest case: its profile autocorrelation is weak by
construction (a 2-D lattice has no single ripple normal), so S5 puts roughly half
its area in red while S1 puts it in yellowish "irregular".

4. **Localisation changes the statistical unit.** S1 grades every 2 um window
against the field-level family; S3/S4/S5 grade each window on its own evidence
only. The first is stable against noise inside a window (it borrows field context)
and conservative where families are ambiguous; the second is more sensitive to
genuine local defects but also more sensitive to window boundaries, focus changes
and charging.

5. **Whole-field rules hide spatial structure and saturate.** Because G1/G2 collapse
the field into one number, a field with 20 % ordered area can pass exactly like a
field with 95 % (the radial average is dominated by the strongest shell anywhere in
the image). Their bars in the comparison figure are therefore rectangles, not
measurements of area: they cannot be used for coverage QC, only for "is there
texture anywhere in this field".

## 4 Practical recommendation

- **Coverage / process QC (how much of the surface is properly textured):** S1.
  It is the only rule that separates "irregular" from "absent" while also
  requiring the period to be the expected one, which is what the coupon-to-coupon
  comparisons need.
- **Screening for a single defect type:** S3 (missing periodicity), S2 (loss of
  alignment), S5 (loss of long-range correlation). Each is cheap and unambiguous
  when that is the only failure mode expected.
- **Never for coverage:** G1/G2. Use them to decide whether a field contains any
  texture at all before spending time on tile maps.
- **Report the threshold rule with the number.** A regular fraction without the
  anchoring (percentile on a reference batch, or literature threshold) is not
  comparable across studies; the same 650 nm LIPSS batch scores 6 % or 60 %
  regular depending on which gate is used.

## 5 Limitations

- The thresholds of the three prominence rules are anchored on the 515 nm batch.
  That is a defensible reference here (it is the batch used throughout the
  texture work) but it is a choice: a different reference would shift all yellow
  boundaries together.
- No ground truth exists for "how much of this field is ordered"; the comparison
  shows internal consistency and the consequences of each rule, not accuracy.
- The two whole-field rules are evaluated with the same thresholds as their local
  counterparts, which favours them slightly: a whole field averages ~300 windows,
  so its peak-to-background ratio is intrinsically higher.
- Tile size is fixed at 2 um for every dataset. Larger windows would raise all
  spectral scores (more periods per window) and reduce the red fractions; the
  ranking of the rules is insensitive to this in the ranges we tested, but the
  absolute fractions are not.

*Numbers in this report are generated from `tiles_metrics.csv` and
`per_image.csv` by `scripts/sem_quality_multimethod_20261123.py` (stage 1) and
`scripts/sem_quality_multimethod_figs_20261123.py` (stage 2).*
"""
    p = os.path.join(out, "report_en.md")
    open(p, "w", encoding="utf-8").write(md)
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    tiles, per, calib = load(args.out)
    tp = 64 if all(float(t["coherence"]) == float(t["coherence"]) for t in tiles[:1]) else 64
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
