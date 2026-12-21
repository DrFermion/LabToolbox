# -*- coding: utf-8 -*-
"""LIVE/DEAD counting-visualizer — shared detection / encoding helpers.

Counting rule (same as the delivered clump-split recount):
  * threshold  = histogram mode of the channel + bg_offset (default 40)
  * 8-connected regions of 3–500 px  → one object each
  * regions > 500 px                → replaced by the number of ImageJ
    Find Maxima peaks (prominence 40) that fall inside them
"""
from __future__ import annotations

import base64
import csv
import io
import os
import re

import numpy as np
from scipy import ndimage as ndi

try:  # optional: clump outlines are cosmetic
    import cv2
except Exception:  # noqa: BLE001
    cv2 = None

try:
    import tifffile
except Exception:  # noqa: BLE001
    tifffile = None


# --------------------------------------------------------------------------- #
# csv / coords helpers
# --------------------------------------------------------------------------- #
def read_csv_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def read_coords(path):
    """ImageJ Find Maxima peak coordinates: lines ``name,x,y`` (name e.g. '3-g1.tif').

    Returns ``{filename: [(x, y), ...]}``.
    """
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            q = line.strip().split(",")
            if len(q) == 3 and q[0].lower().endswith((".tif", ".tiff")):
                try:
                    out.setdefault(q[0], []).append((float(q[1]), float(q[2])))
                except ValueError:
                    pass
    return out


def short_token(tok):
    """Time-folder token → the short prefix used in staged ImageJ files.

    '3h' → '3' (same convention as the recount staging `{short}-{ch}{num}.tif`).
    """
    t = str(tok).strip()
    if t.lower().endswith("h"):
        t = t[:-1]
    return re.sub(r"[^0-9A-Za-z]+", "", t) or t


def peaks_lookup(coords, tok, num, ch):
    """Look a field's peak list up under the naming variants seen in the wild."""
    if not coords:
        return []
    short = short_token(tok)
    keys = (
        f"{short}-{ch}{num}.tif",
        f"{short}-{ch}{num}.tiff",
        f"{tok}-{ch}{num}.tif",
        f"{tok}-{ch}{num}.tiff",
        f"{ch}{num}.tif",
        f"{ch}{num}.tiff",
        f"{tok}/{ch}{num}.tif",
        f"{tok}/{ch}{num}.tiff",
    )
    for k in keys:
        if k in coords:
            return coords[k]
    return []


def parse_time_h(tok):
    """'3h' → 3.0 ; non-numeric tokens → None."""
    m = re.search(r"(\d+(?:\.\d+)?)", str(tok))
    return float(m.group(1)) if m else None


def time_label(tok):
    """'3h' → '3 h' ; anything else unchanged."""
    t = str(tok).strip()
    if t.lower().endswith("h"):
        return t[:-1].strip() + " h"
    return t


# --------------------------------------------------------------------------- #
# channel detection — split into the same stages the live display shows
# --------------------------------------------------------------------------- #
def threshold_mask(img, bg_offset=40):
    """(bg, th, mask): histogram-mode background + offset → binary mask."""
    bg = int(np.bincount(img.ravel()).argmax())
    th = bg + int(bg_offset)
    return bg, th, img >= th


def label_regions(mask, minpx=3, maxpx=500):
    """8-connected labelling → (lab, sz, small_ids, big_ids)."""
    lab, n = ndi.label(mask, structure=np.ones((3, 3), dtype=np.uint8))
    sz = np.bincount(lab.ravel())
    if sz.size < n + 1:
        sz = np.pad(sz, (0, n + 1 - sz.size))
    sz = sz.copy()
    sz[0] = 0
    small_ids = np.nonzero((sz >= minpx) & (sz <= maxpx))[0]
    big_ids = np.nonzero(sz > maxpx)[0]
    return lab, sz, small_ids, big_ids


def region_markers(lab, sz, small_ids, big_ids, shape):
    """Centroids of 3–500 px regions (+ clump outlines of >500 px regions)."""
    h, w = shape[:2]
    markers = []
    if len(small_ids):
        flat = lab.ravel()
        ys, xs = np.indices((h, w))
        sum_y = np.bincount(flat, weights=ys.ravel().astype(np.float64), minlength=len(sz))
        sum_x = np.bincount(flat, weights=xs.ravel().astype(np.float64), minlength=len(sz))
        cy = sum_y[small_ids] / sz[small_ids]
        cx = sum_x[small_ids] / sz[small_ids]
        for k, i in enumerate(small_ids):
            markers.append([round(float(cx[k]), 1), round(float(cy[k]), 1), int(sz[i]), 0])
    clumps = []
    if len(big_ids) and cv2 is not None:
        bm = np.isin(lab, big_ids).astype(np.uint8)
        cnts, _ = cv2.findContours(bm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            ap = cv2.approxPolyDP(c, 2.0, True).reshape(-1, 2)
            if len(ap) >= 3:
                clumps.append([int(v) for pt in ap for v in pt])
    return markers, clumps


def peak_markers(img, lab, big_ids, pts):
    """Find-Maxima peaks that fall inside a >500 px region → k=1 markers."""
    h, w = img.shape
    big_set = set(big_ids.tolist()) if len(big_ids) else set()
    out = []
    if not big_set:
        return out
    for x, y in pts:
        yy = min(max(int(round(y)), 0), h - 1)
        xx = min(max(int(round(x)), 0), w - 1)
        li = int(lab[yy, xx])
        if li in big_set:
            out.append([round(float(x), 1), round(float(y), 1), int(img[yy, xx]), 1])
    return out


def channel_objects(img, pts, minpx=3, maxpx=500, bg_offset=40):
    """All stages at once: 8-connected regions + clump-split peaks for one channel.

    Returns dict(bg, th, n_small, n_big, n_peak, markers, clumps, count).

    markers: ``[x, y, a, k]`` — k=0 → region of 3–500 px (a = area px),
             k=1 → Find-Maxima peak inside a >500 px region (a = grey value there).
    clumps : list of outer contour polygons (flat ``[x0, y0, x1, y1, ...]``) of the
             >500 px regions (approxPolyDP eps = 2 px); empty if OpenCV is absent.
    """
    bg, th, mask = threshold_mask(img, bg_offset)
    lab, sz, small_ids, big_ids = label_regions(mask, minpx, maxpx)
    small_mk, clumps = region_markers(lab, sz, small_ids, big_ids, img.shape)
    peaks = peak_markers(img, lab, big_ids, pts)
    return dict(bg=bg, th=th, n_small=int(len(small_ids)), n_big=int(len(big_ids)),
                n_peak=int(len(peaks)), markers=small_mk + peaks, clumps=clumps,
                count=len(small_mk) + len(peaks))


# --------------------------------------------------------------------------- #
# image encoding (tinted webp data-URI for the browser)
# --------------------------------------------------------------------------- #
def tint_rgb(img, kind, gamma=0.60):
    """Grey fluorescence channel → RGB tinted image (green = SYTO 9, red = PI)."""
    v = img.astype(np.float32) / 255.0
    v = np.power(v, gamma) * 255.0
    rgb = np.empty(img.shape + (3,), dtype=np.uint8)
    if kind == "g":
        rgb[..., 0] = np.clip(v * 0.18, 0, 255).astype(np.uint8)
        rgb[..., 1] = np.clip(v * 1.00, 0, 255).astype(np.uint8)
        rgb[..., 2] = np.clip(v * 0.42, 0, 255).astype(np.uint8)
    else:
        rgb[..., 0] = np.clip(v * 1.00, 0, 255).astype(np.uint8)
        rgb[..., 1] = np.clip(v * 0.16, 0, 255).astype(np.uint8)
        rgb[..., 2] = np.clip(v * 0.30, 0, 255).astype(np.uint8)
    return rgb


def tint_webp_datauri(img, kind, out_w, out_h, gamma=0.60, quality=86):
    """Tinted channel → downscaled WebP data URI (needs Pillow)."""
    from PIL import Image
    rgb = tint_rgb(img, kind, gamma)
    im = Image.fromarray(rgb)
    if (im.width, im.height) != (out_w, out_h):
        im = im.resize((out_w, out_h), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=quality, method=4)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def read_channel(path, channel):
    """Read one channel of a (RGB) TIFF; grayscale files are returned unchanged."""
    if tifffile is None:
        raise RuntimeError("tifffile is required to read TIFF images")
    arr = tifffile.imread(path)
    if arr.ndim == 3:
        return arr[..., int(channel)]
    return arr


# --------------------------------------------------------------------------- #
# dataset discovery
# --------------------------------------------------------------------------- #
_FIELD_RE = re.compile(r"^([gr])(\d+)\.tiff?$", re.I)


def discover_fields(repdir):
    """Scan ``<repdir>/<time>/[gr]<num>.tif`` → ordered list of field dicts.

    Returns ``[{tp, tok, field, g_image, r_image, time_h, time_label}]`` sorted by
    (time_h, field).  Time folders without numeric prefix sort after numeric ones.
    """
    repdir = os.path.abspath(repdir)
    per_tok = {}
    for entry in sorted(os.listdir(repdir)):
        d = os.path.join(repdir, entry)
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            m = _FIELD_RE.match(fn)
            if m:
                per_tok.setdefault(entry, {}).setdefault(int(m.group(2)), set()).add(m.group(1).lower())
    out = []
    for tok, fields in per_tok.items():
        th = parse_time_h(tok)
        for num in sorted(fields):
            chans = fields[num]
            if "g" not in chans or "r" not in chans:
                continue
            out.append(dict(tp=tok, tok=tok, field=num, time_h=th, time_label=time_label(tok),
                            g_image=f"{tok}/g{num}.tif", r_image=f"{tok}/r{num}.tif"))
    out.sort(key=lambda r: (r["time_h"] if r["time_h"] is not None else 1e9, r["field"]))
    return out
