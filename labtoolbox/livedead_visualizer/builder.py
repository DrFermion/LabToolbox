# -*- coding: utf-8 -*-
"""LIVE/DEAD counting-visualizer — replay build (single-file HTML big screen).

``build_data`` recomputes every field's objects from the raw TIFFs with the
delivered clump-split rule, cross-checks the counts against
``livedead_raw_counts.csv`` (when given) and packages everything (per-object
coordinates, clump outlines, tinted WebP images, summary rows) into one dict.
``render_html`` / ``build_replay`` turn that into a self-contained HTML page.
"""
from __future__ import annotations

import json
import math
import os
import time

from . import pipeline as P

DEFAULT_NOTES = ""
_HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_NAME = "livedead_visualizer_ui.html"


# --------------------------------------------------------------------------- #
def load_template():
    path = os.path.join(_HERE, TEMPLATE_NAME)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def render_html(data, template=None):
    tpl = template if template is not None else load_template()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    if "/*__DATA__*/ null" not in tpl:
        raise RuntimeError("visualizer template placeholder '/*__DATA__*/ null' missing")
    return tpl.replace("/*__DATA__*/ null", payload)


# --------------------------------------------------------------------------- #
def _num(v):
    """Finite float or None (JSON must not contain NaN)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _mean(a):
    return sum(a) / len(a) if a else None


def _sd(a):
    if len(a) < 2:
        return None
    mu = sum(a) / len(a)
    return math.sqrt(sum((x - mu) ** 2 for x in a) / (len(a) - 1))


def summary_row(members, k_cm2):
    """Per-time-point summary dict (same keys as livedead_summary.csv)."""
    lv = [m["live"] for m in members]
    dv = [m["dead"] for m in members]
    tot = [a + b for a, b in zip(lv, dv)]
    sl, st = sum(lv), sum(tot)
    return dict(
        n_fields=len(members),
        live_mean=_num(_mean(lv)), live_sd=_num(_sd(lv)),
        dead_mean=_num(_mean(dv)), dead_sd=_num(_sd(dv)),
        total_mean=_num(_mean(tot)), total_sd=_num(_sd(tot)),
        viability_pct_pooled=(_num(100.0 * sl / st) if st else None),
        dead_fraction_pooled=(_num(1.0 - sl / st) if st else None),
        total_cm2_mean=(_num(_mean(tot) * k_cm2) if tot else None),
        total_cm2_sd=(_num(_sd(tot) * k_cm2) if _sd(tot) is not None else None),
    )


def _summary_from_csv(summary_csv):
    """{time_token: summary dict} from livedead_summary.csv (values sanitised)."""
    out = {}
    if not summary_csv or not os.path.exists(summary_csv):
        return out
    for r in P.read_csv_rows(summary_csv):
        tok = (r.get("time") or "").strip()
        if not tok:
            continue
        out[tok] = dict(
            n_fields=int(float(r.get("n_fields") or 0)) or None,
            live_mean=_num(r.get("live_mean")), live_sd=_num(r.get("live_sd")),
            dead_mean=_num(r.get("dead_mean")), dead_sd=_num(r.get("dead_sd")),
            total_mean=_num(r.get("total_mean")), total_sd=_num(r.get("total_sd")),
            viability_pct_pooled=_num(r.get("viability_pct_pooled")),
            dead_fraction_pooled=_num(r.get("dead_fraction_pooled")),
            total_cm2_mean=_num(r.get("total_cm2_mean")),
            total_cm2_sd=_num(r.get("total_cm2_sd")),
        )
    return out


def _rows_from_counts_csv(counts_csv):
    """Normalise livedead_raw_counts.csv rows (ordered by time_h then field)."""
    rows = P.read_csv_rows(counts_csv)
    out = []
    for r in rows:
        tok = (r.get("time") or r.get("time_h") or "").strip()
        try:
            num = int(float(r["field"]))
        except (KeyError, TypeError, ValueError):
            continue
        th = r.get("time_h")
        th = _num(th) if th not in (None, "") else P.parse_time_h(tok)
        out.append(dict(
            tp=tok, field=num, time_h=th,
            g_image=(r.get("g_image") or f"{tok}/g{num}.tif").replace("\\", "/"),
            r_image=(r.get("r_image") or f"{tok}/r{num}.tif").replace("\\", "/"),
            live=r.get("live"), dead=r.get("dead"),
        ))
    out.sort(key=lambda x: (x["time_h"] if x["time_h"] is not None else 1e9, x["field"]))
    return out


def _rows_from_folder(repdir):
    return [dict(tp=f["tp"], field=f["field"], time_h=f["time_h"],
                 g_image=f["g_image"], r_image=f["r_image"],
                 live=None, dead=None)
            for f in P.discover_fields(repdir)]


def resolve_rows(repdir, counts_csv=None):
    """Field list (ordered) either from the counts CSV or by scanning the folder."""
    if counts_csv:
        rows = _rows_from_counts_csv(counts_csv)
    else:
        rows = _rows_from_folder(repdir)
    if not rows:
        raise ValueError(f"no (green, red) TIFF pairs found under {repdir!r}")
    return rows


def _exposure_map(acq_csv):
    acq = {}
    if acq_csv and os.path.exists(acq_csv):
        for r in P.read_csv_rows(acq_csv):
            try:
                acq[(r["time"].strip(), str(int(float(r["field"]))), r["channel"].strip().lower())] = float(r["exposure_s"])
            except (KeyError, TypeError, ValueError):
                pass
    return acq


def make_meta(*, repdir, title, subtitle, notes, w, h, img_scale, px_per_um, area_um2,
              minpx, maxpx, bg_offset, prominence, n_fields, counts_csv=""):
    px_size = 1.0 / float(px_per_um)
    area_s = f"{area_um2:,.2f}".replace(",", " ")
    rule = (
        f"threshold = histogram mode + {bg_offset}  ·  8-connected regions {minpx}–{maxpx} px = 1 object  ·  "
        f"regions >{maxpx} px replaced by Find Maxima peaks (prominence {prominence})  ·  "
        f"{px_size:.3f} µm/px · field {area_s} µm²"
    )
    return dict(
        title=title or "LIVE / DEAD — VIABILITY COUNT",
        subtitle=subtitle or os.path.basename(os.path.normpath(repdir)),
        rule=rule, notes=notes or "",
        img_w=int(w), img_h=int(h), img_scale=float(img_scale),
        px_per_um=float(px_per_um), area_um2=float(area_um2), k_cm2=1e8 / float(area_um2),
        minpx=int(minpx), maxpx=int(maxpx), bg_offset=int(bg_offset), prominence=float(prominence),
        n_fields=int(n_fields), n_images=2 * int(n_fields),
        built=time.strftime("%Y-%m-%d %H:%M"),
        counts_csv=(counts_csv or "").replace("\\", "/"),
    )


# --------------------------------------------------------------------------- #
def build_data(*, repdir, counts_csv=None, summary_csv=None, coords_g=None, coords_r=None,
               acq_csv=None, minpx=3, maxpx=500, bg_offset=40, prominence=40,
               g_channel=1, r_channel=0, img_scale=0.75, gamma=0.60,
               area_um2=46946.10, px_per_um=5.4, title="", subtitle="", notes="",
               progress=None):
    """Recompute every field and pack the replay dataset (images as data URIs)."""
    repdir = os.path.abspath(repdir)
    rows = resolve_rows(repdir, counts_csv)

    cg = P.read_coords(coords_g) if coords_g else None
    cr = P.read_coords(coords_r) if coords_r else None
    if cg is None or cr is None:
        from .imagej_maxima import run_imagej_maxima
        missing = [c for c, v in (("g", cg), ("r", cr)) if v is None]
        try:
            got = run_imagej_maxima(repdir, rows, prominence=prominence, channels=missing)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(
                f"peak coordinates missing and ImageJ could not run ({e}); "
                f"pass --coords-g/--coords-r (Find Maxima CSV)") from e
        cg = cg if cg is not None else got["g"]
        cr = cr if cr is not None else got["r"]

    acq = _exposure_map(acq_csv)
    fields, errors = [], []
    w = h = None
    for i, r in enumerate(rows):
        tok, num = r["tp"], r["field"]
        g_img = P.read_channel(os.path.join(repdir, r["g_image"]), g_channel)
        r_img = P.read_channel(os.path.join(repdir, r["r_image"]), r_channel)
        h, w = g_img.shape
        gs = P.channel_objects(g_img, P.peaks_lookup(cg, tok, num, "g"), minpx, maxpx, bg_offset)
        rs = P.channel_objects(r_img, P.peaks_lookup(cr, tok, num, "r"), minpx, maxpx, bg_offset)

        if r.get("live") not in (None, ""):
            live_csv, dead_csv = int(float(r["live"])), int(float(r["dead"]))
            if gs["count"] != live_csv or rs["count"] != dead_csv:
                errors.append(f"{tok} f{num}: rebuilt live={gs['count']} dead={rs['count']} "
                              f"vs csv live={live_csv} dead={dead_csv}")
        else:
            live_csv, dead_csv = gs["count"], rs["count"]

        ow, oh = int(round(w * img_scale)), int(round(h * img_scale))
        total = live_csv + dead_csv
        fields.append(dict(
            index=i, tp=tok, time_label=P.time_label(tok), field=num,
            live=live_csv, dead=dead_csv, total=total,
            viability=(live_csv / total * 100.0) if total else 0.0,
            n_small_g=gs["n_small"], n_big_g=gs["n_big"], n_peak_g=gs["n_peak"],
            n_small_r=rs["n_small"], n_big_r=rs["n_big"], n_peak_r=rs["n_peak"],
            bg_g=gs["bg"], th_g=gs["th"], bg_r=rs["bg"], th_r=rs["th"],
            exp_g=acq.get((tok, str(num), "g")), exp_r=acq.get((tok, str(num), "r")),
            mk_live=gs["markers"], mk_dead=rs["markers"],
            cl_live=gs["clumps"], cl_dead=rs["clumps"],
            img_g=P.tint_webp_datauri(g_img, "g", ow, oh, gamma),
            img_r=P.tint_webp_datauri(r_img, "r", ow, oh, gamma),
        ))
        if progress:
            progress(i + 1, len(rows), f"{tok} f{num}: live {live_csv} dead {dead_csv}")

    if errors:
        raise ValueError("count verification failed — nothing written:\n  " + "\n  ".join(errors))
    if not fields:
        raise ValueError("no fields to visualise")

    sm_csv = _summary_from_csv(summary_csv)
    tps = []
    for tok in dict.fromkeys(f["tp"] for f in fields):
        members = [f for f in fields if f["tp"] == tok]
        idxs = [f["index"] for f in members]
        sm = sm_csv.get(tok) or summary_row(members, 1e8 / area_um2)
        tps.append(dict(id=tok, label=P.time_label(tok), start=idxs[0], count=len(members),
                        summary=sm))
        for k, f in enumerate(members):
            f["n_in_tp"] = len(members)
            f["pos_in_tp"] = k + 1

    meta = make_meta(repdir=repdir, title=title, subtitle=subtitle, notes=notes,
                     w=w, h=h, img_scale=img_scale, px_per_um=px_per_um, area_um2=area_um2,
                     minpx=minpx, maxpx=maxpx, bg_offset=bg_offset, prominence=prominence,
                     n_fields=len(fields), counts_csv=counts_csv or "")
    return dict(meta=meta, timepoints=tps, fields=fields)


# --------------------------------------------------------------------------- #
def _readme(meta, fields, tps, out_dir, extra=""):
    tl = sum(f["live"] for f in fields)
    td = sum(f["dead"] for f in fields)
    lines = [
        f"# LIVE/DEAD counting visualizer — {os.path.basename(os.path.normpath(out_dir))}",
        "",
        "Single-file HTML big screen of the LIVE/DEAD counting process:",
        "per-field fluorescence image → scan line → detected objects light up one by one",
        "(○ 3–500 px region, ◆ Find Maxima peak inside a >500 px clump, dashed = clump outline) →",
        "LIVE/DEAD counters, viability ring, time-point progress, per-field stacked bars →",
        "RUN COMPLETE summary (mean ± SD per time point, pooled viability, density cm⁻²).",
        "",
        "## Open",
        "- Double-click `index.html` (Chrome/Edge), or drop it in the Hermes preview pane.",
        "- `F` (or the ⤢ button) = fullscreen. One file; images + data are embedded (no server).",
        "",
        "## Data & counting rule (identical to the delivered clump-split counts)",
        f"- {meta['rule']}",
        f"- live = green channel (SYTO 9), dead = red channel (PI).",
        f"- fields: {len(fields)} ({', '.join(str(t['label']) + ': ' + str(t['count']) for t in tps)}).",
        f"- whole run: live {tl} · dead {td} · total {tl + td} · pooled viability "
        f"{(tl / (tl + td) * 100.0 if tl + td else 0):.1f} %.",
    ]
    if meta.get("counts_csv"):
        lines.append(f"- counts CSV used for verification: `{meta['counts_csv']}`.")
    lines += [
        "",
        "## Controls",
        "- Space play/pause · ←/→ prev/next field · R replay · F fullscreen · 1–4 speed · M markers · C clump outlines",
        "- click a bar in the per-field chart to jump to that field",
        f"- debug state hash: `index.html#fi=3&phase=merge&pt=1&pause=1` (or `#done=1`)",
        "",
        "## Rebuild",
        "```",
        "labtoolbox livedead-visualizer --repdir <repeat folder> --out <dir> \\",
        "    [--counts-csv livedead_raw_counts.csv] [--summary-csv livedead_summary.csv] \\",
        "    [--coords-g _maxcoords_g_40.csv] [--coords-r _maxcoords_r_40.csv] [--subtitle \"...\"]",
        "```",
        "Live (real-time) mode: add `--live` (local server + browser; each field is actually",
        "processed and pushed to the page as it finishes).",
        "",
        f"built {meta.get('built', '')}" + (f" · {extra}" if extra else ""),
        "",
    ]
    return "\n".join(lines)


def build_replay(*, out, progress=None, **kwargs):
    """Build the replay dataset and write index.html / data.json / README_CN.md."""
    data = build_data(progress=progress, **kwargs)
    os.makedirs(out, exist_ok=True)
    html = render_html(data)
    out_html = os.path.join(out, "index.html")
    with open(out_html, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html)

    dbg = json.loads(json.dumps(data))
    for f in dbg["fields"]:
        f["img_g"] = f["img_g"][:48] + "…"
        f["img_r"] = f["img_r"][:48] + "…"
    with open(os.path.join(out, "data.json"), "w", encoding="utf-8") as fh:
        json.dump(dbg, fh, ensure_ascii=False)

    with open(os.path.join(out, "README_CN.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(_readme(data["meta"], data["fields"], data["timepoints"], out))

    fields = data["fields"]
    tl = sum(f["live"] for f in fields)
    td = sum(f["dead"] for f in fields)
    return dict(index_html=out_html, data_json=os.path.join(out, "data.json"),
                readme=os.path.join(out, "README_CN.md"), n_fields=len(fields),
                total_live=tl, total_dead=td,
                viability=(tl / (tl + td) * 100.0) if tl + td else 0.0,
                html_bytes=len(html.encode("utf-8")), data=data)
