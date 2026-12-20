"""Offline checks of the scripts which consume dated, conditional model inputs."""
from pathlib import Path
import os
import subprocess
import sys

import pandas as pd
import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
STUDIES = ('proteins_protocol_bsa_fg', 'proteins_environments', 'proteins_stable_period',
           'bsa_sei_515_pilot')


def run(tmp_path, name, *arguments):
    target = SCRIPTS / (name + '.py')
    source = target.read_text(encoding='utf-8-sig')
    # Older scripts wrote directly to a fixed archive, even at import time.
    assert 'read_surface_series' in source or '--historical-input' in source
    proc = subprocess.run([sys.executable, str(target), *arguments], cwd=tmp_path,
                          env=dict(os.environ, PYTHONUTF8='1', MPLBACKEND='Agg'),
                          text=True, encoding='utf-8', capture_output=True, timeout=65)
    return proc


@pytest.mark.parametrize('name', (*STUDIES, 'build_xdlvo_sei_bsa_report', 'build_proteins_report'))
def test_no_implicit_historical_input_or_write(tmp_path, name):
    proc = run(tmp_path, name)
    assert proc.returncode == 2 and 'required' in proc.stderr
    assert not list(tmp_path.iterdir())


def example_csv(tmp_path, days):
    path = tmp_path / 'series.csv'
    rows = [dict(surface=s, source_sheet=s, day=d, water_n=2, pooled_angle_deg=51.,
                 rows=f'{i * 3 + 2}:{i * 3 + 4}', gamma_LW=30., gamma_plus=1.,
                 gamma_minus=(2. if not d else 2. + 3 * i))
            for s in ('LIPSS', 'Nanopillar', 'Control 316L') for i, d in enumerate(days)]
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


@pytest.mark.parametrize('name', STUDIES[:3])
def test_incomplete_input_never_creates_a_result_folder(tmp_path, name):
    path = example_csv(tmp_path, [0])
    dest = tmp_path / 'unavailable'
    proc = run(tmp_path, name, '--series', str(path), '--output', str(dest))
    assert proc.returncode != 0 and 'required day' in proc.stderr
    assert not dest.exists()


@pytest.mark.parametrize('name', STUDIES[:3])
def test_contact_area_term_is_separate_from_profile_peak(tmp_path, name):
    path = example_csv(tmp_path, [0, 7, 49, 58, 65, 73])
    dest = tmp_path / 'products'
    proc = run(tmp_path, name, '--series', str(path), '--output', str(dest))
    assert proc.returncode == 0, proc.stderr[-880:]
    if name == 'proteins_protocol_bsa_fg':
        rows = pd.read_csv(dest / 'bsa_fg_protocol_predictions.csv')
        assert len(rows) == 18
        assert (rows.dG_ADH_mJm2 - rows.dG_LW - rows.dG_AB).abs().max() < 1e-7
        assert (rows.dG_total_mJm2 - rows.dG_ADH_mJm2 - rows.dG_EL).abs().max() < 1e-7
    elif name == 'proteins_environments':
        rows = pd.read_csv(dest / 'protein_surface_matrix.csv')
        assert set(rows.day) == {0, 7, 49, 58, 65, 73}
        assert len(rows) == 72 and 'dG_EL_mJm2' in rows
        assert (rows.contact_noEL_kT < 0).any()
        assert 'barrier_SEIcorr_kT' not in rows
    else:
        stable = pd.read_csv(dest / 'protein_stable_period.csv')
        assert len(stable) == 12 and (stable.n_days == 4).all()
        assert 'contact_noEL_kT_mean' in stable and 'barrier_kT_mean' not in stable
        assert (stable.dG_ADH_at_mean - stable.dG_ADH_mean).abs().max() > 0.1
        return
    assert rows.barrier_kT.isna().any()
    assert rows.barrier_kT.dropna().gt(0.5).all()
    assert (rows.grid_max_kT.gt(0.5) == rows.barrier_kT.notna()).all()
    assert rows.barrier_kT.dropna().tolist() == pytest.approx(rows.loc[rows.grid_max_kT > 0.5, 'grid_max_kT'])


def test_unverified_zsr_input_is_not_given_a_default_field_size(tmp_path):
    source = example_csv(tmp_path, [0])
    dest = tmp_path / 'skip'
    paths = []
    for s in ('lipss', 'pillars', 'control'):
        grid = tmp_path / (s + '.txt')
        grid.write_text('1 2 3\n3 4 5\n5 4 3\n', encoding='ascii')
        paths.extend(['--' + s, str(grid)])
    proc = run(tmp_path, 'bsa_sei_515_pilot', '--series', str(source), '--output', str(dest), *paths)
    assert proc.returncode and 'IBW' in proc.stderr and not dest.exists()


def test_curvature_histogram_counts_all_pixels_once_not_one_histogram_per_column():
    import numpy as np
    from scripts import bsa_sei_515_pilot as pilot
    values = np.linspace(-3, 3, 36).reshape(6, 6)
    values[-1, -1] = 5.25
    counts, edges = pilot.field_histogram(values, limit=6, bins=6)
    assert counts.ndim == 1 and counts.sum() == values.size
    assert np.array_equal(counts, np.histogram(values.ravel(), bins=edges)[0])
    with pytest.raises(ValueError, match='range'):
        pilot.field_histogram(values, limit=3, bins=6)


@pytest.mark.parametrize('name', ['build_xdlvo_sei_bsa_report', 'build_proteins_report'])
def test_printed_model_results_follow_input_not_a_fixed_report(tmp_path, name):
    from docx import Document
    source = example_csv(tmp_path, [0, 49, 58, 65, 73])
    outputs = []
    for i in range(2):
        out = tmp_path / str(i)
        proc = run(tmp_path, name, '--series', str(source), '--output', str(out))
        assert proc.returncode == 0, proc.stderr[-500:]
        doc = Document(next(out.glob('*.docx')))
        md = next(out.glob('*.md')).read_text(encoding='utf-8')
        assert doc.tables and doc.inline_shapes and 'LW + AB' in md
        assert str(tmp_path) not in md and '_kT' not in md
        assert 'SEQ Table' in doc._element.xml
        outputs.append([[c.text for c in r.cells] for t in doc.tables for r in t.rows])
        frame = pd.read_csv(source)
        frame.loc[frame.surface == 'LIPSS', 'gamma_minus'] += 4
        frame.to_csv(source, index=False)
    assert outputs[0] != outputs[1]
