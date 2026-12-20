# -*- coding: utf-8 -*-
"""xdlvo_unit_check.py — interaction_energy 量纲自检（对照独立实现的解析 Derjaguin）。

两种合成表面参数 × 两种半径。接触位置以独立 SI 解析式核对 LW + AB、EL 及总量；
这检验实现的代数与量纲，不验证物理模型或特定样品。极值位置在离散网格上报告。
"""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from labtoolbox.xdlvo.xdlvo import (  # noqa: E402
    SurfaceEnergy, delta_g, interaction_energy, PARAMS, PHYS)


def se(lw, gp, gm):
    return SurfaceEnergy(lw, gp, gm, 2 * np.sqrt(gp * gm), lw + 2 * np.sqrt(gp * gm))


def derjaguin_at(dG, R_nm, h_nm, T_K):
    """独立实现的解析球-平面 Derjaguin（LW + AB），单位 kT。"""
    a = R_nm * 1e-9
    h = h_nm * 1e-9
    h0 = PARAMS['h0'] * 1e-9
    lam = PARAMS['lambda_ab'] * 1e-9
    u = 2 * np.pi * a * (dG['LW'] * 1e-3 * h0 ** 2 / h
                         + lam * dG['AB'] * 1e-3 * np.exp((h0 - h) / lam))
    return u / (PHYS['k'] * T_K)


def hhf_at(R_nm, h_nm, T_K, I_M, potential_a, potential_b):
    """Independent, ungrouped HHF expression at contact, in kT (mV inputs)."""
    temp = T_K - 273.15
    eps = PHYS['eps0'] * np.polyval([-1.410e-6, 9.398e-4, -0.40008, 87.740], temp)
    kt = PHYS['k'] * T_K
    kappa = np.sqrt(2 * PHYS['NA'] * PHYS['e']**2 * 1000 * I_M / (eps * kt))
    decay = np.exp(-kappa * h_nm * 1e-9)
    a, b = potential_a * 1e-3, potential_b * 1e-3
    return np.pi * eps * R_nm * 1e-9 / kt * (
        2 * a * b * np.log((1 + decay) / (1 - decay))
        + (a**2 + b**2) * np.log(1 - decay**2))


def main():
    I_M, T_K = 0.15, 310.15
    cases = [
        ("repulsive", se(28.0, 1.0, 57.0), se(40.60, 1.16, 20.03)),
        ("attractive", se(35.0, 0.5, 0.2), se(40.60, 1.16, 20.03)),
    ]
    ok = True
    for label, m, f in cases:
        dg = delta_g(m, f, I_M, T_K, zeta_m=-25.0, zeta_f=-13.0)
        print(f"[{label}]  ΔG: LW {dg['LW']:+.3f} | AB {dg['AB']:+.3f} | EL {dg.get('EL', 0.0):+.4f} "
              f"| ADH {dg['ADH']:+.3f} mJ/m²")
        for R in (450.0, 3.5):
            E = interaction_energy(m, f, dg, R, I_M, T_K, zeta_m=-25.0, zeta_f=-13.0)
            h_first = float(E['h'][0])
            ref_el = hhf_at(R, PARAMS['h0'], T_K, I_M, -25., -13.)
            ref_non_el = derjaguin_at(dg, R, PARAMS['h0'], T_K)
            ana = ref_non_el + ref_el
            mod = float(E['TOT'][0])
            diff = (mod - ana) / abs(ana) * 100.0 if abs(ana) > 1e-9 else float('nan')
            i_max = int(E['TOT'].argmax())
            i_min = int(E['TOT'].argmin())
            print(f"   R={R:6.1f} nm  U(h={h_first:.3f} nm): module {mod:+9.2f} kT vs analytic {ana:+9.2f} kT "
                  f"| diff {diff:+.3f}%  | U_max {E['TOT'][i_max]:+9.2f} @ {E['h'][i_max]:.2f} nm"
                  f" | U_min {E['TOT'][i_min]:+9.2f} @ {E['h'][i_min]:.2f} nm")
            actual = (E['LW'][0] + E['AB'][0], E['EL'][0], mod)
            if (h_first != PARAMS['h0'] or not np.isfinite(actual).all()
                    or not np.allclose(actual, (ref_non_el, ref_el, ana), rtol=1e-9, atol=1e-10)
                    or (mod > 0) != (label == 'repulsive')):
                ok = False
    print("UNIT CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
