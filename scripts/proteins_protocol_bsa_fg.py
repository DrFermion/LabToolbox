# -*- coding: utf-8 -*-
"""Conditional sphere profiles using day-zero or mean late surface components."""
import os
from pathlib import Path
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.surface_series import read_surface_series  # noqa: E402
from scripts.protein_series import (SURFACES, LATE_DAYS, as_surface, mean_surface,
                                    profile, series_parser)  # noqa: E402
from scripts.proteins_environments import PROTEINS  # noqa: E402

PROT = {'BSA set A': PROTEINS['Albumin (BSA A)'],
        'BSA set B': PROTEINS['Albumin (BSA B)'],
        'Human fibrinogen': PROTEINS['Fibrinogen (human)']}


def main(argv=None):
    args = series_parser(__doc__).parse_args(argv)
    surf = read_surface_series(args.series, required_days=(0, *LATE_DAYS), required_surfaces=SURFACES)
    states = ('fresh (day 0)', 'late (mean inputs)')
    rows_out, profs = [], {}
    for sname in SURFACES:
        sub = surf[surf.surface == sname]
        for state in states:
            block = sub[sub.day == 0] if state == states[0] else sub[sub.day.isin(LATE_DAYS)]
            surface = as_surface(block.iloc[0]) if state == states[0] else mean_surface(block)
            for pname, p in PROT.items():
                fields, curve = profile(surface, p)
                profs[(sname, state, pname)] = curve
                rows_out.append(dict(surface=sname, state=state, protein=pname,
                                     n_days=len(block), n_negative_roots=int(block.negative_root.eq(True).sum()),
                                     n_missing_diagnostics=int(block.negative_root.isna().sum()),
                                     dG_ADH_mJm2=fields.pop('dG_ADH'), dG_EL=fields.pop('dG_EL_mJm2'),
                                     R_nm=p['R'], zeta_mV=p['z'], source=p['src'], **fields))
    res = pd.DataFrame(rows_out)
    OUT = args.output
    OUT.mkdir(parents=True, exist_ok=False)
    res.to_csv(OUT / 'bsa_fg_protocol_predictions.csv', index=False)
    prots = list(PROT)

    # --- fig A: ΔG and barrier for the three proteins, fresh vs stable, per surface ---
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 7.2), dpi=200, sharex=True)
    for j, sname in enumerate(SURFACES):
        for i, metric, ylab in ((0, "dG_ADH_mJm2", "LW + AB (mJ/m²)"), (1, "barrier_kT", "Maximum > 0.5 kT")):
            ax = axes[i][j]
            vals = [[res[(res.surface == sname) & (res.state == st) & (res.protein == p)][metric].iloc[0]
                     for p in prots] for st in states]
            x = np.arange(len(prots)); w = 0.38
            ax.bar(x - w / 2, np.asarray(vals[0], dtype=float), w, label="fresh", color="#3b6ea5")
            ax.bar(x + w / 2, np.asarray(vals[1], dtype=float), w, label="late, mean inputs", color="#c0504d")
            ax.axhline(0, color="k", lw=0.7)
            ax.set_xticks(x); ax.set_xticklabels([p.replace(" ", "\n") for p in prots], fontsize=7)
            if i == 0: ax.set_title(sname.replace("_", " "), fontsize=9)
            if j == 0: ax.set_ylabel(ylab, fontsize=9)
            for s_ in ("top", "right"): ax.spines[s_].set_visible(False)
            if i == 0 and j == 0: ax.legend(fontsize=7, frameon=False)
    fig.suptitle("Conditional profiles at 37 °C, 0.15 M • blank bars: no peak above the cut-off", fontsize=11, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95)); fig.savefig(os.path.join(OUT, "fig_protocol_dG_barrier.png")); plt.close(fig)

    # --- fig B: U(h) profiles, LIPSS and control, fresh vs stable ---
    pick = ('LIPSS', 'Control 316L')
    fig, axes = plt.subplots(2, len(pick), figsize=(11.5, 7.0), dpi=200, sharey=True)
    for j, sname in enumerate(pick):
        for i, state in enumerate(states):
            ax = axes[i][j]
            for pname in prots:
                h, tot = profs[(sname, state, pname)]
                ax.plot(h, tot, lw=1.5, label=pname)
            ax.axhline(0, color="k", lw=0.7); ax.set_xscale("log"); ax.set_xlim(0.1, 30)
            if i == 1: ax.set_xlabel("separation h (nm)")
            if j == 0: ax.set_ylabel(f"U(h) (kT)\n{state.split(' (')[0]}", fontsize=9)
            if i == 0: ax.set_title(sname.replace("_", " "), fontsize=9)
            for s_ in ("top", "right"): ax.spines[s_].set_visible(False)
            if i == 0 and j == 0: ax.legend(fontsize=7, frameon=False)
    fig.suptitle("Conditional interaction energy profiles (37 °C, I = 0.15 M)", fontsize=11, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95)); fig.savefig(os.path.join(OUT, "fig_protocol_uh_profiles.png")); plt.close(fig)
    print("\nsaved to", OUT)
    print(res[["surface", "state", "protein", "dG_ADH_mJm2", "barrier_kT", "grid_min_kT"]].to_string(index=False))


if __name__ == '__main__':
    main()
