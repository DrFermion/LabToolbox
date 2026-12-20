"""Check the integration domain using dimensioned geometries, not fitted energies."""
import numpy as np
import pytest

from labtoolbox.xdlvo import sei

DG = {"LW": -2., "AB": -1.}


def test_capsule_limit_is_one_sphere_not_three_coincident_spheres():
    ref = sei.sei_sphere_on_flat(20, dG=DG, n=81)
    value = sei.sei_rod_on_surface(20, 40, np.zeros((5, 5)), dG=DG, n_per_sphere=81)
    assert value == pytest.approx(ref, rel=1e-11, abs=1e-30)


def test_capsule_projected_area_counts_each_end_only_once(monkeypatch):
    # Unit integrand: a direct check of the integration area and SI conversion.
    monkeypatch.setattr(sei, "dg_per_area", lambda gaps, *a, **k: np.ones_like(gaps))
    area = sei.sei_rod_on_surface(20, 100, np.zeros((5, 5)), dG=DG, n_per_sphere=401)
    assert area * 1e18 == pytest.approx(40 * 60 + np.pi * 20**2, rel=.003)


def test_rigid_body_has_one_global_height_offset(monkeypatch):
    grids = []

    def capture(gaps, *args, **kwargs):
        grids.append(gaps)
        return np.zeros_like(gaps)

    monkeypatch.setattr(sei, "dg_per_area", capture)
    ramp = np.broadcast_to(np.linspace(0, 15, 201), (81, 201))
    sei.sei_rod_on_surface(20, 100, ramp, dG=DG, n_per_sphere=81)
    assert len(grids) == 1
    assert np.min(grids[0]) == pytest.approx(sei.H0)
    assert np.sum(grids[0] <= sei.H0 + .001) == 1


@pytest.mark.parametrize("bad", [np.zeros((0, 2)), np.zeros(3), [[np.nan]]])
def test_height_domain_is_validated(bad):
    with pytest.raises(ValueError):
        sei.sei_rod_on_surface(20, 100, bad, dG=DG)
    with pytest.raises(ValueError):
        sei.sei_sphere_on_surface(20, bad, dG=DG)


def test_below_contact_input_is_not_silently_moved_to_contact():
    with pytest.raises(ValueError, match="contact"):
        sei.dg_per_area(-1, DG)
