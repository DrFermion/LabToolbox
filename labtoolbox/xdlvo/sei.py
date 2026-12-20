# -*- coding: utf-8 -*-
"""XDLVO–SEI: 在真实/合成地形上做 Surface Element Integration.

本实现的面积权重为平面投影面积，非历史 capsule 脚本的曲面面积:
    每个表面单元 dA 上, 局部间距 h(x,y) 处的单位面积自由能 ΔG(h),
    总相互作用能 U = ∫∫ ΔG(h(x,y)) dA
单位: 长度 nm, 能量 J, ΔG 接触值 mJ/m².

给定 ΔG(h0) 的分量 (LW/AB/EL, mJ/m²) 与随距离的衰减:
    ΔG_LW(h) = ΔG_LW(h0) · (h0/h)^2
    ΔG_AB(h) = ΔG_AB(h0) · exp((h0-h)/lambda_AB)
    ΔG_EL(h) = (kappa*eps0*eps_r/2)*[(z1^2+z2^2)(1-coth(kappa h)) + 2 z1 z2 csch(kappa h)]
"""
from __future__ import annotations

import numpy as np

from .electrostatics import electrolyte, planar_el
from .xdlvo import PARAMS

H0 = PARAMS["h0"]              # 接触间距 (nm)


def dg_per_area(h_nm, dG, I_M=0.15, T_K=298.15, zeta_m=None, zeta_f=None, *, zeta_unit="V"):
    """单位面积自由能 ΔG(h) [J/m²]。SEI 默认 ζ 为 V；mV 输入须显式指定。"""
    medium = electrolyte(I_M, T_K, zeta_m, zeta_f, zeta_unit)
    h = np.asarray(h_nm, dtype=float)
    if not np.isfinite(h).all():
        raise ValueError("Non-finite separation")
    if np.any(h < H0 - 1e-12):
        raise ValueError("Separation below contact distance")
    h = np.maximum(h, H0)  # floating-point roundoff only
    out = np.zeros_like(h)
    # LW: ΔG(h0)*(h0/h)^2  (mJ/m² → J/m²)
    out += (dG["LW"] * (H0 / h) ** 2) * 1e-3
    # AB: 指数衰减
    lam = PARAMS["lambda_ab"]
    out += (dG["AB"] * np.exp((H0 - h) / lam)) * 1e-3
    # EL
    if medium is not None:
        out += planar_el(h, medium)
    return out


def _grid_size(R_nm, n):
    if not np.isfinite(R_nm) or R_nm <= 0:
        raise ValueError("R_nm must be positive and finite")
    if n is None:
        n = int(np.clip(4 * R_nm, 200, 900))
    if not isinstance(n, (int, np.integer)) or n < 3:
        raise ValueError("n must be an integer >= 3")
    return n


def sphere_lower(R_nm, n=None):
    """返回球下表面高度场 (相对球心): z = -sqrt(R^2-r^2) 的网格与坐标."""
    ax = np.linspace(-R_nm, R_nm, _grid_size(R_nm, n))
    X, Y = np.meshgrid(ax, ax)
    rr2 = X ** 2 + Y ** 2
    mask = rr2 <= R_nm ** 2
    Z = np.full_like(X, np.nan)
    Z[mask] = -np.sqrt(R_nm ** 2 - rr2[mask])
    dx = ax[1] - ax[0]
    return X, Y, Z, dx, mask


def sei_sphere_on_surface(R_nm, surf_z, I_M=0.15, dG=None, T_K=298.15,
                          zeta_m=None, zeta_f=None, n=None, *, zeta_unit="V"):
    """球在起伏地形上的 SEI 总能量 [J]。

    surf_z: 2D 高度场 [nm], 网格间距假定与球网格一致 (最近邻采样)。
    dG:     delta_g() 的输出 (接触值, mJ/m²)。若为 None 则抛错。
    """
    if dG is None:
        raise ValueError("需要 dG (来自 delta_g())")
    _, _, lower, dx, mask = sphere_lower(R_nm, n=n)
    return _projected_integral(lower, mask, dx, dx, surf_z, dG, I_M, T_K, zeta_m, zeta_f, zeta_unit)


def _projected_integral(lower, mask, dx, dy, surf_z, dG, I_M, T_K, zeta_m, zeta_f, unit):
    """One rigid translation for the entire body. The height map spans its footprint."""
    surface = np.asarray(surf_z, dtype=float)
    if surface.ndim != 2 or not surface.size:
        raise ValueError("Expected a non-empty 2D height map")
    ny, nx = surface.shape
    ys = np.rint(np.linspace(0, ny - 1, lower.shape[0])).astype(int)
    xs = np.rint(np.linspace(0, nx - 1, lower.shape[1])).astype(int)
    gap = lower[mask] - surface[np.ix_(ys, xs)][mask]
    if not np.isfinite(gap).all():
        raise ValueError("Non-finite heights inside the projected footprint")
    h = (gap - gap.min()) + H0
    density = dg_per_area(h, dG, I_M, T_K, zeta_m, zeta_f, zeta_unit=unit)
    return float(np.sum(density) * dx * dy * 1e-18)


def sei_sphere_on_flat(R_nm, I_M=0.15, dG=None, T_K=298.15, zeta_m=None, zeta_f=None,
                       n=None, *, zeta_unit="V"):
    """球在平面上的数值 SEI，使用与起伏表面相同的投影面积和接触定义。"""
    return sei_sphere_on_surface(R_nm, np.zeros((1, 1)), I_M, dG, T_K, zeta_m, zeta_f,
                                 n, zeta_unit=zeta_unit)


def lipss_field(period_nm, depth_nm, size_nm=2000.0, n=400, angle_deg=0.0):
    """解析 LIPSS: z = (depth/2) sin(2πx/Λ)  (与论文 Eq.5 同形)."""
    ax = np.linspace(0, size_nm, n)
    X, Y = np.meshgrid(ax, ax)
    th = np.radians(angle_deg)
    u = X * np.cos(th) + Y * np.sin(th)
    Z = (depth_nm / 2.0) * np.sin(2 * np.pi * u / period_nm)
    return Z


def sei_rod_on_surface(R_rod_nm, length_nm, surf_z, I_M=0.15, dG=None, T_K=298.15,
                       zeta_m=None, zeta_f=None, n_per_sphere=None, *, zeta_unit="V"):
    """Rigid capsule along x. surf_z spans length_nm × diameter, in nm.

    n_per_sphere is the number of grid points across the diameter. The two
    ends and the cylindrical section occupy disjoint parts of one projection.
    This replaces the overlapping, independently positioned chain of spheres.
    """
    if dG is None:
        raise ValueError("需要 dG")
    r = R_rod_nm
    n = _grid_size(r, n_per_sphere)
    if not np.isfinite(length_nm) or length_nm < 2 * r:
        raise ValueError("Expected length >= diameter")
    half = length_nm / 2
    x = np.linspace(-half, half, round((n - 1) * half / r) + 1)
    y = np.linspace(-r, r, n)
    axial = np.maximum(np.abs(x) - (half - r), 0.)
    r2 = axial**2 + y[:, None]**2
    mask = r2 <= r**2
    lower = -np.sqrt(np.maximum(0., r**2 - r2))
    return _projected_integral(lower, mask, x[1] - x[0], y[1] - y[0], surf_z, dG, I_M, T_K,
                               zeta_m, zeta_f, zeta_unit)


__all__ = ["dg_per_area", "sei_sphere_on_surface", "sei_sphere_on_flat",
           "lipss_field", "sei_rod_on_surface", "sphere_lower"]
