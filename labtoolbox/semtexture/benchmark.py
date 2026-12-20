"""Data contracts shared by the SEM multi-method scripts."""
import csv
import json
import os
from collections import Counter
from pathlib import Path, PureWindowsPath

import numpy as np


# How many components below the corresponding image root identify a field?
_FIELD_DEPTH = {"515nm_LIPSS": 1, "650nm_LIPSS": 2, "650nm_NP": 3}


def image_directories():
    """Use the same configurable image root in both benchmark stages."""
    root = Path(os.environ.get("LABTOOLBOX_SEM_ROOT", "."))
    return {group: os.environ.get("LABTOOLBOX_SEM_" + group.upper()) or str(root / group)
            for group in _FIELD_DEPTH}


def dataset_identity(path, group):
    """Return (coupon, portable field key), retaining the acquisition subfolder."""
    depth = _FIELD_DEPTH[group]
    source = PureWindowsPath(path)  # accepts either separator
    components = source.parts[-depth:]
    if len(components) != depth or any(p in (source.anchor, ".", "..") for p in components):
        raise ValueError(f"Incomplete field path for {group}: {path}")
    return (components[0] if depth > 1 else ""), "/".join(components)


def read_fields(out):
    """Reject ambiguous old exports rather than silently combining coupons."""
    with (Path(out) / "per_image.csv").open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    seen = set()
    for row in rows:
        key = row["group"], row["field"]
        coupon, field = dataset_identity(row["field"], row["group"])
        if key in seen or row["field"] != field or (coupon and row["coupon"] != coupon):
            raise ValueError(f"Ambiguous field {key}; regenerate the stage-1 tables")
        if not row.get("tile_px") or int(row["n_tiles"]) < 1:
            raise ValueError(f"Missing valid windows or tile size for {key}; regenerate stage 1")
        if row["image"] != field.rsplit("/", 1)[-1]:
            raise ValueError(f"Inconsistent image for {key}")
        seen.add(key)
    if not rows:
        raise ValueError("No SEM fields")
    return rows


def read_tables(out):
    """Verify both tables together before either the figure or Word stage runs."""
    per = read_fields(out)
    index = {(r["group"], r["field"]): r for r in per}
    coordinates, counts, classes = set(), Counter(), Counter()
    with (Path(out) / "tiles_metrics.csv").open(encoding="utf-8-sig", newline="") as fh:
        tiles = list(csv.DictReader(fh))
    for tile in tiles:
        key = tile["group"], tile["field"]
        row = index.get(key)
        if not row or any(row[k] != tile[k] for k in ("image", "coupon", "tile_px")):
            raise ValueError(f"Unknown field or inconsistent tile metadata: {key}")
        loc = key, int(tile["y0"]), int(tile["x0"])
        if min(loc[1:]) < 0 or loc in coordinates:
            raise ValueError(f"Invalid or duplicate tile: {loc}")
        coordinates.add(loc)
        counts[key] += 1
        for i in range(1, 7):
            label = int(tile[f"class_S{i}"])
            if label not in (0, 1, 2):
                raise ValueError(f"Invalid class for {loc}, S{i}")
            classes[key, i, label] += 1
    for key, row in index.items():
        if counts[key] != int(row["n_tiles"]):
            raise ValueError(f"Inconsistent window count for {key}")
        for i in range(1, 7):
            for label, colour in enumerate(("red", "yellow", "green")):
                value = float(row[f"S{i}_{colour}"])
                if not np.isclose(value, classes[key, i, label] / counts[key], rtol=0, atol=1e-10):
                    raise ValueError(f"Inconsistent S{i} fraction for {key}")
    with (Path(out) / "calibration.json").open(encoding="utf-8") as fh:
        calib = json.load(fh)
    return tiles, per, calib


def spearman(a, b):
    """Spearman correlation with average ranks; constant vectors have no rank order."""
    from scipy.stats import spearmanr

    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if x.ndim != 1 or x.shape != y.shape:
        raise ValueError("Expected two vectors of equal length")
    if len(x) < 2 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return float("nan")
    return float(spearmanr(x, y).statistic)
