# -*- coding: utf-8 -*-
"""Planner: scan a folder -> naming plan (rules first, optional LLM fallback).

The plan is a small table, one row per image, which the user can review,
export to CSV, edit by hand and feed back to the LIVE/DEAD counter
(``labtoolbox livedead-cellcounter <folder> --plan plan.csv``).

Nothing here renames or moves any source file.
"""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path, PureWindowsPath
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

from . import rules, schema
from .llm import AIError, chat, is_configured, load_ai_config, parse_json_text

IMAGE_EXTS = (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp")

# Folders that hold analysis output rather than raw images.
_OUTPUT_DIR_RE = re.compile(
    r"^(imagej_counts.*|figures|qc|.*_figures|.*_qc|__pycache__)$", re.I)
# Analysis figures saved next to the raw images (summary plots, anti-adhesion
# bars ...) are not input images.
_OUTPUT_FILE_RE = re.compile(
    r"(_AA(\W|$)|antiadhesion|_summary|summary_|report|_minpx\d+)", re.I)

PLAN_COLUMNS = ["rel_path", "file", "species", "repeat", "time_h", "condition",
                "channel", "field_no", "dry", "confidence", "source", "status", "note"]

# status thresholds
OK_CONFIDENCE = 0.75
AI_CONFIDENCE_CAP = 0.95

_SYSTEM_PROMPT = """你是生物医学实验室的图像文件名解析器。用户给你一批相对路径(文件夹名+文件名)，\
请从中提取结构化元数据。只输出一个 JSON 数组，不要解释，不要 markdown，不要代码围栏。

输入是 JSON 数组, 每项 {"i": 整数序号, "path": "相对路径"}。
对每一项输出一个对象，字段固定如下：
{
  "i": 与输入相同的整数,
  "species": "E. coli" | "S. aureus" | "P. aeruginosa" | 其它字符串 | null,
  "repeat": 整数 | null,
  "time_h": 数字 | null,
  "condition": "Control" | "LIPSS" | "Nanopillar" | "Area N" | 其它字符串 | null,
  "channel": "g" | "r" | null,
  "field_no": 整数 | null,
  "dry": true | false | null,
  "confidence": 0 到 1 之间的数,
  "note": "不超过 30 字的简短理由"
}

约定：
- 不知道的字段填 null，不要猜测；不确定就把 confidence 调低。
- channel: g = 绿色(SYTO9/活菌)，r = 红色(PI/死菌)。文件名末尾的 -g1 / -r1 就是"通道+视野编号"。
- condition: c / ctrl / control 记为 Control；1、2、3 这类编号区域记为 "Area 1" 等；
  名字里直接写了 LIPSS / nanopillar 就照写。
- 3h / 5h / 24h / 3.5 这类数字通常是接触时间(小时)，记入 time_h；repeat 1 / repeatN → repeat。
- dry / dried / 风干 → dry = true；wet / moist → dry = false。
- 输出数组长度必须与输入相同，且每项带原来的 i。"""


# --------------------------------------------------------------------------- scan
def collect_images(folder: str) -> List[str]:
    """All image files under ``folder`` (analysis-output folders are skipped)."""
    if not os.path.isdir(folder):
        raise ValueError(f"输入不是文件夹: {folder}")
    out: List[str] = []
    for dp, dn, fn in os.walk(folder):
        dn[:] = sorted(d for d in dn
                       if not d.startswith(".") and not _OUTPUT_DIR_RE.match(d))
        for f in sorted(fn):
            if f.startswith(".") or not f.lower().endswith(IMAGE_EXTS):
                continue
            if _OUTPUT_FILE_RE.search(os.path.splitext(f)[0]):
                continue
            out.append(os.path.join(dp, f))
    return out


# --------------------------------------------------------------------------- AI step
def _ask_llm(items: List[Dict[str, Any]], cfg: Dict[str, Any],
             chunk: int = 30) -> Dict[int, Dict[str, Any]]:
    """Send names to the model in small batches; return {i: coerced record}."""
    got: Dict[int, Dict[str, Any]] = {}
    for start in range(0, len(items), chunk):
        part = items[start:start + chunk]
        user_msg = ("解析以下文件名并返回 JSON 数组（只含 JSON）:\n"
                    + json.dumps(part, ensure_ascii=False))
        text = chat(cfg, [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ], max_tokens=min(4000, 160 * len(part) + 300), temperature=0.0)
        try:
            data = parse_json_text(text)
        except AIError:
            data = None
        if not isinstance(data, list):
            # one retry, stricter wording
            text = chat(cfg, [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": str(text)[:200]},
                {"role": "user", "content": "只输出合法 JSON 数组，不要任何别的内容。"},
            ], max_tokens=min(4000, 160 * len(part) + 300), temperature=0.0)
            try:
                data = parse_json_text(text)
            except AIError:
                data = None
        if not isinstance(data, list):
            continue
        for rec in data:
            if not isinstance(rec, dict):
                continue
            try:
                idx = int(rec.get("i"))
            except (TypeError, ValueError):
                continue
            got[idx] = schema.coerce_llm_record(rec)
    return got


# --------------------------------------------------------------------------- plan
def _status(row: Dict[str, Any]) -> str:
    if row.get("channel") in schema.CHANNELS and row.get("field_no") is not None \
            and float(row.get("confidence") or 0) >= OK_CONFIDENCE:
        return "ok"
    return "check"


def plan_folder(folder: str, use_ai: bool = False,
                cfg: Optional[Dict[str, Any]] = None,
                max_ai_items: int = 4000) -> pd.DataFrame:
    """Build the naming plan for every image under ``folder``.

    Rules run on everything; when ``use_ai`` is true the rows that the rules
    could not resolve are sent to the configured OpenAI-compatible endpoint.
    """
    paths = collect_images(folder)
    if not paths:
        raise ValueError(f"文件夹里没有图像文件: {folder}")
    root = os.path.abspath(folder)
    rows: List[Dict[str, Any]] = []
    for p in paths:
        rel = os.path.relpath(p, root).replace("\\", "/")
        res = rules.parse_path(rel)
        rows.append(dict(
            rel_path=rel, file=os.path.basename(p),
            species=res["species"], repeat=res["repeat"], time_h=res["time_h"],
            condition=res["condition"], channel=res["channel"],
            field_no=res["field_no"], dry=res["dry"],
            confidence=res["confidence"], source="rule", note=res["note"]))
    df = pd.DataFrame(rows)

    if use_ai:
        cfg = cfg or load_ai_config()
        if not is_configured(cfg):
            raise ValueError("AI 未配置: 请填写 base URL / model / API key (本机 Ollama 可不填 key)")
        need = df.index[(df["channel"].isna()) | (df["field_no"].isna())
                        | (df["confidence"].astype(float) < OK_CONFIDENCE)].tolist()
        if need:
            items = [{"i": int(i), "path": str(df.at[i, "rel_path"])} for i in need[:max_ai_items]]
            got = _ask_llm(items, cfg)
            for i, rec in got.items():
                if i not in df.index:
                    continue
                for f in schema.FIELDS:
                    if rec.get(f) is not None:
                        df.at[i, f] = rec[f]
                ai_conf = rec.get("confidence")
                if ai_conf is not None:
                    df.at[i, "confidence"] = round(min(AI_CONFIDENCE_CAP,
                                                       max(float(ai_conf), 0.0)), 2)
                df.at[i, "source"] = "rule+ai"
                note = "; ".join(x for x in (str(df.at[i, "note"] or ""), str(rec.get("note") or "")) if x)
                df.at[i, "note"] = note

    df["status"] = [_status(r) for r in df.to_dict("records")]
    # stable column order / types
    for col in ("repeat", "field_no"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Float64")
    df["time_h"] = pd.to_numeric(df["time_h"], errors="coerce").astype("Float64")
    df["confidence"] = pd.to_numeric(df["confidence"], errors="coerce").astype("Float64")
    df["dry"] = df["dry"].map(lambda v: None if pd.isna(v) else bool(v)).astype(object)
    return df[PLAN_COLUMNS]


# --------------------------------------------------------------------------- CSV round-trip
def plan_summary(df: pd.DataFrame) -> Dict[str, Any]:
    n = len(df)
    ok = int((df["status"] == "ok").sum())
    ai_rows = int(df["source"].astype(str).str.contains("ai").sum())
    unresolved = df[df["status"] != "ok"]
    reasons = {
        "no_channel": int(unresolved["channel"].isna().sum()),
        "no_field_no": int(unresolved["field_no"].isna().sum()),
        "no_time": int(unresolved["time_h"].isna().sum()),
        "low_confidence": int((~unresolved["confidence"].isna()
                              & (unresolved["confidence"].astype(float) < OK_CONFIDENCE)).sum()),
    }
    return dict(n=n, ok=ok, check=n - ok, ai_rows=ai_rows, reasons=reasons)


def write_plan_csv(df: pd.DataFrame, path: str) -> str:
    out = df.copy()
    if "dry" in out:
        out["dry"] = out["dry"].map(lambda v: "" if v is None or (isinstance(v, float) and pd.isna(v))
                                    else ("true" if v else "false"))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    out[PLAN_COLUMNS].to_csv(path, index=False, encoding="utf-8-sig")
    return path


def _number(value, name):
    """Blank cells are missing; malformed identifiers must not be rounded or defaulted."""
    if pd.isna(value) or not str(value).strip():
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid {name}: {value!r}") from None
    if not math.isfinite(v) or v < 0 or (name != "time_h" and not v.is_integer()):
        raise ValueError(f"Invalid {name}: {value!r}")
    return v if name == "time_h" else int(v)


def read_plan_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    missing = [c for c in ("rel_path", "channel", "field_no") if c not in df.columns]
    if missing:
        raise ValueError(f"映射表缺少必要列: {missing}")
    for c in PLAN_COLUMNS:
        if c not in df.columns:
            df[c] = ""
    df["species"] = df["species"].map(lambda s: schema.canonical_species(s) if str(s).strip() else None)
    df["condition"] = df["condition"].map(lambda s: schema.canonical_condition(s) if str(s).strip() else None)
    df["channel"] = df["channel"].map(lambda s: schema.canonical_channel(s) if str(s).strip() else None)
    for name in ("repeat", "time_h", "field_no"):
        df[name] = pd.array([_number(v, name) for v in df[name]], dtype="Float64")
    df["confidence"] = pd.to_numeric(df["confidence"].replace("", "nan"), errors="coerce").astype("Float64")
    df["dry"] = df["dry"].map(lambda s: None if str(s).strip() == "" else str(s).strip().lower() in ("true", "1", "yes", "dry"))
    for c in ("source", "note", "status", "file"):
        df[c] = df[c].fillna("").astype(str)
    # A plan CSV is the reviewed mapping: rows with channel + field are usable
    # even if the rule confidence was low before the user edited the file.
    complete = df["channel"].isin(schema.CHANNELS) & df["field_no"].notna()
    low = complete & (df["confidence"].fillna(0).astype(float) < 0.9)
    df.loc[low, "confidence"] = 0.9
    df.loc[low, "source"] = "plan-csv"
    df["status"] = [_status(r) for r in df.to_dict("records")]
    return df[PLAN_COLUMNS]


# --------------------------------------------------------------------------- counter bridge
def _time_label(t: Any, dry: Any = None) -> str:
    if t is None or (isinstance(t, float) and pd.isna(t)):
        return "unknown"
    f = float(t)
    lab = f"{f:g}h"
    if dry is True:
        lab += "-dry"
    elif dry is False:
        lab += "-wet"
    return lab


def _image_path(root, relative):
    """Handle both separators; reject rooted paths and links leaving the input tree."""
    if pd.isna(relative) or not str(relative).strip():
        raise ValueError("Empty rel_path")
    rel = PureWindowsPath(str(relative))
    if rel.anchor or not rel.parts or ".." in rel.parts:
        raise ValueError(f"Invalid rel_path: {relative}")
    path = root.joinpath(*rel.parts).resolve()
    if root not in path.parents:
        raise ValueError(f"Outside selected folder: rel_path={relative}")
    return str(path)


def plan_to_livedead(plan: pd.DataFrame, folder: str) -> Dict[str, Any]:
    """Turn a plan into (structure, parse_map) for ``livedead_cellcounter``.

    Rows without channel or field number are skipped (reported in warnings).
    """
    root = Path(folder).resolve()
    warnings: List[str] = []
    structure: Dict[str, Dict[str, List[str]]] = {}
    parse_map: Dict[str, Tuple[str, str, int]] = {}
    name_only: Dict[str, Tuple[str, str, int]] = {}
    code_by_cond: Dict[str, str] = {}
    # Reserve all explicit area codes before allocating free-text conditions.
    used_codes = set(schema.AREA_CODE_DEFAULT.values())
    for value in plan.get("condition", pd.Series(dtype=object)).dropna():
        condition = schema.canonical_condition(value)
        if condition and re.fullmatch(r"Area \d+", condition):
            used_codes.add(schema.condition_to_area_code(condition))
    seen_fields, seen_names = set(), set()
    missing_repeat = missing_time = missing_cond = 0
    for r in plan.to_dict("records"):
        ch = schema.canonical_channel(r.get("channel"))
        fld = _number(r.get("field_no"), "field_no")
        if ch not in schema.CHANNELS or fld is None:
            continue
        rep = _number(r.get("repeat"), "repeat")
        t = _number(r.get("time_h"), "time_h")
        cond = None if pd.isna(r.get("condition")) else r["condition"]
        cond_key = (schema.canonical_condition(cond) or "Control")
        if cond_key not in code_by_cond:
            code = schema.condition_to_area_code(cond_key, used_codes)
            code_by_cond[cond_key] = code
            used_codes.add(code)
        code = code_by_cond[cond_key]
        sp_raw = r.get("species")
        sp = str(sp_raw) if sp_raw is not None and str(sp_raw) not in ("None", "nan", "") else ""
        if rep is None:
            missing_repeat += 1
            rep_label = "repeat 1"
        else:
            rep_label = f"repeat {rep}"
        if sp:
            rep_label = f"{sp} | {rep_label}"
        if t is None:
            missing_time += 1
        if cond is None:
            missing_cond += 1
        dry = r.get("dry")
        dry = dry if isinstance(dry, bool) else None
        t_label = _time_label(t, dry)
        abs_path = _image_path(root, r["rel_path"])
        key = os.path.normcase(abs_path)
        field = (rep_label, t_label, code, fld, ch)
        if key in parse_map or field in seen_fields:
            raise ValueError(f"Duplicate path or field/channel {field}: {r['rel_path']}")
        seen_fields.add(field)
        structure.setdefault(rep_label, {}).setdefault(t_label, []).append(abs_path)
        parse_map[key] = (code, ch, fld)
        base = os.path.basename(key)
        if base in seen_names:
            name_only.pop(base, None)
        else:
            name_only[base] = parse_map[key]
            seen_names.add(base)
    if missing_repeat:
        warnings.append(f"{missing_repeat} 行缺少 repeat，已归入 repeat 1")
    if missing_time:
        warnings.append(f"{missing_time} 行缺少时间，已归入 unknown")
    if missing_cond:
        warnings.append(f"{missing_cond} 行未标明条件，按 Control(c) 处理")
    n_rows = len(plan)
    n_used = len(parse_map)
    if n_used < n_rows:
        warnings.append(f"{n_rows - n_used} 行缺少通道或视野编号，未进入计数 "
                        f"(可在映射表里补 channel=g/r 与 field_no 后重跑)")
    if not structure:
        raise ValueError("映射表里没有可用的计数行（需要 channel=g/r 且 field_no）")
    return dict(structure=structure, parse_map=parse_map, name_only=name_only,
                n_rows=n_rows, n_used=n_used, warnings=warnings,
                condition_codes=code_by_cond)


def make_parse_fn(packed: Dict[str, Any]) -> Callable[[str], Optional[Tuple[str, str, int]]]:
    """Return a ``parse_filename``-compatible callable for the counter."""
    pm = packed["parse_map"]
    nm = packed.get("name_only") or {}

    def _parse(path: str):
        if not os.path.dirname(path):
            return nm.get(os.path.normcase(os.fspath(path)))
        return pm.get(os.path.normcase(os.path.abspath(path)))

    return _parse
