# -*- coding: utf-8 -*-
"""
bsa_sample_level_weighting.py — BSA 蛋白吸附预测: 三个区间面积加权 → "整片"数值 (任务①)

输入: --series 带测量日期和来源行的条件表面能序列；--output 指向新目录
     + BSA 参数 (PMC4286104) → van Oss ΔG_ADH + Derjaguin 接触能量 (kT/蛋白)
输出: 逐区间 × 逐天 CSV; 面积加权 (默认等面积三分, 另给两组敏感性情景) 汇总 CSV + 图.
⚠️ 面积分数为假设值 (等分), 拿到真实分区尺寸后一改即重算.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from labtoolbox.xdlvo.xdlvo import delta_g, SurfaceEnergy              # noqa: E402
from scripts.surface_series import read_surface_series  # noqa: E402

KT = 1.380649e-23 * 298.15
NM = 1e-9
H0 = 0.158 * NM
LAM = 0.6 * NM

BSA = SurfaceEnergy(40.6, 1.16, 20.03, 2 * np.sqrt(1.16 * 20.03), 40.6 + 2 * np.sqrt(1.16 * 20.03))
R_BSA = 3.5

SCENARIOS = {
    "equal thirds": {"Control 316L": 1 / 3, "LIPSS": 1 / 3, "Nanopillar": 1 / 3},
    "control-heavy": {"Control 316L": 0.50, "LIPSS": 0.25, "Nanopillar": 0.25},
    "treated-heavy": {"Control 316L": 0.20, "LIPSS": 0.40, "Nanopillar": 0.40},
}


def u_contact_kT(dG):
    R = R_BSA * NM
    u = (2 * np.pi * R * dG["LW"] * 1e-3 * H0 + 2 * np.pi * R * LAM * dG["AB"] * 1e-3)
    return u / KT


def calculate(surf):
    """Compute regional energies, keeping incomplete dates out of weighted means."""
    rows = []
    for _, r in surf.iterrows():
        se = SurfaceEnergy(r["gamma_LW"], r["gamma_plus"], r["gamma_minus"],
                           2 * np.sqrt(r["gamma_plus"] * r["gamma_minus"]),
                           r["gamma_LW"] + 2 * np.sqrt(r["gamma_plus"] * r["gamma_minus"]))
        dg = delta_g(se, BSA, 0.15)
        rows.append({"surface": r["surface"], "day": r["day"],
                     "source_sheet": r["source_sheet"], "rows": r["rows"],
                     "negative_root": r["negative_root"],
                     "gamma_minus": r["gamma_minus"],
                     "dG_LW": dg["LW"], "dG_AB": dg["AB"], "dG_ADH": dg["ADH"],
                     "U_contact_kT": u_contact_kT(dg)})
    per = pd.DataFrame(rows).sort_values(["surface", "day"])
    # A day is comparable only with observations for all three regions.
    piv = per.pivot(index="day", columns="surface", values="dG_ADH").dropna()
    if piv.empty:
        raise ValueError('No shared dates across the three regions')
    wrows = []
    for day, r in piv.iterrows():
        d = {"day": day, "dG_Control": r["Control 316L"], "dG_LIPSS": r["LIPSS"], "dG_Nanopillar": r["Nanopillar"]}
        for sname, w in SCENARIOS.items():
            d[f"dG_weighted[{sname}]"] = sum(w[s] * r[s] for s in w)
        wrows.append(d)
    return per, pd.DataFrame(wrows)


def plot(per, wdf, path):

    # 图: 三区间 ΔG vs 天 + 加权线 (等分)
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    colors = {"Control 316L": "#7F7F7F", "LIPSS": "#4C72B0", "Nanopillar": "#8172B3"}
    labels = {"Control 316L": "Control", "LIPSS": "LIPSS", "Nanopillar": "Nanopillar"}
    for s in ("Control 316L", "LIPSS", "Nanopillar"):
        ax.plot(per[per.surface == s]["day"], per[per.surface == s]["dG_ADH"], "-o", ms=3,
                color=colors[s], label=labels[s])
    ax.plot(wdf["day"], wdf["dG_weighted[equal thirds]"], "-", color="black", lw=2.2,
            label="area-weighted (equal thirds)")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xlabel("Day after laser processing")
    ax.set_ylabel("BSA contact free energy, LW + AB (mJ/m²)")
    ax.set_title("Conditional regional and equal-area estimates\n"
                 "Contact free energy is not a profile barrier or an adsorbed mass",
                 fontsize=10.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=9)
    ax.tick_params(direction="in")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--series', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    surf = read_surface_series(args.series, required_surfaces=SCENARIOS['equal thirds'])
    per, wdf = calculate(surf)
    args.output.mkdir(parents=True, exist_ok=False)
    per.to_csv(args.output / 'bsa_per_zone_by_day.csv', index=False, encoding='utf-8-sig')
    wdf.to_csv(args.output / 'bsa_sample_level_weighted.csv', index=False, encoding='utf-8-sig')
    plot(per, wdf, args.output / 'fig_bsa_sample_level_vs_day.png')

    print("逐区间数据:", args.output / 'bsa_per_zone_by_day.csv')
    print("加权汇总:", args.output / 'bsa_sample_level_weighted.csv')
    print(wdf.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
