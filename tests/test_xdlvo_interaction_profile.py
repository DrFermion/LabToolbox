"""Regression tests for XDLVO barrier extraction."""
import numpy as np
import pytest

from labtoolbox.xdlvo import SurfaceEnergy, analyze_profile, delta_g, interaction_energy
from labtoolbox.xdlvo import sei
from labtoolbox.xdlvo.xdlvo import PARAMS, PHYS


def test_global_contact_barrier_includes_endpoint():
    energy = {
        "h": np.array([0.15, 0.20, 0.30, 0.50]),
        "TOT": np.array([2.0, 1.0, 0.4, 0.0]),
    }
    result = analyze_profile(energy)
    assert result["barrier"] == 2.0
    assert result["barrier_position"] == 0.15


def test_small_global_maximum_is_reported_as_no_barrier():
    energy = {
        "h": np.array([0.15, 0.20, 0.30]),
        "TOT": np.array([0.1, 0.2, 0.0]),
    }
    result = analyze_profile(energy)
    assert result["barrier"] is None
    assert result["barrier_position"] is None


@pytest.mark.parametrize("h,u", [([], []), ([1, 2], [1]), ([2, 1], [1, 2]),
                                  ([0, 1], [2, 1]), ([1, 2], [np.nan, 3])])
def test_malformed_profiles_are_not_classified_as_attractive(h, u):
    with pytest.raises(ValueError):
        analyze_profile({"h": h, "TOT": u})


def test_threshold_is_strict_and_ties_use_lowest_separation():
    assert analyze_profile({"h": [1, 2], "TOT": [0.5, 0]})["barrier"] is None
    peak = analyze_profile({"h": [1, 2, 3], "TOT": [0, 1, 1]})
    assert peak["barrier_position"] == 2
    assert peak["minima"] == [(1, 0, "primary")]


def _se(lw, plus, minus):
    ab = 2 * np.sqrt(plus * minus)
    return SurfaceEnergy(lw, plus, minus, ab, lw + ab)


GLASS = _se(36.7, .24, 68.27)
BSA = _se(40.6, 1.16, 20.03)


def test_curve_respects_contact_limit_and_derjaguin_at_contact():
    dg = delta_g(GLASS, BSA, .15)
    curve = interaction_energy(GLASS, BSA, dg, 3.5, .15)
    assert curve["h"][0] == PARAMS["h0"]
    assert curve["h"][-1] == pytest.approx(PARAMS["hmax"])
    assert np.all(np.diff(curve["h"]) > 0)
    joules = 2 * np.pi * 3.5e-9 * (dg["LW"] * .158e-9 + dg["AB"] * .6e-9) * 1e-3
    result = analyze_profile(curve)
    assert result["barrier"] == pytest.approx(joules / (PHYS["k"] * 298.15))
    assert result["barrier_position"] == PARAMS["h0"]


def test_zero_potential_and_explicit_units_match_between_curve_and_sei():
    zero = delta_g(GLASS, BSA, .15, zeta_m=0., zeta_f=0.)
    assert zero["TOT"] == zero["ADH"] and zero["EL"] == 0
    dg = delta_g(GLASS, BSA, .15, zeta_m=-25, zeta_f=-13)
    expected = dg["TOT"] * 1e-3
    # Preserve the documented SI volts convention for existing SEI calls.
    assert sei.dg_per_area(.158, dg, zeta_m=-.025, zeta_f=-.013) == pytest.approx(expected)
    assert sei.dg_per_area(.158, dg, zeta_m=-25, zeta_f=-13, zeta_unit="mV") == pytest.approx(expected)
    with pytest.raises(ValueError):
        sei.dg_per_area(.158, dg, zeta_m=1, zeta_f=2, zeta_unit="kV")
    with np.errstate(over="raise"):
        assert np.isfinite(sei.dg_per_area(1e5, dg, zeta_m=-.025, zeta_f=-.013))


@pytest.mark.parametrize("signal", [dict(zeta_m=-25), dict(zeta_f=-13),
                                    dict(zeta_m=np.nan, zeta_f=12)])
def test_partial_or_nonfinite_zeta_is_an_input_error(signal):
    dg = delta_g(GLASS, BSA, .15)
    with pytest.raises(ValueError):
        delta_g(GLASS, BSA, .15, **signal)
    with pytest.raises(ValueError):
        interaction_energy(GLASS, BSA, dg, 3.5, .15, **signal)
    with pytest.raises(ValueError):
        sei.dg_per_area(.158, dg, **signal)


def test_radius_ionic_strength_and_surface_grid_are_checked():
    dg = delta_g(GLASS, BSA, .15)
    for radius, ionic in [(0, .15), (-1, .15), (np.inf, .15), (1, -1), (1, np.nan)]:
        with pytest.raises(ValueError):
            interaction_energy(GLASS, BSA, dg, radius, ionic)
    with pytest.raises(ValueError):
        delta_g(GLASS, BSA, 0, zeta_m=-20, zeta_f=-20)
    with pytest.raises(ValueError):
        sei.sei_sphere_on_flat(5, dG=dg, n=1)
    with pytest.raises(ValueError):
        sei.sei_sphere_on_surface(5, np.full((5, 5), np.nan), dG=dg)


def test_si_s6_material_anchor_and_symmetry():
    m, f = _se(35.16, .59, 3.33), _se(35.6, .14, 67.68)
    dg = delta_g(m, f, .15, zeta_m=-30, zeta_f=-25)
    assert dg["LW"] == pytest.approx(-3.271167753149349)
    assert dg["AB"] == pytest.approx(-2.9510108032019575)
    assert dg == pytest.approx(delta_g(f, m, .15, zeta_m=-25, zeta_f=-30))

@pytest.mark.parametrize("radius, delta", [(450, 4.), (3.5, np.nan)])
def test_unit_check_does_not_use_the_code_under_test_as_its_el_reference(monkeypatch, radius, delta):
    from scripts import xdlvo_unit_check as checker
    actual = checker.interaction_energy

    def corrupt(m, f, dg, r, *args, **kwargs):
        result = actual(m, f, dg, r, *args, **kwargs)
        if r == radius:
            result["EL"][0] += delta
            result["TOT"][0] += delta
        return result

    monkeypatch.setattr(checker, "interaction_energy", corrupt)
    assert checker.main() == 1


def test_unit_check_exercises_both_signs_at_contact(monkeypatch):
    from scripts import xdlvo_unit_check as checker
    actual = checker.interaction_energy
    signs = set()

    def collect(*args, **kwargs):
        result = actual(*args, **kwargs)
        signs.add(np.sign(result['TOT'][0]))
        return result

    monkeypatch.setattr(checker, 'interaction_energy', collect)
    assert checker.main() == 0 and signs == {-1, 1}
