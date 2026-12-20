# -*- coding: utf-8 -*-
"""
接触角/表面自由能模块
- OWRK (Owens-Wendt-Rabel-Kaelble) 法: 用两种液体接触角求分散/极性分量
- 支持水/二碘甲烷、水/甲酰胺等组合
"""
import numpy as np
from dataclasses import dataclass

from ..common.probes import (PROBE_LIQUIDS as PROBE_LIQUIDS, angle_radians, check_components,
                             liquid_params as _liquid_params, polar_component)


@dataclass
class SurfaceEnergy:
    gamma_lw: float      # 色散/LW 分量
    gamma_p: float       # 极性分量
    gamma_total: float   # 总表面能

    def __repr__(self):
        return (f"γ^LW={self.gamma_lw:.2f}, γ^P={self.gamma_p:.2f}, "
                f"γ^TOT={self.gamma_total:.2f} mJ/m²")


def _owrk_row(angle, name):
    probe = _liquid_params(name)
    lw, polar = probe[0], polar_component(probe)
    y = (lw + polar) * (1 + np.cos(angle_radians(angle))) / (2 * np.sqrt(lw))
    return np.sqrt(polar / lw), y


def owrk_surface_energy(theta1, theta2, liquid1="water", liquid2="diiodomethane"):
    """OWRK 法: 由两种液体接触角求固体表面能 (分散+极性分量)。
    theta1/theta2: 接触角 (度). 注意液体顺序要与参数对应。
    求解: (1+cosθ)γ_L / (2√γ_L^LW) = √γ_S^LW + √γ_S^P · √(γ_L^P/γ_L^LW)
    """
    x1, y1 = _owrk_row(theta1, liquid1)
    x2, y2 = _owrk_row(theta2, liquid2)
    if abs(x2 - x1) < 1e-10:
        raise ValueError("病态矩阵: 两种液体极性差异太小, 无法求解")

    # 线性拟合: y = a + b·x, a=√γ^LW, b=√γ^P
    b = (y2 - y1) / (x2 - x1)
    a = y1 - b * x1

    if min(a, b) < -1e-12:
        raise ValueError(f"无非负 OWRK 解 (√LW={a:.4g}, √P={b:.4g})，请检查接触角和液体组合")

    gamma_lw = max(a, 0) ** 2
    gamma_p = max(b, 0) ** 2
    return SurfaceEnergy(gamma_lw, gamma_p, gamma_lw + gamma_p)


def lp_is_nonpolar(lp):
    return lp[1] + lp[2] < 0.01


def contact_angle_from_surface_energy(se, liquid="water"):
    """由固体表面能反推某液体在其上的接触角 (OWRK)"""
    check_components(se.gamma_lw, se.gamma_p)
    probe = _liquid_params(liquid)
    lw, polar = probe[0], polar_component(probe)
    cos = 2 * (np.sqrt(se.gamma_lw * lw) + np.sqrt(se.gamma_p * polar)) / (lw + polar) - 1
    cos = np.clip(cos, -1, 1)
    return float(np.degrees(np.arccos(cos)))


def run(theta1, theta2, liquid1="water", liquid2="diiodomethane", output_dir="output"):
    """一键计算表面能"""
    se = owrk_surface_energy(theta1, theta2, liquid1, liquid2)
    return {
        "surface_energy": se,
        "theta1_deg": theta1, "liquid1": liquid1,
        "theta2_deg": theta2, "liquid2": liquid2,
        "result": repr(se),
    }
