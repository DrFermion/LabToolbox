# -*- coding: utf-8 -*-
"""Multi-method SEM texture-quality benchmark, stage 1: per-tile metrics.

Purpose
-------
Take the SEM fields already analysed for texture integrity (515 nm LIPSS, 650 nm
LIPSS, 650 nm nanopillars) and score the SAME 2 um tiles with six independent
quality rules plus two whole-field rules, so that the methods can be compared on
identical pixels.

Every method answers the same question -- "is this window a usable periodic
texture?" -- with three classes that are reported as
    GREEN = regular  (periodic texture inside the admissible band, well ordered)
    YELLOW = irregular (directional texture present but out of tolerance)
    RED = no texture (no measurable periodicity / no directional structure)

Methods
-------
S1  semtexture composite        (this lab's own method: coherence + period match
                                 against the field family + orientation tolerance
                                 + autocorrelation floor, per tile)
S2  structure-tensor coherence  (C thresholds only)
S3  local 2-D FFT peak prominence in the period band
S4  local 1-D profile FFT peak prominence (mean profile along the ripple normal)
S5  local autocorrelation side-lobe strength
S6  local orientation dispersion (DLOA-style circular SD of the tensor angle)
G1  whole-field 2-D radial FFT prominence      (one decision per image -> no map)
G2  mean of valid windows' FFT prominences    (one decision per image -> no map)

Thresholds for the three prominence-type rules are anchored on the 515 nm LIPSS
reference batch: the threshold is the 25th percentile of the tile distribution of
that batch, i.e. "75 % of the windows on the batch that is known to be good must
pass".  The composite method uses the module's calibrated preset, and the
coherence / orientation rules use the module's and the literature's (Sladek 2023,
DLOA < 10 deg = highly regular) values.  Nothing is tuned per group.

Outputs (into --out)
--------------------
tiles_metrics.csv   one row per tile per image, all six scores and classes
per_image.csv       green/yellow/red area fractions per method per image
calibration.json    the anchored thresholds and the reference percentiles
maps/<group>/<method>/<image>.png   tile colour map (only for S1-S6)
run.log             progress
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import sys
import time

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.signal import get_window

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from labtoolbox.semtexture import texture as T          # noqa: E402
from labtoolbox.semtexture.benchmark import dataset_identity, image_directories  # noqa: E402

GROUP_DIRS = image_directories()
GROUPS = [
    # label, image glob, period band (nm), allow contrast-enhanced (_e) copies
    #   515 nm folders only hold the _e copies; the _crop_scalebar() inside the module
    #   removes the instrument footer band that comes with them.
    ("515nm_LIPSS", os.path.join(glob.escape(GROUP_DIRS["515nm_LIPSS"]), "*.bmp"), (240.0, 800.0), True),
    ("650nm_LIPSS", os.path.join(glob.escape(GROUP_DIRS["650nm_LIPSS"]), "*", "*.bmp"), (380.0, 1200.0), False),
    ("650nm_NP", os.path.join(glob.escape(GROUP_DIRS["650nm_NP"]), "*", "*", "*.bmp"), (380.0, 1200.0), False),
]

GREEN, YELLOW, RED = 2, 1, 0
CLASS_COLOR = {GREEN: (0.16, 0.63, 0.28), YELLOW: (0.98, 0.75, 0.10), RED: (0.80, 0.13, 0.13)}


# --------------------------------------------------------------------------- #
# per-tile scores
# --------------------------------------------------------------------------- #
def _radial_spectrum(field, px_nm, band_nm):
    """Radially averaged power spectrum of a square window or of a whole field."""
    h, w = field.shape
    wy = get_window("hann", h)
    wx = get_window("hann", w)
    P = np.abs(np.fft.fftshift(np.fft.fft2(field * np.outer(wy, wx)))) ** 2
    fy = np.fft.fftshift(np.fft.fftfreq(h, d=px_nm))          # cycles / nm
    fx = np.fft.fftshift(np.fft.fftfreq(w, d=px_nm))
    FX, FY = np.meshgrid(fx, fy)
    R = np.hypot(FX, FY)
    df = 1.0 / (min(h, w) * px_nm)
    lo, hi = 1.0 / band_nm[1], 1.0 / band_nm[0]
    nb = max(int(round((hi - lo) / df)), 4)
    edges = lo + df * np.arange(nb + 1)
    idx = np.digitize(R.ravel(), edges) - 1
    pw = P.ravel()
    ok = (idx >= 0) & (idx < nb)
    if not ok.any():
        return None
    sums = np.bincount(idx[ok], weights=pw[ok], minlength=nb)
    return sums, edges, df


def _prom_from_radial(tile, px_nm, band_nm):
    out = _radial_spectrum(tile, px_nm, band_nm)
    if out is None:
        return np.nan, np.nan
    sums, edges, df = out
    sums = np.asarray(sums, dtype=float)
    if sums.size < 4 or not np.any(np.isfinite(sums)):
        return np.nan, np.nan
    bg = float(np.median(sums)) + 1e-30
    k = int(np.argmax(sums))
    lam = 1.0 / max((edges[k] + edges[k + 1]) / 2.0, 1e-12)
    return float(sums[k] / bg), float(lam)


def _prom_from_profile(tile, theta_deg, px_nm, band_nm):
    """Peak / median of the 1-D spectrum of the mean profile (ripple normal)."""
    prof = T._mean_profile(tile, theta_deg, margin=0.03)
    n = prof.size
    w = get_window("hann", n)
    P = np.abs(np.fft.rfft(prof * w)) ** 2
    f = np.fft.rfftfreq(n, d=px_nm)
    lo, hi = 1.0 / band_nm[1], 1.0 / band_nm[0]
    m = (f >= lo) & (f <= hi)
    if m.sum() < 3:
        return np.nan, np.nan
    seg = P[m]
    bg = float(np.median(seg)) + 1e-30
    k = int(np.argmax(seg))
    lam = 1.0 / max(f[m][k], 1e-12)
    return float(seg[k] / bg), float(lam)


def _orientation_sd(tile):
    coh, theta = T._structure_tensor(tile, tensor_sigma=4.0)
    return T._circ_sd_deg(theta.ravel(), (coh ** 2).ravel())


# --------------------------------------------------------------------------- #
# classification
# --------------------------------------------------------------------------- #
def _band3(value, t_green, t_yellow, higher_is_better=True):
    """Three-way classification with one hard threshold and one soft floor."""
    if value is None or not np.isfinite(value):
        return RED
    if higher_is_better:
        if value >= t_green:
            return GREEN
        return YELLOW if value >= t_yellow else RED
    if value <= t_green:
        return GREEN
    return YELLOW if value <= t_yellow else RED


def class_series(vals, t_green, t_yellow, higher_is_better=True):
    return np.array([_band3(v, t_green, t_yellow, higher_is_better) for v in vals], dtype=int)


def save_map(img, tiles, classes, tile_px, out_png, title):
    """Tile colour map over the (cropped) field."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    grid = T._rasterise_classes((dict(t, **{"class": c}) for t, c in zip(tiles, classes)
                                 if t["valid"]), img.shape, tile_px)
    fig, ax = plt.subplots(figsize=(4.6, 4.6))
    ax.imshow(img, cmap="gray")
    cmap = ListedColormap([CLASS_COLOR[RED], CLASS_COLOR[YELLOW], CLASS_COLOR[GREEN]])
    ax.imshow(np.ma.masked_less(grid, 0), cmap=cmap, vmin=-0.5, vmax=2.5,
              alpha=0.42, interpolation="nearest")
    ax.set_title(title, fontsize=9)
    ax.set_xticks([]); ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(out_png, dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------------- #
def collect(group_glob, allow_e=False):
    files = sorted(glob.glob(group_glob))
    out = [f for f in files
           if os.path.splitext(f)[1].lower() in (".bmp", ".tif", ".tiff", ".png", ".jpg")]
    if not allow_e:
        out = [f for f in out if "_e." not in os.path.basename(f).lower()]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="SEM benchmark: set LABTOOLBOX_SEM_ROOT or individual group directories (see docs/analysis-contracts.md).")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0, help="per group, for a quick test")
    ap.add_argument("--tile-um", type=float, default=2.0)
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    log = open(os.path.join(args.out, "run.log"), "a", encoding="utf-8")

    def say(msg):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        log.write(line + "\n"); log.flush()

    # ---- pass 1: compute per-tile metrics, keep everything in memory ----------
    records = []          # per tile
    images = []           # per image
    windows = {}          # (dataset, relative path) -> this field's valid tiles only
    for label, pattern, band, allow_e in GROUPS:
        files = collect(pattern, allow_e)
        if args.limit:
            files = files[:args.limit]
        say(f"{label}: {len(files)} images, band {band}")
        for i, path in enumerate(files, 1):
            t0 = time.time()
            try:
                r = T.analyse_image(path, band_nm=band, tile_um=args.tile_um)
            except Exception as exc:                            # noqa: BLE001
                say(f"  FAIL {os.path.basename(path)}: {exc}")
                continue
            px = r["pixel_nm"]
            coupon, field = dataset_identity(path, label)
            key = label, field
            if key in windows:
                raise ValueError(f"Duplicate SEM field: {key}")
            block = windows[key] = []
            raw = T._load_gray(path)
            img = T._crop_scalebar(raw)
            hp = img - gaussian_filter(img, T.HP_SIGMA_PX)
            tiles = r["_tiles"]
            tp = r["tile_px"]
            for t in tiles:
                if not t["valid"]:
                    continue
                tile = hp[t["y0"]:t["y0"] + tp, t["x0"]:t["x0"] + tp]
                if tile.shape != (tp, tp):
                    continue
                prom2d, lam2d = _prom_from_radial(tile, px, band)
                snr1d, lam1d = _prom_from_profile(tile, t["theta_deg"], px, band)
                sdth = _orientation_sd(tile)
                block.append(dict(
                    group=label, image=os.path.basename(path), field=field,
                    coupon=coupon, tile_px=tp,
                    y0=t["y0"], x0=t["x0"],
                    coherence=t["coherence"], ac_strength=t["ac_strength"],
                    period_nm=t["period_nm"], theta_deg=t["theta_deg"],
                    prom2d=prom2d, lam2d=lam2d, snr1d=snr1d, lam1d=lam1d, sdtheta=sdth,
                    class_S1=t["class"],
                ))
            if not block:
                raise ValueError(f"No valid windows for {key}")
            records.extend(block)
            # G2 is the mean of prominences, not the prominence of a mean PSD.
            prom2d_f, lam2d_f = _prom_from_radial(hp, px, band)
            scores = [rec["prom2d"] for rec in block if np.isfinite(rec["prom2d"])]
            gt = np.mean(scores) if scores else np.nan
            images.append(dict(group=label, image=os.path.basename(path), field=field,
                               coupon=coupon, tile_px=tp, n_tiles_total=len(tiles),
                               pixel_nm=px, period_nm=r["period_nm"], coherence=r["coherence"],
                               mode=r.get("mode", ""), n_tiles=len(block),
                               prom2d_field=prom2d_f, lam2d_field=lam2d_f,
                               psd_area_prom=gt,
                               ordered_frac_module=r.get("ordered_frac"),
                               disordered_frac_module=r.get("disordered_frac"),
                               bare_frac_module=r.get("bare_frac")))
            os.makedirs(os.path.join(args.out, "maps", label, "S1_semtexture"), exist_ok=True)
            map_png = os.path.join(args.out, "maps", label, "S1_semtexture",
                                   field.replace("/", "__").replace(".bmp", "") + ".png")
            save_map(img, tiles, [t["class"] for t in tiles], tp, map_png,
                     f"{label} | {field} | S1 semtexture")
            if i % 10 == 0 or i == len(files):
                say(f"  {i}/{len(files)} ({time.time() - t0:.2f}s last)")

    # ---- calibration: thresholds anchored on the reference group -------------
    ref = [r for r in records if r["group"] == GROUPS[0][0]]
    if not ref:
        raise SystemExit("no reference tiles")
    p = lambda key, q: float(np.nanpercentile([r[key] for r in ref], q))   # noqa: E731
    calib = {
        "reference_group": GROUPS[0][0],
        "tile_um": args.tile_um,
        "n_reference_tiles": len(ref),
        "rule": "prominence thresholds = 25th percentile of the reference tiles "
                "(i.e. 75 % of windows on the known-good batch pass)",
        "prom2d_green": p("prom2d", 25),
        "prom2d_floor": 1.0,
        "snr1d_green": p("snr1d", 25),
        "snr1d_floor": 1.0,
        "ac_green": p("ac_strength", 25),
        "ac_floor": 0.10,
        "coherence_green": 0.45,
        "coherence_floor": 0.15,
        "sdtheta_green_deg": 10.0,
        "sdtheta_yellow_deg": 25.0,
        "prom2d_percentiles_ref": {q: p("prom2d", q) for q in (5, 25, 50, 75, 95)},
        "snr1d_percentiles_ref": {q: p("snr1d", q) for q in (5, 25, 50, 75, 95)},
        "ac_percentiles_ref": {q: p("ac_strength", q) for q in (5, 25, 50, 75, 95)},
    }
    with open(os.path.join(args.out, "calibration.json"), "w", encoding="utf-8") as fh:
        json.dump(calib, fh, indent=2, ensure_ascii=False)
    say(f"calibrated: prom2d>={calib['prom2d_green']:.2f} snr1d>={calib['snr1d_green']:.2f} "
        f"ac>={calib['ac_green']:.3f} (25th pct of {len(ref)} reference tiles)")

    # ---- classify every tile with each method ------------------------------
    for r in records:
        r["class_S2"] = _band3(r["coherence"], calib["coherence_green"], calib["coherence_floor"])
        r["class_S3"] = _band3(r["prom2d"], calib["prom2d_green"], calib["prom2d_floor"])
        r["class_S4"] = _band3(r["snr1d"], calib["snr1d_green"], calib["snr1d_floor"])
        r["class_S5"] = _band3(r["ac_strength"], calib["ac_green"], calib["ac_floor"])
        r["class_S6"] = _band3(r["sdtheta"], calib["sdtheta_green_deg"],
                               calib["sdtheta_yellow_deg"], higher_is_better=False)
    for im in images:
        im["class_G1"] = _band3(im["prom2d_field"], calib["prom2d_green"], calib["prom2d_floor"])
        im["class_G2"] = _band3(im["psd_area_prom"], calib["prom2d_green"], calib["prom2d_floor"])

    # ---- write CSVs --------------------------------------------------------
    tcols = ["group", "field", "image", "coupon", "y0", "x0", "coherence", "ac_strength", "period_nm",
             "theta_deg", "prom2d", "lam2d", "snr1d", "lam1d", "sdtheta",
             "class_S1", "class_S2", "class_S3", "class_S4", "class_S5", "class_S6", "tile_px"]
    with open(os.path.join(args.out, "tiles_metrics.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=tcols, extrasaction="ignore")
        w.writeheader()
        for r in records:
            w.writerow(r)

    methods = ["S1", "S2", "S3", "S4", "S5", "S6"]
    icols = (["group", "field", "image", "coupon", "pixel_nm", "period_nm", "coherence", "n_tiles"]
             + [f"{m}_green" for m in methods] + [f"{m}_yellow" for m in methods]
             + [f"{m}_red" for m in methods] + ["G1_class", "G2_class", "prom2d_field",
                                               "psd_area_prom", "module_ordered_frac",
                                               "module_disordered_frac", "module_bare_frac",
                                               "tile_px", "n_tiles_total"])
    with open(os.path.join(args.out, "per_image.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=icols, extrasaction="ignore")
        w.writeheader()
        for im in images:
            row = dict(im)
            row["module_ordered_frac"] = im.get("ordered_frac_module")
            row["module_disordered_frac"] = im.get("disordered_frac_module")
            row["module_bare_frac"] = im.get("bare_frac_module")
            for m in methods:
                cls = np.array([r[f"class_{m}"] for r in windows[im["group"], im["field"]]])
                row[f"{m}_green"] = float(np.mean(cls == GREEN))
                row[f"{m}_yellow"] = float(np.mean(cls == YELLOW))
                row[f"{m}_red"] = float(np.mean(cls == RED))
            row["G1_class"] = im["class_G1"]
            row["G2_class"] = im["class_G2"]
            w.writerow(row)

    say(f"done: {len(images)} images, {len(records)} tiles -> {args.out}")
    log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
