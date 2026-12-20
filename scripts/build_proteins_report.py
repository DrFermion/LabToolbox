# -*- coding: utf-8 -*-
"""Report day-zero and late-window protein calculations in Word and Markdown.

The former fixed narrative and results belong to one historical edition.
Generate tables and the corresponding figures together from a dated series.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.surface_series import read_surface_series  # noqa: E402
from scripts.protein_report import diagnostics, render  # noqa: E402
from scripts.protein_series import (LATE_DAYS, SURFACES, daily_matrix, late_summary,
                                    mean_surface, profile, series_parser)  # noqa: E402
from scripts.proteins_environments import PROTEINS  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402


def main(argv=None):
    args = series_parser(__doc__).parse_args(argv)
    data = read_surface_series(args.series, required_days=(0, *LATE_DAYS), required_surfaces=SURFACES)
    daily = daily_matrix(data, PROTEINS)
    late = late_summary(data, PROTEINS, daily)
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    fig, axes = plt.subplots(1, len(SURFACES), figsize=(9, 3.75), sharey=True, layout='constrained')
    for surface, ax in zip(SURFACES, axes):
        sub = data[(data.surface == surface) & data.day.isin(LATE_DAYS)]
        for name, params in PROTEINS.items():
            _, (h, energy) = profile(mean_surface(sub), params)
            ax.semilogx(h, energy, lw=1.4, label=name)
        ax.set_title(surface)
        ax.axhline(0, color='#808C96', lw=0.7)
        ax.set_xlabel('Separation (nm)')
    axes[0].set_ylabel('Energy (kT)')
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=2, loc='outside lower center', frameon=False, fontsize=9)
    image = out / 'mean_input_profiles.png'
    fig.savefig(image, dpi=220)
    plt.close(fig)
    notes = [
        'Surface age is measured in days. The calculations use provisional inputs at 310.15 K '
        'and 0.15 mol/L. LW + AB denotes dispersion plus acid–base free energy per area. '
        'The profiles include electrostatics with an assumed surface potential of −25 mV.',
        'The model represents proteins by spheres. The BSA A parameters refer to Wang and Newby '
        '(2014), Table I, doi:10.1116/1.4904074. Set B and fibronectin are exploratory. '
        'These are conditional estimates, not measurements of adsorbed mass.',
        diagnostics(data),
    ]
    tables = [
        ('Sphere parameters: dispersion, acceptor and donor components (mJ/m²), radius and potential.',
         ['Model', 'LW', 'Acceptor', 'Donor', 'Radius (nm)', 'Potential (mV)'],
         [[name, *p['g'], p['R'], p['z']] for name, p in PROTEINS.items()]),
        ('Day zero. Contact and peak refer to the total profile in thermal units (kT). A dash '
         'means no sampled maximum above 0.5 kT, not zero energy.',
         ['Surface', 'Model', 'LW + AB (mJ/m²)', 'Contact (kT)', 'Peak (kT)'],
         [[r.surface, r.protein, f'{r.dG_ADH:+.2f}', f'{r.contact_total_kT:+.2f}',
           f'{r.grid_max_kT:.2f}' if r.grid_max_kT > 0.5 else '—']
          for r in daily[daily.day == 0].itertuples()]),
        ('LW + AB (mJ/m²) on days ' + ', '.join(map(str, LATE_DAYS)) + '. The mean-input '
         'model uses the average components. The final column summarises separate daily '
         'calculations as mean ± sample standard deviation across dates, not independent samples.',
         ['Surface', 'Model', 'Mean inputs', 'Daily calculations'],
         [[r.surface, r.protein, f'{r.dG_ADH_at_mean:+.2f}',
           f'{r.dG_ADH_mean:+.2f} ± {r.dG_ADH_std:.2f}'] for r in late.itertuples()]),
    ]
    render(out, 'Protein_model_comparison', 'Protein interaction profiles', notes, tables,
           [(image, 'Sphere–plane energy versus separation, using the mean late inputs.')])


if __name__ == '__main__':
    main()
