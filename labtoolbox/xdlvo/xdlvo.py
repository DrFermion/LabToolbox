# -*- coding: utf-8 -*-
"""
XDLVO 细菌粘附预测模块
移植自 GitHub YHC-contrail/XDLVO-Theory-Calculator (经 xdlvo-bacterial-adhesion 技能验证)。

流程: 接触角 (二碘甲烷/水/甲酰胺) → 表面自由能 (LW/AB 分量)
     → ΔGadh (LW+AB)，ΔGtot (另含 EL) → 相互作用能量曲线 → 势垒/势阱分析
"""
import warnings
from dataclasses import dataclass

import numpy as np

from ..common.probes import (PROBE_LIQUIDS, angle_radians, check_components,
                             liquid_params, polar_component)
from .electrostatics import (PHYS, electrolyte, inverse_debye_nm, planar_el,
                            sphere_el, water_dielectric as water_dielectric)

PARAMS = {
    'gamma_diiodo': PROBE_LIQUIDS['diiodomethane'][0],
    'gamma_form_LW': PROBE_LIQUIDS['formamide'][0],
    'gamma_form_plus': PROBE_LIQUIDS['formamide'][1],
    'gamma_form_minus': PROBE_LIQUIDS['formamide'][2],
    'gamma_water_LW': PROBE_LIQUIDS['water'][0],
    'gamma_water_plus': PROBE_LIQUIDS['water'][1],
    'gamma_water_minus': PROBE_LIQUIDS['water'][2],
    'h0': 0.158, 'lambda_ab': 0.6,
    'hmin': 0.158, 'hmax': 25.0, 'dh': 0.05,
}


@dataclass
class SurfaceEnergy:
    gamma_lw: float
    gamma_plus: float
    gamma_minus: float
    gamma_ab: float
    gamma_total: float

    def __repr__(self):
        return (f"γ^LW={self.gamma_lw:.2f}, γ⁺={self.gamma_plus:.2f}, "
                f"γ⁻={self.gamma_minus:.2f}, γ^AB={self.gamma_ab:.2f}, "
                f"γ^TOT={self.gamma_total:.2f} mJ/m²")


def debye_length(I_M, T_K):
    """Compatibility name; returns inverse Debye length (nm⁻¹)."""
    return inverse_debye_nm(I_M, T_K)


def surface_energy_from_contact_angles(theta_diiodo, theta_water, theta_form,
                                       liquid_diiodo='diiodomethane',
                                       liquid_water='water',
                                       liquid_form='formamide', *, strict=False):
    """Solve vOCG. Only compatibility mode returns warned negative roots squared."""
    l_di, l_w, l_f = map(liquid_params, (liquid_diiodo, liquid_water, liquid_form))
    if l_di[1] or l_di[2]:
        raise ValueError("The first probe must be apolar")
    t1, t2, t3 = map(angle_radians, (theta_diiodo, theta_water, theta_form))
    gamma_lw = (l_di[0] * (1 + np.cos(t1)) / (2 * np.sqrt(l_di[0])))**2
    C1 = (l_w[0] + polar_component(l_w)) * (1 + np.cos(t2)) / 2 - np.sqrt(l_w[0]*gamma_lw)
    C2 = (l_f[0] + polar_component(l_f)) * (1 + np.cos(t3)) / 2 - np.sqrt(l_f[0]*gamma_lw)
    a11, a12 = np.sqrt(l_w[2]), np.sqrt(l_w[1])
    # vOCG: the formamide row multiplies sqrt(gamma_S^+) by sqrt(gamma_f^-)
    # and sqrt(gamma_S^-) by sqrt(gamma_f^+); the two liquid terms are not symmetric.
    a21, a22 = np.sqrt(l_f[2]), np.sqrt(l_f[1])
    det = a11*a22 - a12*a21
    if abs(det) < 1e-10:
        raise ValueError("病态矩阵: 探测液体酸碱特性太接近")
    sqrt_gp = (C1*a22 - C2*a12) / det
    sqrt_gm = (a11*C2 - a21*C1) / det
    if min(sqrt_gp, sqrt_gm) < -1e-12:
        msg = f"vOCG: negative root (√γ+={sqrt_gp:.5g}, √γ−={sqrt_gm:.5g}); check input angles"
        if strict:
            raise ValueError(msg)
        warnings.warn(msg + "; legacy squared values are not a physical solution", RuntimeWarning,
                      stacklevel=2)
    gp = sqrt_gp**2; gm = sqrt_gm**2
    gab = 2 * np.sqrt(gp*gm)
    return SurfaceEnergy(gamma_lw, gp, gm, gab, gamma_lw + gab)


def delta_g(membrane, foulant, I_M, T_K=298.15, zeta_m=None, zeta_f=None):
    """Planar contact free energies in mJ/m²; both potentials in mV, or neither."""
    p = PARAMS
    medium = electrolyte(I_M, T_K, zeta_m, zeta_f, 'mV')
    for surface in (membrane, foulant):
        check_components(surface.gamma_lw, surface.gamma_plus, surface.gamma_minus)
    sw = (p['gamma_water_LW'], p['gamma_water_plus'], p['gamma_water_minus'])
    s_lw = np.sqrt(sw[0]); s_p = np.sqrt(sw[1]); s_m = np.sqrt(sw[2])
    m_lw = np.sqrt(membrane.gamma_lw); m_p = np.sqrt(membrane.gamma_plus); m_m = np.sqrt(membrane.gamma_minus)
    f_lw = np.sqrt(foulant.gamma_lw); f_p = np.sqrt(foulant.gamma_plus); f_m = np.sqrt(foulant.gamma_minus)
    dg_lw = -2 * (m_lw - s_lw) * (f_lw - s_lw)
    dg_ab = (2*s_p*(f_m + m_m - s_m) + 2*s_m*(f_p + m_p - s_p)
             - 2*np.sqrt(foulant.gamma_minus*membrane.gamma_plus)
             - 2*np.sqrt(foulant.gamma_plus*membrane.gamma_minus))
    result = {'LW': dg_lw, 'AB': dg_ab, 'ADH': dg_lw + dg_ab}
    if medium is not None:
        dg_el = planar_el(p['h0'], medium) * 1e3
        result['EL'] = dg_el
        result['TOT'] = dg_lw + dg_ab + dg_el
    return result


def interaction_energy(membrane, foulant, dG, radius_nm, I_M, T_K=298.15,
                       zeta_m=None, zeta_f=None):
    """球–平面 XDLVO 相互作用能曲线 U(h)，返回单位 = kT。

    2026-09-29 量纲修正（修正前 LW 项比 AB 项小 1000×、EL 项又是独立量纲 → 曲线失真；
    用 scripts/xdlvo_unit_check.py 对照解析 Derjaguin 自检）：
        U_LW = 2π R ΔG^LW h0² / h
        U_AB = 2π R λ ΔG^AB exp((h0 − h)/λ)
        U_EL = π ε0 εr R [ 2ψ1ψ2·ln((1+e^−κh)/(1−e^−κh)) + (ψ1²+ψ2²)·ln(1−e^−2κh) ]   (HHF)
    长度内部取 SI(m)，ΔG 输入 mJ/m²（自动换算），ζ 输入 mV，输出除以 kT(T_K)。
    """
    p = PARAMS
    if not np.isfinite(radius_nm) or radius_nm <= 0:
        raise ValueError("radius_nm must be positive and finite")
    medium = electrolyte(I_M, T_K, zeta_m, zeta_f, 'mV')
    start = max(p['hmin'], p['h0'])
    h_nm = np.append(np.arange(start, p['hmax'], p['dh']), p['hmax'])
    h = h_nm * 1e-9                  # m
    a = radius_nm * 1e-9             # m
    h0 = p['h0'] * 1e-9              # m
    lam = p['lambda_ab'] * 1e-9      # m
    kT = PHYS['k'] * T_K
    u_lw = 2*np.pi*a*dG['LW']*1e-3*h0**2/h / kT
    u_ab = 2*np.pi*a*lam*dG['AB']*1e-3*np.exp((h0 - h)/lam) / kT
    u_el = sphere_el(h_nm, a, medium) / kT if medium is not None else np.zeros_like(h)
    u_tot = u_lw + u_ab + u_el
    return {'h': h_nm, 'LW': u_lw, 'AB': u_ab, 'EL': u_el, 'TOT': u_tot}


def analyze_profile(energy):
    """Report the sampled maximum above 0.5 kT, including endpoints and ties."""
    h, U = (np.asarray(energy[k], dtype=float) for k in ('h', 'TOT'))
    if (h.ndim != 1 or h.size < 2 or h.shape != U.shape or not np.isfinite(h).all()
            or not np.isfinite(U).all() or h[0] <= 0 or np.any(np.diff(h) <= 0)):
        raise ValueError("Expected matching finite profiles on an increasing positive grid")
    peak = int(np.argmax(U))
    barrier = float(U[peak]) if U[peak] > 0.5 else None
    bar_pos = float(h[peak]) if barrier is not None else None
    minima = []
    if U[0] < U[1]:
        minima.append((h[0], U[0], 'primary'))
    for i in range(1, len(U)-1):
        if U[i] < U[i-1] and U[i] < U[i+1]:
            minima.append((h[i], U[i], 'secondary'))
    if minima:
        minima[0] = (minima[0][0], minima[0][1], 'primary')
    return {'barrier': barrier, 'barrier_position': bar_pos, 'minima': minima}


def run(contact_angles, bacteria=None, radius_nm=500, I_M=0.01,
        zeta_m=None, zeta_f=None, T_K=298.15, output_dir="output"):
    """一键 XDLVO 分析。
    contact_angles: (θ_diiodo, θ_water, θ_form) 或 dict.
    bacteria: SurfaceEnergy (默认 E. coli 文献值)
    """
    keys = ("theta_diiodo", "theta_water", "theta_form")
    if isinstance(contact_angles, dict) and all(k in contact_angles for k in keys):
        angles = [contact_angles[k] for k in keys]
    elif isinstance(contact_angles, (list, tuple)) and len(contact_angles) == len(keys):
        angles = contact_angles
    else:
        raise ValueError("Expected three angles: " + ", ".join(keys))
    se = surface_energy_from_contact_angles(*angles, strict=True)

    if bacteria is None:
        bacteria = SurfaceEnergy(gamma_lw=37.8, gamma_plus=0.6, gamma_minus=46.5,
                                 gamma_ab=2*np.sqrt(0.6*46.5),
                                 gamma_total=37.8+2*np.sqrt(0.6*46.5))
    dG = delta_g(se, bacteria, I_M=I_M, T_K=T_K, zeta_m=zeta_m, zeta_f=zeta_f)
    E = interaction_energy(se, bacteria, dG, radius_nm=radius_nm, I_M=I_M,
                           T_K=T_K, zeta_m=zeta_m, zeta_f=zeta_f)
    prof = analyze_profile(E)

    # 画图
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ..common.io_utils import save_figure, ensure_output_dir
    ensure_output_dir(output_dir)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(E['h'], E['LW'], ls='--', label='LW', color='#1f77b4')
    ax.plot(E['h'], E['AB'], ls='--', label='AB', color='#ff7f0e')
    if np.any(E['EL'] != 0):
        ax.plot(E['h'], E['EL'], ls='--', label='EL', color='#2ca02c')
    ax.plot(E['h'], E['TOT'], lw=2, label='Total', color='#d62728')
    ax.axhline(0, color='gray', lw=0.8)
    ax.set_xlabel("Separation distance h (nm)", fontsize=12)
    ax.set_ylabel("Interaction energy (kT)", fontsize=12)
    ax.set_title("XDLVO Interaction Energy", fontsize=13)
    ax.legend(frameon=False)
    ax.tick_params(direction='in')
    plt.tight_layout()
    fig_path = save_figure(fig, f"{output_dir}/xdlvo_energy.png")
    plt.close(fig)

    return {
        "surface_energy": se,
        "delta_g": {k: float(v) for k, v in dG.items()},
        "profile": prof,
        "figure": fig_path,
        "energy": E,
    }
