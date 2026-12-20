# -*- coding: utf-8 -*-
"""Conditional model profiles on dated proxy surfaces, not measured adsorption.

The daily matrix uses every documented observation. The two example plots
compare day zero and day 58; the late-window summary is a separate calculation.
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
from labtoolbox.xdlvo import delta_g, interaction_energy  # noqa: E402
from labtoolbox.xdlvo.sei import sei_sphere_on_flat, sei_sphere_on_surface  # noqa: E402
from scripts.protein_series import (SURFACES, IONIC_M as I_M, TEMPERATURE_K as T_BODY,
                                    daily_matrix, series_parser, se)  # noqa: E402

LOG = io.StringIO()


def log(msg):
    print(msg, flush=True)
    LOG.write(str(msg) + "\n")


NM = 1e-9
H0 = 0.158 * NM
LAM = 0.6 * NM
PROTEINS = {
    "Albumin (BSA A)":  dict(g=(40.60, 1.16, 20.03),  R=3.5, z=-13.0,
                             src="PMC4286104 Table I"),
    "Albumin (BSA B)":  dict(g=(43.22, 1.065, 47.68), R=3.5, z=-13.0,
                             src="Exploratory parameter set B; source not established"),
    "Fibrinogen (human)": dict(g=(37.6, 0.1, 38.0),   R=5.0, z=-20.0,
                               src="van Oss, Surface properties of fibrinogen and fibrin, Table II"),
    "Fibronectin (human)": dict(g=(29.5, 3.9, 52.1),  R=5.0, z=-15.0,
                                src="Exploratory fibronectin parameters"),
}

# 体液组成 (用于报告; 浓度单位 g/L)
ENVIRONMENTS = {
    "Blood plasma": dict(albumin=40.0, fibrinogen=3.0, igg=12.0, fibronectin=0.3, ha=0.0,
                         note="总蛋白 60–80 g/L; 白蛋白约占一半"),
    "Interstitial fluid": dict(albumin=29.0, fibrinogen=0.5, igg=6.0, fibronectin=0.1, ha=0.0,
                               note="前臂皮下 wick 法白蛋白 29 g/L; 随组织差异大"),
    "Synovial fluid (joint)": dict(albumin=11.0, fibrinogen=0.0, igg=7.0, fibronectin=0.05, ha=3.0,
                                   note="滑液几乎不含纤维蛋白原(不凝); HA ≈3 g/L"),
}

BACTERIA = {
    "S. aureus 12600": dict(g=(31.56, 0.43, 68.32), R=450.0, src="M&D SI Table S3"),
    "E. coli F1693":   dict(g=(35.60, 0.14, 67.68), R=450.0, src="同上"),
}


def derjaguin_U(dG, R_nm, T_K):
    """显式 SI 单位 Derjaguin 球-平面接触能量 (J) —— 与既往交付同口径."""
    R = R_nm * NM
    u_lw = 2 * np.pi * R * dG["LW"] * 1e-3 * (H0 ** 2) / H0
    u_ab = 2 * np.pi * R * LAM * dG["AB"] * 1e-3 * np.exp(0.0)
    return u_lw + u_ab, 1.380649e-23 * T_K


def main(argv=None):
    args = series_parser(__doc__).parse_args(argv)
    surf = read_surface_series(args.series, required_days=(0, 58), required_surfaces=SURFACES)
    OUT = args.output
    OUT.mkdir(parents=True, exist_ok=False)
    LOG.seek(0)
    LOG.truncate(0)
    surfaces = {}
    for s in surf["surface"].unique():
        sub = surf[surf["surface"] == s]
        surfaces[s] = {int(r["day"]): se((r["gamma_LW"], r["gamma_plus"], r["gamma_minus"]))
                       for _, r in sub.iterrows()}
    log('=== Dated worksheet proxies (conditional model inputs) ===')
    for s, d in surfaces.items():
        log(f"  {s:>14}: days {sorted(d)[:6]}...{sorted(d)[-3:]} (共 {len(d)})")

    m = daily_matrix(surf, PROTEINS)
    # Check the dimensional conversion independently at contact. Do not use
    # this signed quantity as a maximum or transfer SEI factors between dates.
    for name, p in PROTEINS.items():
        dg = delta_g(surfaces['LIPSS'][0], se(p['g']), I_M, T_BODY)
        u, kt = derjaguin_U(dg, p['R'], T_BODY)
        flat = sei_sphere_on_flat(p['R'], I_M=I_M, dG=dg, T_K=T_BODY, n=600)
        check = m[(m.surface == 'LIPSS') & (m.day == 0) & (m.protein == name)].iloc[0]
        if not np.isclose(u / kt, check.contact_noEL_kT, atol=1e-10, rtol=1e-12):
            raise ArithmeticError('Inconsistent contact-energy conversion')
        log(f'{name}: LW + AB at contact {u / kt:.4g} kT; flat SEI {flat / kt:.4g} kT')
    m.to_csv(OUT / 'protein_surface_matrix.csv', index=False, encoding='utf-8-sig')

    # ---------------- 条件膜 → 细菌 ----------------
    log("\n=== 条件膜对细菌黏附的影响 (37 °C, 0.15 M) ===")
    films = {"bare LIPSS fresh (day 0)": ("surface", "LIPSS", 0),
             "bare LIPSS aged (day 58)": ("surface", "LIPSS", 58),
             "bare Control fresh (day 0)": ("surface", "Control 316L", 0),
             "bare Control aged (day 58)": ("surface", "Control 316L", 58)}
    for pname in ("Albumin (BSA A)", "Albumin (BSA B)", "Fibrinogen (human)", "Fibronectin (human)"):
        films[f"{pname} film"] = ("film", pname, None)
    brows = []
    for bname, b in BACTERIA.items():
        for fname, (kind, key, day) in films.items():
            sub = surfaces[key][day] if kind == "surface" else se(PROTEINS[key]["g"])
            dgc = delta_g(sub, se(b["g"]), I_M, T_BODY, zeta_m=-25.0, zeta_f=-20.0)
            u, kt = derjaguin_U(dgc, b["R"], T_BODY)
            brows.append(dict(bacterium=bname, substrate=fname, dG_ADH=dgc['ADH'],
                              contact_noEL_kT=u / kt))
    bdf = pd.DataFrame(brows)
    bdf.to_csv(os.path.join(OUT, "bacteria_on_films.csv"), index=False, encoding="utf-8-sig")
    for bname in BACTERIA:
        log(f"  -- {bname} --")
        for _, r in bdf[bdf.bacterium == bname].iterrows():
            log(f"    {r['substrate']}: LW + AB {r['dG_ADH']:+.2f} mJ/m², "
                f"contact {r['contact_noEL_kT']:.1f} kT")

    # ---------------- 蛋白级 SEI 几何因子 (R=5 nm 补点) ----------------
    log("\n=== 蛋白级几何因子: R=5 nm 在曲率上 (LIPSS fresh 化学) ===")
    dg_fg = delta_g(surfaces["LIPSS"][0], se(PROTEINS["Fibrinogen (human)"]["g"]), I_M, T_BODY,
                    zeta_m=-25.0, zeta_f=-20.0)
    geom = []
    for rc in (8.0, 12.0, 20.0, 47.0, 100.0, 200.0):
        for concave, tag in ((True, "concave"), (False, "convex")):
            ax = np.linspace(-5.0, 5.0, 300)
            X, Y = np.meshgrid(ax, ax)
            r_eff = max(rc, 5.0 + 1e-6)
            zc = r_eff - np.sqrt(np.clip(r_eff ** 2 - X ** 2, 0.0, None))
            z = zc if concave else -zc
            flat = sei_sphere_on_flat(5.0, I_M=I_M, dG=dg_fg, T_K=T_BODY, n=300)
            if not np.isfinite(flat) or flat == 0:
                raise ValueError('Undefined geometric factor: invalid flat reference')
            f = sei_sphere_on_surface(5.0, z, I_M=I_M, dG=dg_fg, T_K=T_BODY, n=300) / flat
            geom.append(dict(R_nm=5.0, Rc_nm=rc, branch=tag, factor=round(float(f), 5)))
    gdf = pd.DataFrame(geom)
    gdf.to_csv(os.path.join(OUT, "sei_protein_scale_R5.csv"), index=False, encoding="utf-8-sig")
    for _, r in gdf.iterrows():
        log(f"  Rc={r['Rc_nm']:7.1f} nm {r['branch']:>8}: factor = {r['factor']:.5f}")

    # ---------------- 体液组成表 ----------------
    env = pd.DataFrame([dict(environment=k, **v) for k, v in ENVIRONMENTS.items()])
    env.to_csv(os.path.join(OUT, "environments_composition.csv"), index=False, encoding="utf-8-sig")

    # ---------------- 图 ----------------
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 10.5, "figure.dpi": 200})

    # fig1: two example dates, not an average across the late window
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), sharey=True)
    sorder = ["LIPSS", "Nanopillar", "Control 316L"]
    porder = list(PROTEINS)
    colors = ["#4C72B0", "#9ecae1", "#DD8452", "#55A868"]
    for ax, day in zip(axes, (0, 58)):
        x = np.arange(len(sorder))
        w = 0.2
        for i, pname in enumerate(porder):
            vals = []
            for sname in sorder:
                r = m[(m.surface == sname) & (m.day == day) & (m.protein == pname)]
                vals.append(float(r.iloc[0]["dG_ADH"]) if len(r) else np.nan)
            ax.bar(x + (i - 1.5) * w, vals, w, label=pname if day == 0 else None, color=colors[i],
                   edgecolor="k", linewidth=0.4)
        ax.axhline(0, color="k", lw=0.8)
        ax.set_xticks(x)
        ax.set_xticklabels(sorder, fontsize=8.5)
        ax.set_title(f"Surface age: day {day}" + ("  (fresh)" if day == 0 else "  (aged)"))
        ax.set_ylabel("ΔG_ADH  (mJ m$^{-2}$)")
        ax.grid(axis="y", alpha=0.25)
    axes[0].legend(fontsize=8, frameon=False, ncol=2)
    fig.suptitle("Protein adhesion free energy on 515 nm laser-textured 316L — body-fluid conditions "
                 "(37 °C, 0.15 M)", fontsize=11, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(os.path.join(OUT, "fig1_dGADH_matrix.png"), bbox_inches="tight")
    plt.close(fig)

    # fig2: 势垒 vs 时效
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.2), sharey=True)
    for ax, sname in zip(axes, ("LIPSS", "Control 316L")):
        for i, pname in enumerate(porder):
            sub = m[(m.surface == sname) & (m.protein == pname)].sort_values("day")
            ax.scatter(sub['day'], sub['barrier_kT'].astype(float), s=12, color=colors[i], label=pname)
        ax.set_xlabel("Surface age (days after laser treatment)")
        ax.set_title(sname)
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("Energy barrier  (kT)")
    axes[0].legend(fontsize=8, frameon=False)
    fig.suptitle('Profile maxima above 0.5 kT only (37 °C, 0.15 M); missing peaks are not zeros',
                 fontsize=11, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(os.path.join(OUT, "fig2_barrier_vs_age.png"), bbox_inches="tight")
    plt.close(fig)

    # fig3: U(h) 曲线 (LIPSS fresh vs aged, 三蛋白)
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), sharey=True)
    for ax, day in zip(axes, (0, 58)):
        for i, pname in enumerate(porder):
            p = PROTEINS[pname]
            dgc = delta_g(surfaces["LIPSS"][day], se(p["g"]), I_M, T_BODY, zeta_m=-25.0, zeta_f=p["z"])
            prof = interaction_energy(surfaces["LIPSS"][day], se(p["g"]), dgc, p["R"], I_M, T_BODY,
                                      zeta_m=-25.0, zeta_f=p["z"])
            h_arr = np.asarray(prof["h"], dtype=float)
            tot = np.asarray(prof["TOT"], dtype=float)
            ax.plot(h_arr, tot, "-", lw=1.6, color=colors[i], label=pname)
            if day == 0 and pname == "Albumin (BSA A)":
                log(f"  [fig3 sanity] day0 BSA-A: max U = {tot.max():.1f} kT @ h = {h_arr[int(tot.argmax())]:.3f} nm")
            if day == 58 and pname == "Albumin (BSA A)":
                log(f"  [fig3 sanity] day58 BSA-A: min U = {tot.min():.1f} kT @ h = {h_arr[int(tot.argmin())]:.3f} nm")
        ax.axhline(0, color="k", lw=0.8)
        ax.set_xscale("log")
        ax.set_xlim(0.1, 30)
        ax.set_xlabel("Separation distance  h (nm, log scale)")
        ax.set_title(f"LIPSS, day {day}" + ("  (fresh)" if day == 0 else "  (aged)"))
        ax.grid(alpha=0.25, which="both")
    axes[0].set_ylabel("Interaction energy  U(h)  (kT)")
    axes[0].legend(fontsize=8, frameon=False)
    fig.suptitle("U(h) profiles on LIPSS in body-fluid conditions (37 °C, 0.15 M)", fontsize=11,
                 fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(os.path.join(OUT, "fig3_uh_profiles.png"), bbox_inches="tight")
    plt.close(fig)

    # fig4: 细菌 vs 条件膜
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    subs = list(dict.fromkeys(bdf["substrate"]))
    x = np.arange(len(subs))
    w = 0.38
    for i, bname in enumerate(BACTERIA):
        vals = [float(bdf[(bdf.bacterium == bname) & (bdf.substrate == s)].iloc[0]["dG_ADH"])
                for s in subs]
        ax.bar(x + (i - 0.5) * w, vals, w, label=bname, color=["#4C72B0", "#DD8452"][i],
               edgecolor="k", linewidth=0.4)
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(subs, rotation=18, ha="right", fontsize=8)
    ax.set_ylabel("ΔG_ADH  (mJ m$^{-2}$)")
    ax.legend(fontsize=9, frameon=False)
    ax.grid(axis="y", alpha=0.25)
    ax.set_title("Bacterial adhesion energy onto bare surfaces vs protein conditioning films", fontsize=11,
                 fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig4_bacteria_on_films.png"), bbox_inches="tight")
    plt.close(fig)

    log('All tabulated area energies are in mJ/m²; sphere energies are in kT.')
    log(f"  输出目录: {OUT}")
    with io.open(os.path.join(OUT, "selfcheck_and_log.txt"), "w", encoding="utf-8") as f:
        f.write(LOG.getvalue())
    print("\nDONE", OUT)


if __name__ == "__main__":
    main()
