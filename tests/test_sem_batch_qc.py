"""Separate a field measurement, a missing statistic and a failed QC gate."""
from pathlib import Path
import re
import warnings

import numpy as np
import pandas as pd
import pytest

from labtoolbox import cli
from labtoolbox.semtexture import texture


EXAMPLE = Path(__file__).resolve().parents[1] / 'data' / 'examples' / 'sem_test'


def _group(periods, ordered=0.94, angles=None):
    df = pd.DataFrame({
        'group': 'gratings', 'coupon': range(len(periods)), 'period_nm': periods,
        'theta_deg': 5 if angles is None else angles, 'coherence': .85,
        'contrast': .3, 'ordered_frac': ordered, 'bare_frac': .01,
        'disordered_frac': .99 - ordered, 'debris_per_mm2': 0, 'dloa_deg': np.nan,
    })
    with warnings.catch_warnings():
        warnings.simplefilter('error', RuntimeWarning)
        rows, _ = texture._batch_stats(df, texture.DEFAULT_CRITERIA)
    return rows[0]


def test_single_field_keeps_observed_failure_but_not_a_batch_verdict():
    row = _group([350], ordered=.1)
    assert row['chk_ordered_mean_pct'] == 'FAIL'
    for key in ('period_cv_pct', 'theta_sd_deg', 'ordered_min_pct'):
        assert row['chk_' + key] == 'N/A'
    assert np.isnan(row['period_sd_nm'])
    assert row['dloa_check_vs_10deg'] == 'N/A'
    assert row['verdict'] == 'INSUFFICIENT'


def test_finite_support_is_counted_separately_for_each_metric():
    row = _group([350, np.nan], angles=[np.nan, 5])
    assert row['verdict'] == 'INSUFFICIENT'
    assert row['n_period'] == row['n_theta'] == 1
    assert _group([np.nan, np.nan])['chk_period_cv_pct'] == 'N/A'
    assert _group([350, 351], angles=[179, 1])['verdict'] == 'PASS'
    assert _group([350, 380])['verdict'] == 'FAIL'
    assert _group([350, 351], ordered=.1)['verdict'] == 'FAIL'


def test_single_image_cli_keeps_mean_and_labels_missing_spread(tmp_path, capsys):
    assert cli.main(['sem-texture', '--folder', str(EXAMPLE), '--output', str(tmp_path),
                     '--no-figures', '--band-nm', '100', '240']) == 0
    text = capsys.readouterr().out
    report = (tmp_path / 'report_sem_texture.md').read_text(encoding='utf-8')
    for visible in (text, report):
        assert not re.search(r'\bnan\b', visible, re.I)
        assert 'INSUFFICIENT' in visible and 'N/A' in visible
    row = pd.read_csv(tmp_path / 'sem_texture_consistency.csv').iloc[0]
    assert 172 < row.period_mean_nm < 182 and row.ordered_mean_pct > 90
    assert np.isnan(row.period_sd_nm)


def test_out_of_band_grating_is_not_measured_at_a_multiple_of_its_period(tmp_path, capsys):
    # Eight pixels along either axis, hence 8/sqrt(2) across the diagonal.
    expected = 8 / np.sqrt(2) * texture.DEFAULT_PIXEL_NM
    result = texture.run(str(EXAMPLE), output_dir=str(tmp_path))
    row = result['df'].iloc[0]
    assert np.isnan(row.period_nm) and row.period_status == 'outside_band'
    assert np.isnan(row.ordered_frac)
    assert result['stats'][0]['chk_ordered_mean_pct'] == 'N/A'
    assert len(result['figures']) >= 2
    for text in (capsys.readouterr().out, Path(result['markdown']).read_text(encoding='utf-8')):
        assert 'outside_band' in text and not re.search(r'\bnan\b', text, re.I)
    recovered = texture.analyse_image(next(EXAMPLE.glob('*.bmp')), band_nm=(100, 800))
    assert recovered['period_nm'] == pytest.approx(expected, rel=.03)
    assert recovered['ordered_frac'] > .9


@pytest.mark.parametrize('kwargs', [dict(band_nm=(0, 800)), dict(band_nm=(800, 240)),
                                    dict(band_nm=(1, np.inf)), dict(band_nm=(42,)),
                                    dict(pixel_nm=0), dict(pixel_nm=np.nan), dict(tile_um=-1),
                                    dict(step=-5), dict(tile=2048)])
def test_invalid_scale_band_or_window_is_not_a_qc_verdict(kwargs):
    with pytest.raises(ValueError):
        texture.analyse_image(next(EXAMPLE.glob('*.bmp')), **kwargs)


def test_gui_can_set_a_period_band_without_overriding_pixel_calibration():
    gui = pytest.importorskip('labtoolbox.gui')
    assert gui.parse_period_band('') is None
    assert gui.parse_period_band('100 240') == (100, 240)
    for text in ('200', '100 240 500', '240 100', '0 300', '100 inf'):
        with pytest.raises(ValueError):
            gui.parse_period_band(text)
