# -*- coding: utf-8 -*-
"""Two aggregation orders for day zero and the specified late window."""
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.surface_series import read_surface_series  # noqa: E402
from labtoolbox.xdlvo import delta_g, interaction_energy  # noqa: E402
from scripts.protein_series import (IONIC_M as I_M, TEMPERATURE_K as T_K, LATE_DAYS,
                                    SURFACES as SURF_ORDER, daily_matrix, late_summary,
                                    mean_surface, se, series_parser, as_surface)  # noqa: E402
from scripts.proteins_environments import BACTERIA, PROTEINS, derjaguin_U  # noqa: E402

PROT_ORDER = list(PROTEINS)
FILMS = {f'{name} film': p['g'] for name, p in PROTEINS.items()}
COLORS = ["#1f4e79", "#85c1e9", "#e07b39", "#4c9f70"]


def main(argv=None):
    args = series_parser(__doc__).parse_args(argv)
    sfe = read_surface_series(args.series, required_days=(0, *LATE_DAYS), required_surfaces=SURF_ORDER)
    mat = daily_matrix(sfe, PROTEINS)
    sta = late_summary(sfe, PROTEINS, mat)
    OUT = args.output
    OUT.mkdir(parents=True, exist_ok=False)
    sta.to_csv(OUT / 'protein_stable_period.csv', index=False, encoding='utf-8-sig')

    def surf_se(surface, day):
        return as_surface(sfe[(sfe.surface == surface) & (sfe.day == day)].iloc[0])

    def stable_se(surface):
        return mean_surface(sfe[(sfe.surface == surface) & sfe.day.isin(LATE_DAYS)])

    # ---------- 2) 细菌 vs 裸面/条件膜（稳定期用平均表面能）
    rows = []
    for bname, model in BACTERIA.items():
        bt, R = model['g'], model['R']
        cases = [
            ("bare LIPSS fresh (day 0)", surf_se("LIPSS", 0)),
            ("bare LIPSS stable (days 49-73)", stable_se("LIPSS")),
            ("bare Control fresh (day 0)", surf_se("Control 316L", 0)),
            ("bare Control stable (days 49-73)", stable_se("Control 316L")),
        ] + [(k, se(v)) for k, v in FILMS.items()]
        for label, sub in cases:
            dg = delta_g(sub, se(bt), I_M, T_K, zeta_m=-25.0, zeta_f=-20.0)
            u, kt = derjaguin_U(dg, R, T_K)
            rows.append([bname, label, float(dg['ADH']), u / kt])
    bs = pd.DataFrame(rows, columns=["bacterium", "substrate", "dG_ADH", "contact_noEL_kT"])
    bs.round(3).to_csv(os.path.join(OUT, "bacteria_on_films_stable.csv"), index=False, encoding="utf-8-sig")
    print(bs.round(1).to_string(index=False))

    # ---------- 3) fig1：新鲜 vs 稳定期均值±SD
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), sharey=True)
    x = np.arange(len(SURF_ORDER))
    w = 0.2
    for ax, mode in zip(axes, ("fresh", "stable")):
        for i, prot in enumerate(PROT_ORDER):
            if mode == "fresh":
                vals = [float(mat[(mat.surface == s) & (mat.protein == prot) & (mat.day == 0)].dG_ADH.iloc[0])
                        for s in SURF_ORDER]
                errs = None
                title = "Fresh (day 0)"
            else:
                vals = [float(sta[(sta.surface == s) & (sta.protein == prot)].dG_ADH_mean.iloc[0])
                        for s in SURF_ORDER]
                errs = [float(sta[(sta.surface == s) & (sta.protein == prot)].dG_ADH_std.iloc[0])
                        for s in SURF_ORDER]
                title = "Late window: mean ± SD of four daily estimates"
            ax.bar(x + (i - 1.5) * w, vals, w, color=COLORS[i], label=prot,
                   yerr=errs, capsize=2.5, error_kw=dict(lw=0.8, ecolor="#555555"))
        ax.axhline(0, color="k", lw=0.8)
        ax.set_xticks(x)
        ax.set_xticklabels(SURF_ORDER)
        ax.set_title(title, fontsize=10)
        ax.set_ylabel("LW + AB (mJ/m²)")
        ax.grid(axis="y", alpha=0.25)
    axes[0].legend(fontsize=8, frameon=False)
    fig.suptitle("Protein adhesion free energy on 515 nm laser-textured 316L — conditional model (37 °C, 0.15 M)",
                 fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(os.path.join(OUT, "fig1_dGADH_matrix.png"), dpi=300)
    plt.close(fig)
    print("fig1 written")

    # ---------- 4) fig3：U(h) —— 左=day 0，右=稳定期（平均表面能）
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), sharey=True)
    for ax, (label, mse) in zip(axes, [("day 0  (fresh)", surf_se("LIPSS", 0)),
                                       ("late window (mean inputs)", stable_se("LIPSS"))]):
        for i, prot in enumerate(PROT_ORDER):
            param = PROTEINS[prot]
            g, R, z = param['g'], param['R'], param['z']
            dg = delta_g(mse, se(g), I_M, T_K, zeta_m=-25.0, zeta_f=z)
            prof = interaction_energy(mse, se(g), dg, R, I_M, T_K, zeta_m=-25.0, zeta_f=z)
            ax.plot(np.asarray(prof["h"], dtype=float), np.asarray(prof["TOT"], dtype=float),
                    "-", lw=1.6, color=COLORS[i], label=prot)
        ax.axhline(0, color="k", lw=0.8)
        ax.set_xscale("log")
        ax.set_xlim(0.1, 30)
        ax.set_xlabel("Separation distance  h (nm, log scale)")
        ax.set_title(f"LIPSS — {label}", fontsize=10)
        ax.grid(alpha=0.25, which="both")
    axes[0].set_ylabel("Interaction energy  U(h)  (kT)")
    axes[0].legend(fontsize=8, frameon=False)
    fig.suptitle("U(h) profiles on LIPSS in conditional model (37 °C, 0.15 M)", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(os.path.join(OUT, "fig3_uh_profiles.png"), dpi=300)
    plt.close(fig)
    print("fig3 written")


if __name__ == '__main__':
    main()
