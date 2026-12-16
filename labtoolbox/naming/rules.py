# -*- coding: utf-8 -*-
"""Deterministic (offline) folder / file name parsing for the naming assistant.

The rule engine is the first step of the naming pipeline: it is free, instant
and reproducible, and it covers the conventions actually used in the lab:

* LIVE/DEAD fluorescence pairs    ``1-g1.tif`` / ``1-r1.tif``, ``c-g3.tif``
* route suffixes                  ``3.5dry-g1.tif``, ``5hdry-r1.tif``
* layered folders                 ``E.coli/repeat 1/3h/1-g1.tif``
* single-green series             ``515-singlegreen/E.coli/repeat 1/24h/1-1.tif``
* typo'd / irregular names        ``5h-r1.tif`` (red channel of field 1)

Anything the rules cannot classify with sufficient confidence is returned with
low ``confidence`` and a ``note``; the planner then optionally asks a language
model (or the user) only for those rows.
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Tuple

from . import schema

# ---------------------------------------------------------------------------
# token patterns / dictionaries
# ---------------------------------------------------------------------------

_IMG_EXTS = (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp")

# channel + field suffix at the end of the stem: "1-g2", "c-r1", "5hdry-g1",
# "3.5dry-g1", "field-green3", ...
_CH_SUFFIX = re.compile(
    r"^(?:(?P<pre>.+?)[\-_ ])?(?P<ch>green|red|g|r)(?P<num>\d{1,3})$", re.I)

_TIME_H = re.compile(r"^(\d+(?:\.\d+)?)\s*h(?:rs?|ours?)?(dry|wet|dried)?$", re.I)
_TIME_DEC = re.compile(r"^(\d+\.\d+)(dry|wet|dried)?$", re.I)
_TIME_NUM_ROUTE = re.compile(r"^(\d+)(dry|wet|dried)$", re.I)
_REPEAT_DIR = re.compile(r"^repeat[\s._-]*(\d+)$", re.I)
_REPEAT_TOK = re.compile(r"^(?:repeat|rep)\.?[\s._-]*(\d+)$", re.I)
_AREA_TOK = re.compile(r"^area[\s._-]*(\d+)$", re.I)
_WAVELENGTH = re.compile(r"^\d{3,4}\s*nm$", re.I)
_MAGNIFICATION = re.compile(r"^\d{1,3}(?:x|k)$", re.I)
_DATE_TOKEN = re.compile(r"^\d{4}[.\-_]\d{1,2}[.\-_]\d{1,2}$")
_EXPOSURE = re.compile(r"^\d+(?:\.\d+)?s$", re.I)

_NOISE_WORDS = {
    "processed", "qc", "check", "ck", "tif", "tiff", "img", "image",
    "copy", "new", "old", "raw", "maxproj", "bf", "brightfield",
}

# whole-name conditions (before tokenising, so "E. coli" / "repeat 1" work)
_DIR_SPECIES = {
    "ecoli": "E. coli", "e.coli": "E. coli", "e_coli": "E. coli", "e-coli": "E. coli",
    "saureus": "S. aureus", "s.aureus": "S. aureus", "s_aureus": "S. aureus",
    "paeruginosa": "P. aeruginosa", "p.aeruginosa": "P. aeruginosa",
    "p_aeruginosa": "P. aeruginosa",
}


def _tokens(text: str) -> List[str]:
    text = re.sub(r"[()\[\]{}]", " ", text)
    return [t for t in re.split(r"[\s_\-–—,;]+", text) if t]


def _is_image(fname: str) -> bool:
    return fname.lower().endswith(_IMG_EXTS)


def _species_token(low: str) -> Optional[str]:
    key = low.rstrip(".")
    if key in _DIR_SPECIES:
        return _DIR_SPECIES[key]
    sq = key.replace(".", "").replace("-", "").replace("_", "")
    return _DIR_SPECIES.get(sq)


def _condition_token(low: str) -> Optional[str]:
    if low in ("c", "ctrl", "control", "blank", "polished", "pol"):
        return "Control"
    if low in ("lipss", "l", "ls"):
        return "LIPSS"
    if low in ("nano", "nanopillar", "nanopillars", "np", "pillar"):
        return "Nanopillar"
    m = _AREA_TOK.match(low)
    if m:
        return f"Area {m.group(1)}"
    return None


def _apply_token(state: Dict, tok: str, ints: List[Tuple[str, int]], source: str) -> None:
    """Classify one token and update ``state`` in place."""
    low = tok.lower().strip(".")
    if not low:
        return

    sp = _species_token(low)
    if sp:
        state["species"] = sp
        return

    m = _REPEAT_TOK.match(low)
    if m:
        state["repeat"] = int(m.group(1))
        return

    # time: explicit "3h" / "3.5h", or a decimal "3.5", or "3dry"
    m = _TIME_H.match(low)
    if m:
        state["time_h"] = float(m.group(1))
        if m.group(2):
            state["dry"] = m.group(2).lower() != "wet"
        return
    m = _TIME_NUM_ROUTE.match(low)
    if m:
        state["time_h"] = float(m.group(1))
        state["dry"] = m.group(2).lower() != "wet"
        return
    m = _TIME_DEC.match(low)
    if m:
        v = float(m.group(1))
        if 0 < v <= 240:
            state["time_h"] = v
            if m.group(2):
                state["dry"] = m.group(2).lower() != "wet"
            return

    if low in ("dry", "dried", "airdry", "airdried"):
        state["dry"] = True
        return
    if low in ("wet", "moist"):
        state["dry"] = False
        return

    cond = _condition_token(low)
    if cond:
        state["condition"] = cond
        return

    if low in ("green", "red", "live", "dead"):
        if state["channel"] is None:
            state["channel"] = "g" if low in ("green", "live") else "r"
        return

    if _WAVELENGTH.match(low):
        state["notes"].append(f"λ {tok}")
        return
    if _MAGNIFICATION.match(low):
        state["notes"].append(f"mag {tok}")
        return
    if _DATE_TOKEN.match(low):
        state["notes"].append(f"date {tok}")
        return
    if _EXPOSURE.match(low) or low in _NOISE_WORDS:
        return

    if low.isdigit():
        ints.append((source, int(low)))
        return

    state["notes"].append(f"?{tok}")


def parse_path(rel_path: str) -> Dict:
    """Parse a relative image path (folders + file name) with rules only.

    Returns a dict with keys: species, repeat, time_h, condition, channel,
    field_no, dry, confidence, source ('rule'), note.
    """
    rel_path = rel_path.replace("\\", "/").strip("/")
    parts = [p for p in rel_path.split("/") if p]
    if not parts:
        raise ValueError("empty path")
    fname = parts[-1]
    dirs = parts[:-1]
    stem = os.path.splitext(fname)[0]

    state: Dict = dict(species=None, repeat=None, time_h=None, condition=None,
                       channel=None, field_no=None, dry=None, notes=[])
    ints: List[Tuple[str, int]] = []

    # ---- directory context (shallow -> deep; deeper overrides) -------------
    for d in dirs:
        dl = d.strip()
        low = dl.lower()
        if low in ("repeat", "rep"):
            continue
        m = _REPEAT_DIR.match(low)
        if m:
            state["repeat"] = int(m.group(1))
            continue
        sp = _DIR_SPECIES.get(low) or _species_token(low)
        if sp and " " not in dl:
            state["species"] = sp
            continue
        # time folder like "3h", "24h", "24h-dyeaftercleaning"
        toks = _tokens(dl)
        if toks and _TIME_H.match(toks[0].lower()) and len(toks) >= 1:
            # treat the leading time token and leave any trailing words as notes
            _apply_token(state, toks[0], ints, "dir")
            for t in toks[1:]:
                _apply_token(state, t, ints, "dir")
            continue
        for t in toks:
            _apply_token(state, t, ints, "dir")

    # ---- file stem ----------------------------------------------------------
    m = _CH_SUFFIX.match(stem.strip())
    if m:
        ch_raw = m.group("ch").lower()
        state["channel"] = schema.canonical_channel(ch_raw)
        state["field_no"] = int(m.group("num"))
        pre = m.group("pre") or ""
        pre_toks = _tokens(pre)
        for t in pre_toks:
            _apply_token(state, t, ints, "file")
    else:
        for t in _tokens(stem):
            _apply_token(state, t, ints, "file")

    # ---- bare integers: time vs area/region (context dependent) -----------
    for src, v in ints:
        if src == "file" and state["time_h"] is None and state["condition"] is None \
                and 0 < v <= 72:
            # no explicit time anywhere -> a bare small integer is a time
            # (e.g. "3-g1.tif", "5-r2.tif" in a dataset without time folders)
            state["time_h"] = float(v)
        elif state["condition"] is None:
            state["condition"] = f"Area {v}"
        else:
            state["notes"].append(f"int {v}")

    # ---- confidence ---------------------------------------------------------
    conf = 1.0
    if state["channel"] is None:
        conf -= 0.45
    if state["field_no"] is None:
        conf -= 0.25
    if state["time_h"] is None:
        conf -= 0.10
    if state["condition"] is None:
        conf -= 0.05
    unknown = [n for n in state["notes"] if n.startswith("?")]
    conf -= min(0.60, 0.30 * len(unknown))
    if state["species"] is None:
        conf -= 0.02
    state["confidence"] = round(max(0.05, min(1.0, conf)), 2)
    state["source"] = "rule"
    state["note"] = "; ".join(state.pop("notes"))
    return state


def parse_filename_only(fname: str) -> Dict:
    """Convenience wrapper used by tests: parse a bare file name."""
    return parse_path(fname)
