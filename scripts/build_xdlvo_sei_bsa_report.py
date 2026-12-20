# -*- coding: utf-8 -*-
"""Report conditional BSA energies by region and area-weighting scenario.

The former fixed narrative and results belong to one historical edition.
Generate tables and the corresponding figures together from a dated series.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.surface_series import read_surface_series  # noqa: E402
from scripts.protein_report import diagnostics, render  # noqa: E402
from scripts.protein_series import series_parser  # noqa: E402
from scripts.bsa_sample_level_weighting import SCENARIOS, calculate, plot  # noqa: E402


def main(argv=None):
    args = series_parser(__doc__).parse_args(argv)
    data = read_surface_series(args.series, required_surfaces=SCENARIOS['equal thirds'])
    regions, weighted = calculate(data)
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    image = out / 'fig_bsa_sample_level_vs_day.png'
    plot(regions, weighted, image)
    notes = [
        'The calculations use conditional surface components and bovine serum albumin (BSA) '
        'parameters from Wang and Newby (2014), Table I, doi:10.1116/1.4904074. The model '
        'sphere radius is 3.5 nm. No electrostatic term is included.',
        'LW + AB is the sum of dispersion and acid–base terms per unit area. The signed '
        'contact energy is in units of thermal energy (kT) at 298.15 K. Neither quantity '
        'measures adsorbed mass or gives a profile maximum.',
        diagnostics(data),
    ]
    tables = [
        ('Regional calculations. Day denotes the age of the surface; energies per unit area are in mJ/m².',
         ['Region', 'Day', 'LW + AB', 'Contact (kT)'],
         [[r.surface, r.day, f'{r.dG_ADH:+.2f}', f'{r.U_contact_kT:+.2f}']
          for r in regions.itertuples()]),
        ('LW + AB (mJ/m²) for complete dates only. The weights are assumptions in the order '
         'control, ripples, pillars; they are not measured area fractions.',
         ['Day', 'Equal thirds', '50 : 25 : 25', '20 : 40 : 40'],
         [[int(row.day)] + [format(row[f'dG_weighted[{name}]'], '+.2f') for name in SCENARIOS]
          for _, row in weighted.iterrows()]),
    ]
    render(out, 'XDLVO_SEI_BSA_report', 'Regional contact energies for albumin', notes, tables,
           [(image, 'Regional values and equal-thirds sensitivity. Lines join observed dates only.')])


if __name__ == '__main__':
    main()
