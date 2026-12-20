"""Analytical round trips, invalid roots and the separation of OWRK and vOCG."""
import numpy as np
import pytest

from labtoolbox.contact_angle import contact_angle as ca
from labtoolbox.xdlvo import xdlvo as xd


@pytest.mark.parametrize("liquid", ["water", "formamide", "glycerol", "ethylene_glycol"])
def test_owrk_forward_and_inverse_use_the_same_total_tension(liquid):
    # Construct a physically consistent, partially wetting solid independently.
    solid = ca.SurfaceEnergy(26.0, 7.5, 33.5)
    angles = []
    for name in (liquid, "diiodomethane"):
        lw, plus, minus = ca.PROBE_LIQUIDS[name]
        polar = 2 * np.sqrt(plus * minus)
        cosine = 2 * (np.sqrt(26.0 * lw) + np.sqrt(7.5 * polar)) / (lw + polar) - 1
        angle = np.degrees(np.arccos(cosine))
        assert ca.contact_angle_from_surface_energy(solid, name) == pytest.approx(angle)
        angles.append(angle)
    decoded = ca.owrk_surface_energy(*angles, liquid, "diiodomethane")
    assert decoded.gamma_lw == pytest.approx(26.0)
    assert decoded.gamma_p == pytest.approx(7.5)
    assert ca.owrk_surface_energy(*angles[::-1], "diiodomethane", liquid).gamma_p == pytest.approx(7.5)


def test_single_source_of_liquid_parameters():
    assert ca.PROBE_LIQUIDS is xd.PROBE_LIQUIDS


@pytest.mark.parametrize("bad", [-1, 181, np.nan, np.inf, True])
def test_invalid_angles_cannot_become_surface_energies(bad):
    with pytest.raises(ValueError):
        ca.owrk_surface_energy(bad, 50)
    with pytest.raises(ValueError):
        xd.surface_energy_from_contact_angles(48.2, bad, 60.0)


def test_negative_polar_root_is_not_silently_squared_or_truncated(tmp_path):
    with pytest.raises(ValueError):
        ca.owrk_surface_energy(130, 10)
    # The previous README input has a negative acid root. Keep an explicit
    # compatibility path for archived notebooks, not for new analyses.
    with pytest.warns(RuntimeWarning, match="negative"):
        legacy = xd.surface_energy_from_contact_angles(48.2, 72.3, 61.5)
    assert legacy.gamma_plus == pytest.approx(.00098956, abs=1e-6)
    with pytest.raises(ValueError, match="negative"):
        xd.run([48.2, 72.3, 61.5], output_dir=tmp_path)
    assert not list(tmp_path.iterdir())


def test_probe_domain_and_design_rank_are_explicit():
    with pytest.raises(ValueError):
        xd.surface_energy_from_contact_angles(30, 40, 50, liquid_diiodo="water")
    with pytest.raises(ValueError):
        xd.surface_energy_from_contact_angles(30, 40, 50, liquid_form="water")
    with pytest.raises(ValueError):
        xd.surface_energy_from_contact_angles(30, 40, 50, liquid_form="missing")
    with pytest.raises(ValueError):
        ca.contact_angle_from_surface_energy(ca.SurfaceEnergy(-1, 10, 9))
    with pytest.raises(ValueError):
        xd.delta_g(xd.SurfaceEnergy(-1, 0, 0, 0, -1), xd.SurfaceEnergy(0, 0, 0, 0, 0), .1)
