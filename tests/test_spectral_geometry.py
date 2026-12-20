"""Analytic gratings, not calibration on a particular SEM dataset."""
import numpy as np
from PIL import Image
import pytest

from labtoolbox.lipss_dloa.dloa import DLOAAnalyzer


@pytest.mark.parametrize("pitch", [0, -1, np.inf, np.nan])
def test_calibration_must_be_physical(pitch):
    with pytest.raises(ValueError):
        DLOAAnalyzer(pixel_size_um=pitch)


@pytest.mark.parametrize("ky,kx", [(64, 0), (32, 64)])
def test_spacing_and_axis_use_both_dimensions(tmp_path, ky, kx):
    ny, nx = 512, 1024
    y, x = np.indices((ny, nx))
    z = np.rint(127 + 100 * np.cos(2 * np.pi * (y * ky / ny + x * kx / nx)))
    path = tmp_path / "grating.bmp"
    Image.fromarray(z.astype(np.uint8)).save(path)
    result = DLOAAnalyzer(n_top=2).analyze_image(path)
    assert result["spacing_nm"] == pytest.approx(31.25 / np.hypot(ky / ny, kx / nx))
    expected = np.degrees(np.arctan2(ky / ny, kx / nx))
    assert result["theta_fft_deg"] == pytest.approx(expected, abs=1)


def test_one_axial_peak_may_straddle_the_angular_origin():
    analyzer = DLOAAnalyzer()
    x, y = analyzer._distribution([(179., 80., 4.), (1., 80., 4.)])
    assert 3 < analyzer._fwhm(x, y) < 8
    assert np.isclose(y[0], y[-1], atol=.02)


def test_width_does_not_include_a_separate_secondary_peak():
    x = np.arange(180, dtype=float)
    peak = np.exp(-0.5 * ((x - 30) / 4)**2)
    extra = .7 * np.exp(-0.5 * ((x - 140) / 5)**2)
    assert DLOAAnalyzer._fwhm(x, peak + extra) == pytest.approx(9.42, abs=.07)
    assert np.isnan(DLOAAnalyzer._fwhm(x, np.zeros_like(x)))


def test_blank_images_and_empty_folders_cannot_produce_a_measurement(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    path = folder / "blank.bmp"
    Image.fromarray(np.full((250, 300), 128, dtype=np.uint8)).save(path)
    a = DLOAAnalyzer()
    assert a.analyze_image(path) is None
    with pytest.raises(ValueError, match="No valid"):
        a.analyze_folder(folder, tmp_path)
    assert not list(tmp_path.glob("*.csv"))
