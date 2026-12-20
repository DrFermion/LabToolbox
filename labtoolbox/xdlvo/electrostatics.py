"""Shared HHF electrolyte terms. Convert potentials once at the public API boundary."""
import numpy as np

PHYS = {'e': 1.602176634e-19, 'eps0': 8.8541878128e-12, 'k': 1.380649e-23, 'NA': 6.02214076e23}


def water_dielectric(T_K):
    if not np.isfinite(T_K) or T_K <= 0:
        raise ValueError("T_K must be positive and finite")
    dT = T_K - 273.15
    eps = 87.740 - 0.40008*dT + 9.398e-4*dT**2 - 1.410e-6*dT**3
    if eps <= 0:
        raise ValueError("Temperature outside the dielectric model range")
    return eps


def inverse_debye_nm(I_M, T_K):
    """Return inverse screening length κ (nm⁻¹), not the Debye length."""
    if not np.isfinite(I_M) or I_M < 0:
        raise ValueError("I_M must be finite and non-negative")
    eps = PHYS['eps0'] * water_dielectric(T_K)
    return np.sqrt(2 * PHYS['NA'] * PHYS['e']**2 * I_M * 1000 / (eps * PHYS['k'] * T_K)) * 1e-9


def electrolyte(I_M, T_K, zeta_m, zeta_f, unit):
    """Return (κ in nm⁻¹, permittivity in F/m, potentials in V), or None for EL off."""
    if unit not in ('V', 'mV'):
        raise ValueError("zeta_unit must be V or mV")
    kappa = inverse_debye_nm(I_M, T_K)
    if zeta_m is None and zeta_f is None:
        return None
    if zeta_m is None or zeta_f is None or not np.isfinite([zeta_m, zeta_f]).all():
        raise ValueError("Specify both finite zeta potentials or neither")
    if kappa == 0:
        raise ValueError("I_M must be positive when using the double-layer model")
    scale = 1e-3 if unit == 'mV' else 1.
    return kappa, PHYS['eps0'] * water_dielectric(T_K), zeta_m * scale, zeta_f * scale


def planar_el(h_nm, medium):
    """Constant-potential planar double-layer energy (J/m²), stable at large gaps."""
    kappa, eps, a, b = medium
    x = kappa * np.asarray(h_nm)
    e = np.exp(-x)
    # 1-coth(x) = -2e²/(1-e²); csch(x) = 2e/(1-e²). No division by a²+b².
    return eps * kappa * 1e9 * e * (2*a*b - (a*a + b*b)*e) / (-np.expm1(-2*x))


def sphere_el(h_nm, radius_m, medium):
    """Sphere–plane HHF potential (J), before scaling by kT."""
    kappa, eps, a, b = medium
    x = kappa * h_nm
    # Regroup the two log terms before evaluating: equal potentials cancel exactly.
    return np.pi * eps * radius_m * (
        (a + b)**2 * np.log1p(np.exp(-x)) + (a - b)**2 * np.log(-np.expm1(-x)))
