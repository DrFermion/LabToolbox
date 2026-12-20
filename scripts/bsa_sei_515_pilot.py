# -*- coding: utf-8 -*-
"""Curvature sensitivity for three calibrated ZSensor Retrace fields.

The same conditional day-zero ripple proxy is used for the curvature
lookup applied to all fields. This is not a measured adsorption contrast.
"""
from pathlib import Path
import io
import os
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.surface_series import read_surface_series  # noqa: E402
from scripts.protein_series import SURFACES, series_parser, as_surface  # noqa: E402
from labtoolbox.xdlvo.xdlvo import delta_g, SurfaceEnergy                  # noqa: E402
from labtoolbox.xdlvo.sei import sei_sphere_on_flat, sei_sphere_on_surface  # noqa: E402
from labtoolbox.surfmetrics.surfmetrics import (load_heightmap, plane_subtract,  # noqa: E402
                                                despike_z)

LOG = io.StringIO()


def log(msg):
    print(msg, flush=True)
    LOG.write(str(msg) + "\n")


KT = 1.380649e-23 * 298.15
NM = 1e-9
H0 = 0.158 * NM
LAM = 0.6 * NM
I_M = 0.15

# ---- BSA (PMC4286104) ----
BSA = SurfaceEnergy(40.6, 1.16, 20.03, 2 * np.sqrt(1.16 * 20.03), 40.6 + 2 * np.sqrt(1.16 * 20.03))
R_BSA = 3.5
# ---- S. aureus ATCC 12600 (SI Table S3) — 用于 R=450 自检 ----
SA = SurfaceEnergy(31.56, 0.43, 68.32, 2 * np.sqrt(0.43 * 68.32), 31.56 + 2 * np.sqrt(0.43 * 68.32))
R_SA = 450.0


def derjaguin_U(dG, R_nm, h_nm=None):
    """显式 SI 单位 Derjaguin 球-平面 (h_nm=None → 接触位置 h0). 返回 J."""
    h = H0 if h_nm is None else h_nm * NM
    R = R_nm * NM
    u_lw = 2 * np.pi * R * dG["LW"] * 1e-3 * (H0 ** 2) / h
    u_ab = 2 * np.pi * R * LAM * dG["AB"] * 1e-3 * np.exp((H0 - h) / LAM)
    return u_lw + u_ab


def sei_cyl_factor(Rc_nm, R_nm, dG, concave=True, n=400):
    """圆柱谷(concave)/脊(convex) 曲率半径 Rc 上的因子 = U_sei/U_flat. 场构建在球网格分辨率上."""
    ax = np.linspace(-R_nm, R_nm, n)
    X, Y = np.meshgrid(ax, ax)
    x = X.copy()
    rc = Rc_nm if Rc_nm > R_nm + 1e-6 else R_nm + 1e-6
    zc = rc - np.sqrt(np.clip(rc ** 2 - x ** 2, 0.0, None))
    z = zc if concave else -zc
    u_curved = sei_sphere_on_surface(R_nm, z, I_M=I_M, dG=dG, n=n)
    u_flat = sei_sphere_on_flat(R_nm, I_M=I_M, dG=dG, n=n)
    if not np.isfinite(u_flat) or u_flat == 0:
        raise ValueError('Undefined curvature ratio: invalid flat reference')
    return u_curved / u_flat


def field_histogram(deviation, limit, bins=140):
    """Pool an entire field, not one series per image column."""
    values = np.asarray(deviation, dtype=float).ravel()
    if not values.size or not np.isfinite(limit) or limit <= 0:
        raise ValueError('Invalid histogram range or empty field')
    counts, edges = np.histogram(values, bins=bins, range=(-limit, limit))
    if counts.sum() != values.size:
        raise ValueError('Non-finite deviation or a value outside the histogram range')
    return counts, edges


def main(argv=None):
    parser = series_parser(__doc__)
    for key in ('lipss', 'pillars', 'control'):
        parser.add_argument('--' + key, required=True, type=Path, help='Calibrated multichannel IBW')
    args = parser.parse_args(argv)
    surf = read_surface_series(args.series, required_days=(0,), required_surfaces=SURFACES)
    maps = {'LIPSS': args.lipss, 'Nanopillar': args.pillars, 'Control': args.control}
    if len({p.resolve() for p in maps.values()}) != len(maps):
        parser.error('Each surface requires a separate IBW field')
    fields = {}
    for name, path in maps.items():
        if path.suffix.lower() != '.ibw':
            parser.error('Expected a calibrated ZSensor Retrace IBW field')
        z, px, py = load_heightmap(str(path), 'zsr')
        if (not all(p is not None and np.isfinite(p) and p > 0 for p in (px, py))
                or not np.isfinite(z).all() or min(z.shape) < 3 or z.shape[0] != z.shape[1]):
            raise ValueError('Expected a finite square IBW with a positive ScanSize')
        fields[name] = z, px, py
    OUT = args.output
    OUT.mkdir(parents=True, exist_ok=False)
    LOG.seek(0)
    LOG.truncate(0)
    fresh = {r.surface: as_surface(r) for _, r in surf[surf.day == 0].iterrows()}
    log("=== 表面能 (day 0) ===")
    for k, v in fresh.items():
        log(f"  {k}: {v}")

    # A fixed historical contact value is not a calibration target for new inputs.
    log('The flat-surface checks use LW + AB only; compare signed contact energies.')
    # ---------- 自检 c: SEI(平面) vs Derjaguin ----------
    log("\n=== 自检 c: SEI(平面) vs 解析 Derjaguin ===")
    dg_sa = delta_g(fresh["LIPSS"], SA, I_M)
    u_derj_450 = derjaguin_U(dg_sa, R_SA)
    u_sei_450 = sei_sphere_on_flat(R_SA, I_M=I_M, dG=dg_sa, n=1400)
    log(f"  R=450 nm: SEI {u_sei_450:.4e} J vs Derjaguin {u_derj_450:.4e} J → 差 "
        f"{(u_sei_450 - u_derj_450) / u_derj_450 * 100:+.2f}%  (文献复现口径: ±0.1% 量级)")
    dg_bsa_l = delta_g(fresh["LIPSS"], BSA, I_M)
    u_derj_35 = derjaguin_U(dg_bsa_l, R_BSA)
    u_sei_35 = sei_sphere_on_flat(R_BSA, I_M=I_M, dG=dg_bsa_l, n=400)
    log(f"  R=3.5 nm: SEI {u_sei_35:.4e} J vs Derjaguin {u_derj_35:.4e} J → 差 "
        f"{(u_sei_35 - u_derj_35) / u_derj_35 * 100:+.2f}%  (O(λ/R) 修正, 如实报告)")

    # ---------- 自检 d: 网格收敛 ----------
    log("\n=== 自检 d: 网格收敛 (R=3.5, 平面) ===")
    for n in (200, 400, 800):
        u = sei_sphere_on_flat(R_BSA, I_M=I_M, dG=dg_bsa_l, n=n)
        log(f"  n={n}: U = {u:.6e} J")

    # ---------- 自检 e: 因子对化学的敏感性 (Rc=100) ----------
    log("\n=== 自检 e: 几何因子对化学的敏感性 (Rc=100 nm, 谷) ===")
    for name in ("LIPSS", "Control 316L"):
        f = sei_cyl_factor(100.0, R_BSA, delta_g(fresh[name], BSA, I_M), concave=True, n=300)
        log(f"  {name:>12}: factor = {f:.5f}")

    # ---------- 曲率曲线 ----------
    log("\n=== 曲率曲线 (BSA, LIPSS fresh 化学) ===")
    Rcs = np.geomspace(6, 2000, 36)
    curve = []
    for rc in Rcs:
        for concave, tag in ((True, "concave"), (False, "convex")):
            f = sei_cyl_factor(rc, R_BSA, dg_bsa_l, concave=concave, n=400)
            curve.append({"Rc_nm": rc, "branch": tag, "factor": f})
    cdf = pd.DataFrame(curve)
    cdf.to_csv(os.path.join(OUT, "bsa_sei_curvature_curve.csv"), index=False, encoding="utf-8-sig")
    for _, r in cdf.iterrows():
        log(f"  Rc={r['Rc_nm']:7.1f} nm {r['branch']:>8}: factor = {r['factor']:.5f}")
    fp_conc = cdf[cdf.branch == "concave"].set_index("Rc_nm")["factor"]
    fp_conv = cdf[cdf.branch == "convex"].set_index("Rc_nm")["factor"]

    # ---------- 真实 AFM 场 ----------
    log("\n=== 真实 AFM 场 (ZSR, 平面扣除+去尖峰) ===")
    field_stats = []
    fig_maps = []
    factor_arrays = {}
    for name, path in maps.items():
        z, px, py = fields[name]
        z, _n_spk = despike_z(plane_subtract(z))
        # 主曲率 (Hessian 特征值, 取 |特征值| 最大者)
        zy, zx = np.gradient(z, py, px)
        zyy, _ = np.gradient(zy, py, px)
        zxy, zxx = np.gradient(zx, py, px)
        centre = (zxx + zyy) / 2
        offset = np.hypot((zxx - zyy) / 2, zxy)
        k1, k2 = centre + offset, centre - offset
        kappa = np.where(np.abs(k1) >= np.abs(k2), k1, k2)
        Rc_px = 1.0 / np.maximum(np.abs(kappa), 1e-7)
        # 因子插值 (签: kappa>0 = 谷/concave)
        f_conc = np.interp(np.log(Rc_px.ravel()), np.log(Rcs), fp_conc.values,
                           left=fp_conc.values[0], right=1.0)
        f_conv = np.interp(np.log(Rc_px.ravel()), np.log(Rcs), fp_conv.values,
                           left=fp_conv.values[0], right=1.0)
        factor = np.where(kappa.ravel() > 0, f_conc, f_conv).reshape(z.shape)
        dev_pct = (factor - 1.0) * 100
        factor_arrays[name] = factor
        st = {
            "surface": name, "file": os.path.basename(path), "shape": str(z.shape),
            "px_nm": round(px, 2), "Rc_median_nm": round(float(np.median(Rc_px)), 1),
            "Rc_p01_nm": round(float(np.percentile(Rc_px, 1)), 1),
            "Rc_min_nm": round(float(Rc_px.min()), 1),
            "factor_median": round(float(np.median(factor)), 5),
            "factor_mean": round(float(np.mean(factor)), 5),
            "factor_p01": round(float(np.percentile(factor, 1)), 5),
            "factor_p99": round(float(np.percentile(factor, 99)), 5),
            "pct_absdev_gt2": round(float((np.abs(dev_pct) > 2).mean() * 100), 2),
            "pct_absdev_gt5": round(float((np.abs(dev_pct) > 5).mean() * 100), 2),
            "dev_p01_pct": round(float(np.percentile(dev_pct, 1)), 3),
            "dev_p99_pct": round(float(np.percentile(dev_pct, 99)), 3),
            "dev_mean_pct": round(float(np.mean(dev_pct)), 4),
        }
        field_stats.append(st)
        log(f"  {name}: 已解析 Rc 中位 {st['Rc_median_nm']} nm / 最尖 {st['Rc_min_nm']} nm → "
            f"factor 中位 {st['factor_median']:.5f}, [P1,P99] = [{st['factor_p01']:.4f}, {st['factor_p99']:.4f}], "
            f"|dev|>5% 像素 {st['pct_absdev_gt5']}%")
        if name in ("LIPSS", "Nanopillar"):
            fig_maps.append((name, z, factor))
    fs = pd.DataFrame(field_stats)
    fs.to_csv(os.path.join(OUT, "bsa_sei_field_stats.csv"), index=False, encoding="utf-8-sig")

    # ---------- 图 ----------
    fig, ax = plt.subplots(figsize=(7.2, 4.8))
    ax.semilogx(fp_conc.index, (fp_conc.values - 1) * 100, "-o", ms=3.5, color="#4C72B0", label="in groove (concave)")
    ax.semilogx(fp_conv.index, (fp_conv.values - 1) * 100, "-s", ms=3.5, color="#DD8452", label="on ridge (convex)")
    ax.axvspan(fs.loc[0, "Rc_p01_nm"], fs.loc[0, "Rc_median_nm"], color="#4C72B0", alpha=0.09)
    ax.axvline(fs.loc[0, "Rc_min_nm"], color="#4C72B0", ls=":", lw=1)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xlabel("Local feature curvature radius  Rc (nm)")
    ax.set_ylabel('Curved / flat energy minus one (%)')
    ax.set_title('Curvature model for BSA (R = 3.5 nm)\n'
                 'Shading: first percentile to median radius in the ripple field', fontsize=10.5)
    ax.legend(frameon=False)
    ax.tick_params(direction="in")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig1_bsa_factor_vs_curvature.png"), dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 直方图 (统一 x/y 范围便于横比; log y 保留主体可见)
    devs_ = {k: (factor_arrays[k] - 1) * 100 for k in factor_arrays}
    g = float(np.ceil(max(np.abs(dev).max() for dev in devs_.values())) + 1.0)
    hist = {k: field_histogram(dev, g) for k, dev in devs_.items()}
    hist_max = max(counts.max() for counts, _ in hist.values())
    bins = []
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.5))
    for ax, name in zip(axes, ("LIPSS", "Nanopillar", "Control")):
        dev = devs_[name]
        counts, edges = hist[name]
        bins.extend((name, left, right, count)
                    for left, right, count in zip(edges[:-1], edges[1:], counts))
        ax.stairs(counts, edges, fill=True, color={
            'LIPSS': '#4C72B0', 'Nanopillar': '#DD8452', 'Control': '#7F7F7F'}[name])
        ax.axvline(0, color="k", lw=0.8)
        ax.set_yscale("log")
        ax.set_xlim(-g, g)
        ax.set_ylim(0.7, hist_max * 1.8)
        ax.set_title(f"{name}   [P1, P99] = [{np.percentile(dev, 1):+.2f}%, {np.percentile(dev, 99):+.2f}%]",
                     fontsize=10)
        ax.set_xlabel("factor − 1  (%)")
        ax.tick_params(direction="in")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    pd.DataFrame(bins, columns=['surface', 'left_pct', 'right_pct', 'pixels']).to_csv(
        OUT / 'bsa_factor_histogram.csv', index=False, encoding='utf-8-sig')
    axes[0].set_ylabel('Pixels per bin (log scale)')
    fig.suptitle("BSA curvature model on ZSR fields — common bins across whole fields",
                 fontsize=11, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(os.path.join(OUT, "fig2_bsa_field_factor_hist.png"), dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 场图 (LIPSS + NP: 高度图 + 因子图)
    for name, z, factor in fig_maps:
        fig, axs = plt.subplots(1, 2, figsize=(9.8, 4.4))
        im0 = axs[0].imshow(z, cmap="turbo", origin="lower")
        axs[0].set_title(f"{name} — height (nm)", fontsize=10)
        plt.colorbar(im0, ax=axs[0], shrink=0.85)
        v = max(2.0, float(np.nanpercentile(np.abs((factor - 1) * 100), 99)))
        im1 = axs[1].imshow((factor - 1) * 100, cmap="RdBu_r", origin="lower", vmin=-v, vmax=v)
        axs[1].set_title(f"{name} — BSA geometric factor − 1 (%)", fontsize=10)
        plt.colorbar(im1, ax=axs[1], shrink=0.85)
        for a in axs:
            a.set_xticks([])
            a.set_yticks([])
        fig.tight_layout()
        fig.savefig(os.path.join(OUT, f"fig3_map_{name}.png"), dpi=200, bbox_inches="tight")
        plt.close(fig)

    log(f"  输出目录: {OUT}")

    with io.open(os.path.join(OUT, "bsa_sei_selfcheck.txt"), "w", encoding="utf-8") as f:
        f.write(LOG.getvalue())
    print("\nDONE", OUT)


if __name__ == "__main__":
    main()
