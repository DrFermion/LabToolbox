"""Shared calculations for conditional, date-linked protein model comparisons."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import pandas as pd

from labtoolbox.xdlvo import SurfaceEnergy, analyze_profile, delta_g, interaction_energy
from scripts.surface_series import COMPONENTS


SURFACES = ('LIPSS', 'Nanopillar', 'Control 316L')
LATE_DAYS = (49, 58, 65, 73)
IONIC_M, TEMPERATURE_K, SURFACE_MV = 0.15, 310.15, -25.0


def series_parser(description):
    parser = ArgumentParser(description=description)
    parser.add_argument('--series', type=Path, required=True, help='One dated observation block per row')
    parser.add_argument('--output', type=Path, required=True, help='New output directory')
    return parser


def se(triple):
    lw, plus, minus = triple
    ab = 2 * np.sqrt(plus * minus)
    return SurfaceEnergy(lw, plus, minus, ab, lw + ab)


def as_surface(row):
    return se(row[k] for k in COMPONENTS)


def mean_surface(rows):
    return se(rows[list(COMPONENTS)].mean())


def profile(membrane, params):
    """Planar terms (mJ/m²), sphere energies (kT) and separation (nm) are distinct."""
    foulant = se(params['g'])
    conditions = (IONIC_M, TEMPERATURE_K, SURFACE_MV, params['z'])
    dg = delta_g(membrane, foulant, *conditions)
    energy = interaction_energy(membrane, foulant, dg, params['R'], *conditions)
    stats = analyze_profile(energy)
    h, total = energy['h'], energy['TOT']
    low, peak = int(np.argmin(total)), int(np.argmax(total))
    result = dict(dG_LW=dg['LW'], dG_AB=dg['AB'], dG_ADH=dg['ADH'], dG_EL_mJm2=dg['EL'],
                  dG_total_mJm2=dg['TOT'], contact_noEL_kT=energy['LW'][0] + energy['AB'][0],
                  contact_total_kT=total[0], grid_max_kT=total[peak], max_nm=h[peak],
                  barrier_kT=stats['barrier'], barrier_nm=stats['barrier_position'],
                  grid_min_kT=total[low], min_nm=h[low])
    return result, (h, total)


def daily_matrix(series, proteins):
    results = []
    for _, row in series.iterrows():
        surface = as_surface(row)
        for name, params in proteins.items():
            summary, _ = profile(surface, params)
            results.append(dict(surface=row.surface, day=row.day, protein=name,
                                source_sheet=row.source_sheet, rows=row.rows,
                                negative_root=row.negative_root, **summary))
    return pd.DataFrame(results)


def late_summary(series, proteins, daily):
    """Dates describe a window; the two orders of averaging are not equivalent."""
    window = series[series.day.isin(LATE_DAYS)]
    rows = []
    for surface in SURFACES:
        group = window[window.surface == surface]
        if len(group) != len(LATE_DAYS) or set(group.day) != set(LATE_DAYS):
            raise ValueError(f'Expected one observation for each required day on {surface}')
        mean = mean_surface(group)
        for name, params in proteins.items():
            sub = daily[(daily.surface == surface) & (daily.protein == name) & daily.day.isin(LATE_DAYS)]
            if len(sub) != len(group) or set(sub.day) != set(LATE_DAYS):
                raise ValueError('Incomplete or duplicate dated model results')
            at_mean, _ = profile(mean, params)
            rec = dict(surface=surface, protein=name, n_days=len(group),
                       n_negative_roots=int(group.negative_root.eq(True).sum()),
                       n_missing_diagnostics=int(group.negative_root.isna().sum()),
                       dG_ADH_at_mean=at_mean['dG_ADH'])
            for column in ('dG_LW', 'dG_AB', 'dG_ADH', 'contact_noEL_kT'):
                rec[column + '_mean'] = sub[column].mean()
                rec[column + '_std'] = sub[column].std(ddof=1)
            rows.append(rec)
    return pd.DataFrame(rows)
