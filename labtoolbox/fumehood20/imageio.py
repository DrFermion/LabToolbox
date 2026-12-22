# -*- coding: utf-8 -*-
"""Image / repeat-folder helpers shared by the fumehood20 module."""
from __future__ import annotations

import os
import re

import numpy as np
import tifffile

from .constants import ORDER


def read_channel(path, ch):
    """Read one fluorescence channel as uint8 (same convention as the fumehood20 pipeline).

    Parameters
    ----------
    path : str or os.PathLike
        TIFF image (2-D grayscale or multi-channel array where channel preference is
        green=1 for ``ch='g'``, red=0 for ``ch='r'`` when that plane is non-empty;
        otherwise the brightest plane is used).
    ch : {'g', 'r'}
        Logical fluorescence channel.
    """
    a = tifffile.imread(path)
    if a.ndim == 2:
        c = a
    else:
        pref = 1 if ch == "g" else 0
        scores = [int(a[..., i].max()) for i in range(a.shape[-1])]
        c = a[..., pref] if (pref < a.shape[-1] and scores[pref] > 0) else a[..., int(np.argmax(scores))]
    if c.dtype != np.uint8:
        mx = float(c.max())
        c = (np.clip(c.astype(np.float32) * (255.0 / mx), 0, 255).astype(np.uint8)
             if mx > 0 else np.zeros_like(c, np.uint8))
    return np.ascontiguousarray(c)


def repeat_key_from_dir(repdir, default=None):
    """Infer ``repeat1`` / ``repeat2`` from a folder named like 'repeat 1'."""
    base = os.path.basename(os.path.normpath(str(repdir))).lower().replace("_", " ")
    m = re.search(r"repeat\s*(\d+)", base)
    if m:
        return f"repeat{m.group(1)}"
    if default is not None:
        return default
    raise ValueError(f"cannot infer repeat number from folder name: {repdir!r}")


def discover_fields(repdir, order=ORDER):
    """Sorted field numbers discovered across the configured time sub-folders."""
    fields = set()
    for tok in order:
        d = os.path.join(str(repdir), tok)
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            mm = re.match(r"^[gr](\d+)\.tif{1,2}$", fn, re.I)
            if mm:
                fields.add(int(mm.group(1)))
    if not fields:
        raise FileNotFoundError(f"no g<N>.tif / r<N>.tif field images found under {repdir!r}")
    return sorted(fields)


def field_pairs(repdir, order=ORDER, require_both=True):
    """Yield ``(time, field, g_path, r_path)`` in time/field order."""
    for tok in order:
        d = os.path.join(str(repdir), tok)
        if not os.path.isdir(d):
            continue
        nums = set()
        for fn in os.listdir(d):
            mm = re.match(r"^[gr](\d+)\.tif{1,2}$", fn, re.I)
            if mm:
                nums.add(int(mm.group(1)))
        for num in sorted(nums):
            gp = os.path.join(d, f"g{num}.tif")
            rp = os.path.join(d, f"r{num}.tif")
            if not (os.path.isfile(gp) and os.path.isfile(rp)):
                if require_both:
                    raise FileNotFoundError(f"missing g/r pair for {tok} field {num} in {repdir}")
                continue
            yield tok, num, gp, rp
