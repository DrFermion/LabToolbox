# -*- coding: utf-8 -*-
"""fumehood20_common.py — strict shared loaders for the fumehood20 pipeline
(exclusion registry, saved ImageJ peak files, verification tables).

Any missing/duplicated/inconsistent input raises; no silent defaults.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import statistics

import numpy as np
import pandas as pd

ORDER = ['3h', '5h', '7h']
EXPECTED_EXCLUSIONS = {('3h', 3), ('5h', 6)}
IMG_SHAPE = (1040, 1392)  # rows, cols


def load_exclusions(path: str, expected=EXPECTED_EXCLUSIONS) -> set:
    """Strictly load the repeat-2 exclusion registry and return {(time, field)}."""
    if not path or not os.path.exists(path):
        raise FileNotFoundError(f'exclusion registry missing: {path}')
    ex = pd.read_csv(path)
    for col in ('level', 'repeat', 'time', 'field'):
        if col not in ex.columns:
            raise ValueError(f'exclusion registry missing column {col!r}: {path}')
    cell = ex[ex['level'].astype(str).str.strip().str.lower() == 'cell']
    if len(cell) != len(expected):
        raise ValueError(f'exclusion registry: expected {len(expected)} cell rows, got {len(cell)}')
    out = set()
    for _, r in cell.iterrows():
        rep = str(r['repeat']).strip().lower().replace(' ', '')
        if rep not in ('repeat2',):
            raise ValueError(f'exclusion row repeat must be repeat 2, got {r["repeat"]!r}')
        t = str(r['time']).strip()
        if t not in ORDER:
            raise ValueError(f'exclusion row time invalid: {r["time"]!r}')
        fv = r['field']
        if pd.isna(fv):
            raise ValueError('exclusion row field is empty')
        fs = str(fv).strip()
        if not re.fullmatch(r'\d+', fs):
            raise ValueError(f'exclusion row field must be an integer: {fv!r}')
        key = (t, int(fs))
        if key in out:
            raise ValueError(f'duplicate exclusion key: {key}')
        out.add(key)
    if out != set(expected):
        raise ValueError(f'exclusion registry mismatch: got {sorted(out)}, expected {sorted(expected)}')
    return out


def load_saved_peaks(mirror: str, ch: str, prom: int, expected_images, shape=IMG_SHAPE):
    """Load ImageJ peak coordinates and validate against completion record + image bounds.

    Returns (points dict {image_name: [(x, y), ...]}, counts dict {image_name: n}).
    Missing completion record, missing/extra images, malformed rows, non-finite or
    out-of-bounds coordinates or coordinate counts != recorded counts all raise.
    """
    expected = set(expected_images)
    cpath = os.path.join(mirror, f'_maxcoords_{ch}_{prom}.csv.counts.txt')
    opath = os.path.join(mirror, f'_maxcoords_{ch}_{prom}.csv')
    if not os.path.exists(cpath):
        raise FileNotFoundError(f'completion record missing: {cpath}')
    counts = {}
    with open(cpath, encoding='utf-8') as fh:
        for ln in fh:
            if not ln.strip():
                continue
            q = ln.rstrip('\n').split('\t')
            if len(q) != 2:
                raise ValueError(f'malformed completion record line: {ln!r} ({cpath})')
            n_txt, name = q[0].strip(), q[1].strip()
            if not re.fullmatch(r'\d+', n_txt):
                raise ValueError(f'bad completion count: {ln!r}')
            if not name:
                raise ValueError(f'empty image name in completion record: {cpath}')
            if name in counts:
                raise ValueError(f'duplicate image in completion record: {name}')
            counts[name] = int(n_txt)
    if set(counts) != expected:
        miss = sorted(expected - set(counts))[:5]
        extra = sorted(set(counts) - expected)[:5]
        raise ValueError(f'completion image set mismatch for {ch}/{prom}: missing={miss}, extra={extra}')
    H, W = int(shape[0]), int(shape[1])
    pts = {k: [] for k in counts}
    if os.path.exists(opath):
        with open(opath, encoding='utf-8') as fh:
            for ln in fh:
                if not ln.strip():
                    continue
                q = ln.strip().split(',')
                if len(q) != 3 or not q[0].lower().endswith('.tif'):
                    raise ValueError(f'malformed saved peak row: {ln!r} ({opath})')
                name = q[0].strip()
                if name not in counts:
                    raise ValueError(f'saved peaks reference unexpected image {name} ({opath})')
                try:
                    x, y = float(q[1]), float(q[2])
                except ValueError as exc:
                    raise ValueError(f'non-numeric coordinate: {ln!r}') from exc
                if not (np.isfinite(x) and np.isfinite(y)):
                    raise ValueError(f'non-finite coordinate for {name}: ({x}, {y})')
                if x < 0 or x > W - 1 or y < 0 or y > H - 1:
                    raise ValueError(f'coordinate out of bounds ({W}x{H}) for {name}: ({x}, {y})')
                pts[name].append((x, y))
    for name, n in counts.items():
        if len(pts.get(name, [])) != n:
            raise ValueError(f'coordinate rows ({len(pts.get(name, []))}) != completion record ({n}) for {name}')
    return pts, counts


def _int_value(v, label: str, minimum: int = 0) -> int:
    """Strict finite integral number -> int (no truncation of fractions)."""
    if isinstance(v, (bool, np.bool_)):
        raise ValueError(f'{label} must be numeric, got boolean {v!r}')
    try:
        x = float(v)
    except Exception as exc:
        raise ValueError(f'{label} must be numeric, got {v!r}') from exc
    if not np.isfinite(x):
        raise ValueError(f'{label} must be finite, got {v!r}')
    if not x.is_integer():
        raise ValueError(f'{label} must be integral, got {v!r}')
    iv = int(x)
    if iv < minimum:
        raise ValueError(f'{label} must be >= {minimum}, got {v!r}')
    return iv


def validate_raw_counts_table(raw: pd.DataFrame, expected_rows: int | None = None,
                              minpx: int = 20) -> pd.DataFrame:
    """Validate a per-field raw count table before any key/count conversion."""
    req = ['time', 'field', 'g_image', 'r_image', f'g_small_{minpx}_500', f'r_small_{minpx}_500']
    missing = [c for c in req if c not in raw.columns]
    if missing:
        raise ValueError(f'raw count table missing columns: {missing}')
    if expected_rows is not None and len(raw) != expected_rows:
        raise ValueError(f'raw count table rows {len(raw)} != expected {expected_rows}')
    if len(raw) == 0:
        raise ValueError('raw count table is empty')
    count_cols = [c for c in raw.columns
                  if c in ('field', 'live', 'dead', 'total')
                  or c.startswith(('g_small_', 'r_small_', 'g_max_in_big_', 'r_max_in_big_',
                                   'g_maxima_', 'r_maxima_', 'g_hybrid_', 'r_hybrid_',
                                   'g_big_', 'r_big_', 'g_total_', 'r_total_'))]
    for c in count_cols:
        for ix, v in raw[c].items():
            _int_value(v, f'raw {c} (row {ix})', minimum=1 if c == 'field' else 0)
    keys = []
    for ix, r in raw.iterrows():
        t = str(r['time']).strip()
        if t not in ORDER:
            raise ValueError(f'raw time invalid at row {ix}: {r["time"]!r}')
        f = _int_value(r['field'], f'raw field (row {ix})', minimum=1)
        for col in ('g_image', 'r_image'):
            if not isinstance(r[col], str) or not str(r[col]).strip():
                raise ValueError(f'raw {col} empty at row {ix}')
        keys.append((t, f))
    if len(set(keys)) != len(keys):
        raise ValueError('raw count table has duplicate (time, field) keys')
    return raw


def expected_image_keys(raw: pd.DataFrame, ch: str):
    """Image map keys used by the ImageJ exports: e.g. '3-g1.tif' for 3h field 1 green."""
    return [f'{str(r.time).strip()[0]}-{ch}{_int_value(r.field, "raw field", 1)}.tif' for _, r in raw.iterrows()]


def check_verification(path: str, raw: pd.DataFrame, minpx: int = 20, expected_rows: int | None = None) -> pd.DataFrame:
    """Validate a verify_region_counts_cv2.csv against the raw count table.

    Requires: raw table valid (unique keys, integral finite counts, expected cardinality);
    exactly one verification row per expected (time, field, channel); strict integral
    (non-truncated) fields and counts; exact True match flags; region_ref == region_cv2;
    both equal the keyed raw small-region count; and image path agreement.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f'verification table missing: {path}')
    validate_raw_counts_table(raw, expected_rows=(None if expected_rows is None else expected_rows // 2),
                              minpx=minpx)
    v = pd.read_csv(path)
    req = {'time', 'field', 'channel', 'image', 'region_ref', 'region_cv2', 'match'}
    if not req.issubset(v.columns):
        raise ValueError(f'verification table missing columns: {sorted(req - set(v.columns))}')
    raw_map = {}
    for ix, r in raw.iterrows():
        t = str(r['time']).strip()
        f = _int_value(r['field'], f'raw field (row {ix})', minimum=1)
        raw_map[(t, f, 'g')] = (str(r['g_image']).strip(),
                                _int_value(r[f'g_small_{minpx}_500'], f'raw g_small at row {ix}', 0))
        raw_map[(t, f, 'r')] = (str(r['r_image']).strip(),
                                _int_value(r[f'r_small_{minpx}_500'], f'raw r_small at row {ix}', 0))
    exp_rows = len(raw_map) if expected_rows is None else expected_rows
    if len(v) != exp_rows:
        raise ValueError(f'verification table rows {len(v)} != expected {exp_rows}')
    parsed = []
    for ix, r in v.iterrows():
        t = str(r['time']).strip()
        if t not in ORDER:
            raise ValueError(f'verification time invalid at row {ix}: {r["time"]!r}')
        f = _int_value(r['field'], f'verification field (row {ix})', minimum=1)
        ch = str(r['channel']).strip()
        if ch not in ('g', 'r'):
            raise ValueError(f'verification channel invalid at row {ix}: {r["channel"]!r}')
        img = str(r['image']).strip()
        if not img:
            raise ValueError(f'verification image empty at row {ix}')
        rr = _int_value(r['region_ref'], f'verification region_ref (row {ix})', minimum=0)
        rc = _int_value(r['region_cv2'], f'verification region_cv2 (row {ix})', minimum=0)
        mv = r['match']
        if isinstance(mv, (bool, np.bool_)):
            is_true = bool(mv) is True
        else:
            is_true = (not pd.isna(mv)) and str(mv).strip().lower() == 'true'
        if not is_true:
            raise ValueError(f'verification match not True for {(t, f, ch)}: {mv!r}')
        parsed.append((ix, t, f, ch, img, rr, rc))
    got_keys = [(t, f, ch) for _, t, f, ch, *_ in parsed]
    if len(set(got_keys)) != len(got_keys):
        raise ValueError('verification table has duplicate (time, field, channel) keys')
    if set(got_keys) != set(raw_map):
        raise ValueError('verification table keys do not match expected images')
    for ix, t, f, ch, img, rr, rc in parsed:
        k = (t, f, ch)
        img_exp, small_exp = raw_map[k]
        if img != img_exp:
            raise ValueError(f'verification image mismatch for {k}: {img!r} vs {img_exp!r}')
        if rr != rc:
            raise ValueError(f'verification ref/cv2 disagree for {k}: {rr} vs {rc}')
        if rr != small_exp:
            raise ValueError(f'verification ref disagrees with raw small-region count for {k}: {rr} vs {small_exp}')
    return v


def verify_region_counts(raw: pd.DataFrame, repdir: str, rep_label: str, minpx: int = 20,
                         expected_rows: int | None = None) -> pd.DataFrame:
    """Independently recount 20-500 px 8-connected regions with OpenCV from the raw TIFFs."""
    import cv2
    import tifffile
    validate_raw_counts_table(raw, expected_rows=expected_rows, minpx=minpx)
    rows = []
    for ix, r in raw.iterrows():
        t = str(r['time']).strip()
        f = _int_value(r['field'], f'raw field (row {ix})', minimum=1)
        for ch, col, refcol in (('g', 'g_image', f'g_small_{minpx}_500'),
                                ('r', 'r_image', f'r_small_{minpx}_500')):
            ref = _int_value(r[refcol], f'raw {refcol} (row {ix})', 0)
            im = tifffile.imread(os.path.join(repdir, str(r[col])))
            c = im[..., 1 if ch == 'g' else 0]
            bg = int(np.bincount(c.ravel()).argmax())
            mask = (c >= bg + 40).astype(np.uint8)
            n, _, st, _ = cv2.connectedComponentsWithStats(mask, 8)
            areas = st[1:, cv2.CC_STAT_AREA]
            cv_n = int(((areas >= minpx) & (areas <= 500)).sum())
            rows.append(dict(time=t, field=f, channel=ch,
                             image=str(r[col]), region_ref=ref, region_cv2=cv_n, match=bool(ref == cv_n)))
    v = pd.DataFrame(rows)
    return v


# -----------------------------------------------------------------------------
# Session 2026-12-21: vision-assisted >500 px annotation table (Option 1 primary)
# -----------------------------------------------------------------------------
DS_ROOT = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
           'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
           'LIVE-DEAD_316L-control-fumehood-20min_20261218')
BIG_VISION_PKG = os.path.join(DS_ROOT, 'fumehood20_big_region_vision_20261221')
BIG_VISION_CSV = os.path.join(BIG_VISION_PKG, 'fumehood20_big_region_vision_annotations_20261221.csv')
BIG_VISION_RESP_CSV = os.path.join(BIG_VISION_PKG, 'fumehood20_big_region_vision_responses_20261221.csv')
BIG_SUPER = ('resolved', 'dense_aggregate', 'artifact', 'uncertain')
BIG_REQ_COLS = ['repeat', 'time', 'field', 'channel', 'label', 'area_px', 'n_peaks_p40',
                'vision_votes_class', 'vision_votes_count', 'consensus_superclass',
                'consensus_class', 'resolved_count_final', 'primary_contribution',
                'option2_contribution', 'option3_contribution', 'crop_file', 'crop_sha256']


def _rep_key(v) -> str:
    s = str(v).strip().lower().replace(' ', '').replace('_', '')
    if s in ('repeat1', '1', 'r1'):
        return 'repeat1'
    if s in ('repeat2', '2', 'r2'):
        return 'repeat2'
    raise ValueError(f'bad repeat label: {v!r}')


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _consensus_from_strings(votes_cls: str, votes_cnt: str) -> dict:
    """Recompute the deterministic super-class consensus from stored vote strings."""
    classes = [c.strip().upper() for c in str(votes_cls).split('|')]
    counts_s = [c.strip() for c in str(votes_cnt).split('|')]
    if len(classes) != len(counts_s) or not classes:
        raise ValueError(f'votes class/count length mismatch: {votes_cls!r} vs {votes_cnt!r}')
    sup_map = {'A': 'resolved', 'F': 'resolved', 'E': 'dense_aggregate',
               'B': 'artifact', 'C': 'artifact', 'D': 'artifact', 'G': 'uncertain'}
    if any(c not in sup_map for c in classes):
        raise ValueError(f'bad vote class in {votes_cls!r}')
    if any(c not in '+0123456789' for c in ''.join(counts_s)):
        raise ValueError(f'bad vote count characters in {votes_cnt!r}')
    cntv = [int(c) if c != '' else None for c in counts_s]
    if any(v is None or v < 0 for v in cntv):
        raise ValueError(f'bad vote counts in {votes_cnt!r}')
    supers = [sup_map[c] for c in classes]
    freq = {k: supers.count(k) for k in set(supers)}
    best = max(freq.values())
    winners = [k for k, v in freq.items() if v == best]
    cons = winners[0] if (best >= 2 and len(winners) == 1) else 'uncertain'
    if cons == 'resolved':
        vals = [v for c, v in zip(classes, cntv) if c in ('A', 'F')]
        rc = int(math.floor(float(statistics.median(vals)) + 0.5))
    else:
        rc = 0
    return {'superclass': cons, 'resolved': rc}


def load_big_region_annotations(path: str | None = None, verify_crops: bool = True) -> pd.DataFrame:
    """Strictly load and cross-validate the frozen >500 px Flash-vision annotation table.

    Validates unique component keys, integral finite counts, super-class/count relationships
    (primary / option2 / option3 from consensus and legacy p40), the vote-derived consensus
    (majority super-class and supporting A/F median half-up), and — by default — the actual
    SHA-256 of every crop PNG against the stored digest.
    """
    path = path or BIG_VISION_CSV
    if not os.path.exists(path):
        raise FileNotFoundError(f'big-region vision annotation table missing: {path}')
    d = pd.read_csv(path)
    missing = [c for c in BIG_REQ_COLS if c not in d.columns]
    if missing:
        raise ValueError(f'big-region annotation table missing columns: {missing}')
    if len(d) == 0:
        raise ValueError('big-region annotation table is empty')
    crops_dir = os.path.join(os.path.dirname(os.path.abspath(path)), 'crops')
    out_keys = []
    for ix, r in d.iterrows():
        rep = _rep_key(r['repeat'])
        t = str(r['time']).strip()
        if t not in ORDER:
            raise ValueError(f'annotation time invalid row {ix}: {r["time"]!r}')
        fld = _int_value(r['field'], f'annotation field row {ix}', 1)
        ch = str(r['channel']).strip()
        if ch not in ('g', 'r'):
            raise ValueError(f'annotation channel invalid row {ix}: {r["channel"]!r}')
        lab = _int_value(r['label'], f'annotation label row {ix}', 1)
        area = _int_value(r['area_px'], f'annotation area_px row {ix}', 1)
        if area <= 500:
            raise ValueError(f'annotation area_px must be >500 at row {ix}: {area}')
        pk = _int_value(r['n_peaks_p40'], f'annotation n_peaks_p40 row {ix}', 0)
        sup = str(r['consensus_superclass']).strip()
        if sup not in BIG_SUPER:
            raise ValueError(f'annotation superclass invalid row {ix}: {sup!r}')
        vals = {}
        for col in ('resolved_count_final', 'primary_contribution', 'option2_contribution', 'option3_contribution'):
            vals[col] = _int_value(r[col], f'annotation {col} row {ix}', 0)
        cons = _consensus_from_strings(r['vision_votes_class'], r['vision_votes_count'])
        if cons['superclass'] != sup:
            raise ValueError(f'annotation superclass disagrees with votes at row {ix}: {sup!r} vs {cons["superclass"]!r}')
        if cons['resolved'] != vals['resolved_count_final']:
            raise ValueError(f'annotation resolved_count_final disagrees with votes at row {ix}: '
                             f'{vals["resolved_count_final"]} vs {cons["resolved"]}')
        exp_primary = vals['resolved_count_final'] if sup == 'resolved' else 0
        exp_o2 = vals['resolved_count_final'] if sup == 'resolved' else (pk if sup == 'dense_aggregate' else 0)
        exp_o3 = pk if sup in ('resolved', 'dense_aggregate') else 0
        if vals['primary_contribution'] != exp_primary:
            raise ValueError(f'annotation primary_contribution inconsistent at row {ix}: '
                             f'{vals["primary_contribution"]} vs {exp_primary}')
        if vals['option2_contribution'] != exp_o2 or vals['option3_contribution'] != exp_o3:
            raise ValueError(f'annotation option2/3 inconsistent at row {ix}')
        rc = str(r['crop_sha256']).strip().lower()
        if len(rc) != 64 or any(c not in '0123456789abcdef' for c in rc):
            raise ValueError(f'annotation crop_sha256 invalid row {ix}: {rc!r}')
        crop_file = str(r['crop_file']).strip()
        if not crop_file or os.path.basename(crop_file) != crop_file:
            raise ValueError(f'annotation crop_file invalid row {ix}: {crop_file!r}')
        if verify_crops:
            cp = os.path.join(crops_dir, crop_file)
            if not os.path.exists(cp):
                raise FileNotFoundError(f'annotation crop missing row {ix}: {cp}')
            if _sha256_file(cp) != rc:
                raise ValueError(f'annotation crop_sha256 mismatch row {ix} ({crop_file}): '
                                 f'{rc} vs {_sha256_file(cp)}')
        out_keys.append((rep, t, fld, ch, lab))
    if len(set(out_keys)) != len(out_keys):
        raise ValueError('big-region annotation table has duplicate component keys')
    d = d.copy()
    d['repeat_key'] = [_rep_key(v) for v in d['repeat']]
    d['field'] = [int(v) for v in d['field']]
    d['label'] = [int(v) for v in d['label']]
    for col in ('area_px', 'n_peaks_p40', 'resolved_count_final', 'primary_contribution',
                'option2_contribution', 'option3_contribution'):
        d[col] = [int(v) for v in d[col]]
    return d


def big_component_annotation_map(ann: pd.DataFrame | None = None) -> dict:
    """Return {(repeat1|repeat2, time, field, channel, label): row dict}."""
    ann = load_big_region_annotations() if ann is None else ann
    out = {}
    for _, r in ann.iterrows():
        key = (_rep_key(r['repeat']), str(r['time']).strip(), int(r['field']), str(r['channel']).strip(), int(r['label']))
        out[key] = r.to_dict()
    return out
