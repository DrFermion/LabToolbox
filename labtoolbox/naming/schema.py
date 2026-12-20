# -*- coding: utf-8 -*-
"""Canonical filename metadata schema for the LabToolbox naming assistant.

The naming assistant turns arbitrary folder / file names (LIVE/DEAD fluorescence
images, and in future other modalities) into a small, fixed set of fields so the
existing analysis modules can consume the result without relying on a single
hard-coded file name convention.

Only names are ever sent to an optional language model: no pixel data, no file
contents.  Everything returned by a model is validated here before use.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, Optional

# Fields kept per image (plus provenance columns filled by the planner).
FIELDS = ["species", "repeat", "time_h", "condition", "channel", "field_no", "dry"]

CHANNELS = ("g", "r")
CHANNEL_ALIASES = {
    "g": "g", "green": "g", "live": "g", "syto9": "g", "syto": "g",
    "r": "r", "red": "r", "dead": "r", "pi": "r",
}

# Canonical species names (display form) and the variants accepted from
# rules / LLM output.
SPECIES_CANONICAL = ["E. coli", "S. aureus", "P. aeruginosa"]
_SPECIES_LOOKUP = {
    "e. coli": "E. coli", "e.coli": "E. coli", "ecoli": "E. coli", "e coli": "E. coli",
    "e_coli": "E. coli", "e-coli": "E. coli",
    "s. aureus": "S. aureus", "s.aureus": "S. aureus", "saureus": "S. aureus",
    "s aureus": "S. aureus", "s_aureus": "S. aureus", "s-aureus": "S. aureus",
    "p. aeruginosa": "P. aeruginosa", "p.aeruginosa": "P. aeruginosa",
    "paeruginosa": "P. aeruginosa", "p aeruginosa": "P. aeruginosa",
    "p_aeruginosa": "P. aeruginosa", "p-aeruginosa": "P. aeruginosa",
}

# Condition labels -> numeric area code used by the LIVE/DEAD counter
# (legacy convention: c = control, 1 = LIPSS, 2 = nanopillar).
KNOWN_CONDITIONS = ["Control", "LIPSS", "Nanopillar"]
_CONDITION_LOOKUP = {
    "control": "Control", "ctrl": "Control", "c": "Control", "blank": "Control",
    "polished": "Control", "pol": "Control", "virgin": "Control",
    "lipss": "LIPSS", "l": "LIPSS", "ls": "LIPSS",
    "nanopillar": "Nanopillar", "nanopillars": "Nanopillar", "nano": "Nanopillar",
    "np": "Nanopillar", "pillar": "Nanopillar",
}
AREA_CODE_DEFAULT = {"Control": "c", "LIPSS": "1", "Nanopillar": "2"}


def canonical_species(value: Any) -> Optional[str]:
    """Return a canonical species label or None.

    Unknown but non-empty values are returned stripped (kept as free text) so
    that a non-standard strain is not silently discarded.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    key = s.lower().replace("_", "_")
    if key in _SPECIES_LOOKUP:
        return _SPECIES_LOOKUP[key]
    # try squashed form ("Ecoli", "Saureus")
    squash = key.replace(" ", "").replace(".", "").replace("-", "")
    for k, v in _SPECIES_LOOKUP.items():
        if k.replace(" ", "").replace(".", "").replace("-", "") == squash:
            return v
    return s


def canonical_channel(value: Any) -> Optional[str]:
    if value is None:
        return None
    s = str(value).strip().lower()
    if not s:
        return None
    if s in CHANNEL_ALIASES:
        return CHANNEL_ALIASES[s]
    # "green channel" etc.
    for k, v in CHANNEL_ALIASES.items():
        if len(k) > 1 and k in s:
            return v
    return None


def canonical_condition(value: Any) -> Optional[str]:
    """Normalise a condition label.

    'c' / 'control' -> 'Control'; '1' -> 'Area 1'; 'lipss' -> 'LIPSS';
    'Area 3' stays 'Area 3'; any other text is returned stripped.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    low = s.lower()
    if low in _CONDITION_LOOKUP:
        return _CONDITION_LOOKUP[low]
    if low.isdigit():
        return f"Area {int(low)}"
    if low.startswith("area"):
        num = low.replace("area", "").strip(" _-")
        if num.isdigit():
            return f"Area {int(num)}"
    return s


def condition_to_area_code(condition: Optional[str], used: Optional[Iterable[str]] = None) -> str:
    """Map a condition label to the counter's area code ('c', '1', '2', ...).

    Unknown named conditions get the next unused integer code so that the
    existing summary/plot code (which expects 'c' or digits) keeps working.
    """
    if condition is None:
        return "c"
    c = canonical_condition(condition)
    if c in AREA_CODE_DEFAULT:
        return AREA_CODE_DEFAULT[c]
    if c and c.startswith("Area "):
        return c.split()[1]
    used_set = {str(u) for u in (used or [])}
    n = 1
    while str(n) in used_set:
        n += 1
    return str(n)


def coerce_llm_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Validate / coerce one record returned by a language model.

    Bad values become None instead of raising: the planner flags the row for
    the user rather than failing the whole batch.
    """
    out: Dict[str, Any] = {k: None for k in FIELDS}
    out["confidence"] = None
    out["note"] = ""
    if not isinstance(raw, dict):
        return out
    out["species"] = canonical_species(raw.get("species"))
    out["condition"] = canonical_condition(raw.get("condition"))
    out["channel"] = canonical_channel(raw.get("channel"))
    for key, hi in (("repeat", 999), ("field_no", 9999)):
        v = raw.get(key)
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        try:
            iv = float(str(v).strip())
            if iv.is_integer() and 0 <= iv <= hi:
                out[key] = int(iv)
        except (TypeError, ValueError):
            pass
    v = raw.get("time_h")
    if v is not None and str(v).strip() != "":
        try:
            fv = float(str(v).strip())
            if 0 < fv <= 240:
                out["time_h"] = fv
        except (TypeError, ValueError):
            pass
    v = raw.get("dry")
    if isinstance(v, bool):
        out["dry"] = v
    elif isinstance(v, str):
        vl = v.strip().lower()
        if vl in ("dry", "dried", "true", "yes"):
            out["dry"] = True
        elif vl in ("wet", "moist", "false", "no"):
            out["dry"] = False
    v = raw.get("confidence")
    if v is not None:
        try:
            fv = float(str(v).strip())
            if math.isfinite(fv):
                out["confidence"] = max(0.0, min(1.0, fv))
        except (TypeError, ValueError):
            pass
    note = raw.get("note")
    if note is not None:
        out["note"] = str(note)[:200]
    return out


def field_display(value: Any) -> str:
    """Short display string for a plan table cell."""
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)
