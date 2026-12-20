"""Probe-liquid data and checked inputs shared by OWRK and vOCG."""
import math
from numbers import Real

# (LW, acid, base) in mJ/m². These are vOCG parameters, not independent OWRK data.
PROBE_LIQUIDS = {
    "water": (21.8, 25.5, 25.5),
    "diiodomethane": (50.8, 0.0, 0.0),
    "formamide": (39.0, 2.28, 39.6),
    "glycerol": (34.0, 3.92, 57.4),
    "ethylene_glycol": (29.0, 1.92, 47.0),
}


def liquid_params(name):
    try:
        return PROBE_LIQUIDS[name]
    except KeyError:
        raise ValueError(f"未知液体: {name}, 可选: {list(PROBE_LIQUIDS)}") from None


def angle_radians(value):
    if not isinstance(value, Real) or isinstance(value, bool) or not 0 <= value <= 180:
        raise ValueError(f"接触角必须是 0–180° 之间的有限数值: {value!r}")
    return math.radians(value)


def polar_component(probe):
    """Polar remainder under this table's convention: total minus LW."""
    return 2 * math.sqrt(probe[1] * probe[2])


def check_components(*components):
    if any(not math.isfinite(x) or x < 0 for x in components):
        raise ValueError("表面能分量必须为非负有限数值")
