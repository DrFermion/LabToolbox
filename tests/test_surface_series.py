"""Synthetic date-link regression, independent of project workbooks."""
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]


def observation(**values):
    row = dict(surface='test', day=2, source_sheet='grid A', rows='2:4',
               water_n=3, pooled_angle_deg=72., gamma_LW=25., gamma_plus=1., gamma_minus=8.)
    row.update(values)
    return row


def read_series(tmp_path, *records, **kwargs):
    from scripts.surface_series import read_surface_series
    path = tmp_path / 'example.csv'
    pd.DataFrame(records).to_csv(path, index=False, encoding='utf-8-sig')
    return read_surface_series(path, **kwargs)


def test_surface_day_cannot_be_overwritten_by_a_zero_block(tmp_path):
    placeholder = observation(rows='8:10', water_n=0, pooled_angle_deg=0., gamma_LW=32.)
    for seq in ([observation(), placeholder], [placeholder, observation()]):
        got = read_series(tmp_path, *seq, observation(day=3, rows='11:13', water_n=0,
                                                     pooled_angle_deg=0.))
        assert got['day'].tolist() == [2]
        assert got.iloc[0].gamma_LW == 25.


def test_day_zero_preserved_without_forward_filling(tmp_path):
    result = read_series(tmp_path, observation(day=0, gamma_plus=0.),
                         observation(day=4, rows='5:7', water_n=1))
    assert result['day'].tolist() == [0, 4]
    assert result.iloc[0].gamma_plus == 0.


@pytest.mark.parametrize('extra', [dict(day=2, rows='9:11'), dict(day=3, rows='3:5'),
                                   dict(day=3, rows='2:4'), dict(day=3, rows='5:4')])
def test_refuse_ambiguous_date_or_reused_observation(tmp_path, extra):
    with pytest.raises(ValueError):
        read_series(tmp_path, observation(), observation(**extra))


@pytest.mark.parametrize('bad', [dict(day=''), dict(day=-1), dict(day=1.5),
                                 dict(surface=' '), dict(water_n=-1), dict(water_n=1.5),
                                 dict(source_sheet=' '), dict(rows='no rows'),
                                 dict(gamma_plus=-1.), dict(gamma_LW='inf'), dict(gamma_minus=''),
                                 dict(pooled_angle_deg=0.), dict(pooled_angle_deg=181.),
                                 dict(water_n=0)])
def test_source_gate_does_not_repair_invalid_inputs(tmp_path, bad):
    with pytest.raises(ValueError):
        read_series(tmp_path, observation(**bad))


def test_old_expanded_export_has_no_observation_provenance(tmp_path):
    old = {k: v for k, v in observation().items() if k in
           ('surface', 'day', 'gamma_LW', 'gamma_plus', 'gamma_minus')}
    with pytest.raises(ValueError, match='water_n'):
        read_series(tmp_path, old, old)


def test_required_dates_are_checked_per_surface(tmp_path):
    with pytest.raises(ValueError, match='required'):
        read_series(tmp_path, observation(), observation(day=3, source_sheet='grid B', surface='B'),
                    required_days=(2, 3))


def test_repeated_column_names_cannot_select_the_first_value(tmp_path):
    from scripts.surface_series import read_surface_series
    path = tmp_path / 'two_columns.csv'
    table = pd.DataFrame([observation()])
    table.insert(0, 'day', [99], allow_duplicates=True)
    table.to_csv(path, index=False)
    with pytest.raises(ValueError, match='column'):
        read_surface_series(path)


@pytest.mark.parametrize('value', ['-1.3', '0', 'not supplied'])
def test_keep_pre_square_diagnostics_separate_from_proxy(tmp_path, value):
    row = observation(unsquared_base_expression=value)
    if value == 'not supplied':
        with pytest.raises(ValueError, match='unsquared'):
            read_series(tmp_path, row)
        return
    got = read_series(tmp_path, row)
    assert bool(got.negative_root.iloc[0]) == (float(value) < 0)
    assert got.gamma_minus.iloc[0] == row['gamma_minus']


def test_unreported_sign_is_unknown_not_positive(tmp_path):
    got = read_series(tmp_path, observation())
    assert pd.isna(got.negative_root.iloc[0])


def test_scenario_script_uses_selected_source_and_fresh_output(tmp_path):
    source = tmp_path / 'dated.csv'
    rows = [observation(surface=s, day=d, source_sheet=s, rows=span)
            for s in ('LIPSS', 'Nanopillar', 'Control 316L')
            for d, span in [(0, '2:4'), (4, '5:7')]]
    rows.extend([observation(surface='LIPSS', day=0, source_sheet='LIPSS', rows='8:10',
                             gamma_LW=38., water_n=0, pooled_angle_deg=0.),
                 observation(surface='LIPSS', day=7, source_sheet='LIPSS', rows='11:13')])
    pd.DataFrame(rows).to_csv(source, index=False)
    dest = tmp_path / 'new results'
    script = ROOT / 'scripts' / 'bsa_sample_level_weighting.py'
    env = dict(os.environ, MPLBACKEND='Agg', PYTHONUTF8='1')
    # Do not invoke the historical script if it would target an unrelated archive.
    assert 'read_surface_series' in script.read_text(encoding='utf-8')
    args = [sys.executable, str(script), '--series', str(source), '--output', str(dest)]
    subprocess.run(args, env=env, cwd=tmp_path, check=True, timeout=60)
    original = (dest / 'bsa_per_zone_by_day.csv').read_bytes()
    zones = pd.read_csv(dest / 'bsa_per_zone_by_day.csv')
    report = pd.read_csv(dest / 'bsa_sample_level_weighted.csv')
    assert len(zones) == 7 and report['day'].tolist() == [0, 4]
    assert report['dG_Control'].tolist() == pytest.approx(report['dG_LIPSS'].tolist())
    assert (dest / 'fig_bsa_sample_level_vs_day.png').stat().st_size > 0
    second = subprocess.run(args, env=env, cwd=tmp_path, capture_output=True, timeout=60)
    assert second.returncode != 0 and (dest / 'bsa_per_zone_by_day.csv').read_bytes() == original
