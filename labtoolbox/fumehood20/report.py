# -*- coding: utf-8 -*-
"""Combined repeat 1 + repeat 2 report builder for the fumehood20 ASTRA workflow."""
from __future__ import annotations

import os
import shutil
import tempfile

import numpy as np
import pandas as pd

from .constants import (
    ASTRA_ARTIFACT_CONTRAST_MAX, ASTRA_ARTIFACT_SNR_MAX, ASTRA_ASPECT_MAX,
    ASTRA_CONTRAST_MAX_MIN, ASTRA_CONTRAST_MEAN_MIN, ASTRA_SNR_MEAN_MIN,
    ASTRA_SOLIDITY_MIN, DETECTION_DENSITY_FACTOR, LAB, ORDER, RULE_TEXT,
)
from .figures import DEFAULT_RULE_FOOTER, make_combined_figure, make_stacked_figure
from .outliers import (
    detect_outliers, equal_weight_average, load_exclusions, summarize_conditions,
    untrimmed_summary, welch_tests, _normalize_prior,
)

DEFAULT_TITLE = "316L polished control — LIVE/DEAD, fume-hood 20 min staining — combined repeat 1 + repeat 2 report"


def _load_counts(obj):
    if isinstance(obj, pd.DataFrame):
        df = obj.copy()
    else:
        p = str(obj)
        if os.path.isdir(p):
            p = os.path.join(p, "livedead_raw_counts.csv")
        if not os.path.isfile(p):
            raise FileNotFoundError(f"count table not found: {obj}")
        df = pd.read_csv(p)
    for col in ("time", "field", "live", "dead", "total"):
        if col not in df.columns:
            raise ValueError(f"count table missing column {col!r}")
    df["time"] = df["time"].astype(str)
    df["field"] = df["field"].astype(int)
    for col in ("live", "dead", "total"):
        df[col] = pd.to_numeric(df[col], errors="raise").astype(int)
    if (df.total != df.live + df.dead).any():
        raise ValueError("count table total != live + dead")
    return df


def _fmt(v, nd=2):
    return "—" if pd.isna(v) else f"{v:.{nd}f}"


def _rel(path, base):
    return os.path.relpath(path, base).replace("\\", "/")


def _docx_to_pdf(docx_path, pdf_path):
    """Export DOCX to PDF through Microsoft Word on Windows."""
    try:
        import win32com.client as win32
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError("PDF export requires pywin32 + Microsoft Word on Windows") from exc
    tmpdir = tempfile.mkdtemp(prefix="labtoolbox_fumehood20_pdf_")
    td = os.path.join(tmpdir, "report.docx")
    tp = os.path.join(tmpdir, "report.pdf")
    shutil.copy2(docx_path, td)
    word = win32.Dispatch("Word.Application")
    doc = None
    try:
        word.Visible = False
        doc = word.Documents.Open(td)
        doc.ExportAsFixedFormat(tp, 17)
        shutil.copy2(tp, pdf_path)
    finally:
        try:
            if doc is not None:
                doc.Close(False)
        finally:
            word.Quit()
            shutil.rmtree(tmpdir, ignore_errors=True)
    return pdf_path


def build_combined_report(repeat_counts, out_dir, prefix="fumehood20_combined_astra_report",
                          exclusions=None, screening_summary=None, manual_overrides=None,
                          manual_before=None, title=DEFAULT_TITLE, rule_text=RULE_TEXT,
                          rule_footer=DEFAULT_RULE_FOOTER, write_docx=False,
                          write_pdf=False, mirror=None):
    """Build the combined ASTRA-screened, outlier-trimmed report.

    Parameters
    ----------
    repeat_counts : {'repeat 1': DataFrame|path, 'repeat 2': DataFrame|path}
        Per-field raw count tables from :func:`counts.count_repeat` (optionally
        manual-adjusted for repeat 2).
    exclusions : path or iterable of (repeat, time, field), optional
        Cell-level prior exclusion registry.
    screening_summary : DataFrame or CSV path, optional
        Output of :func:`screening.screening_summary`; adds a retention table.
    manual_overrides : DataFrame or CSV path, optional
        Override table returned by :func:`manual.apply_manual_overrides`.
    manual_before : DataFrame or path, optional
        Pre-manual repeat-2 raw count table; enables the automated → manual table.
    """
    os.makedirs(out_dir, exist_ok=True)
    fig_dir = os.path.join(out_dir, "figures")
    os.makedirs(fig_dir, exist_ok=True)
    raw = {}
    for k in ("repeat 1", "repeat 2"):
        if k not in repeat_counts:
            raise KeyError(f"repeat_counts must include {k!r}")
        raw[k] = _load_counts(repeat_counts[k])
    if isinstance(exclusions, str) or hasattr(exclusions, "__fspath__"):
        prior = load_exclusions(exclusions)
    else:
        prior = _normalize_prior(exclusions or ())
    fields = detect_outliers(raw, prior)
    cond = summarize_conditions(fields)
    wel = welch_tests(fields)
    untrim = untrimmed_summary(raw, prior)
    av = equal_weight_average(fields)
    csv_paths = {}
    for name, df in (("fields", fields), ("condition_summary", cond), ("welch", wel),
                     ("untrimmed_reference", untrim), ("repeat_average", av)):
        p = os.path.join(out_dir, f"{prefix}_{name}.csv")
        df.to_csv(p, index=False, encoding="utf-8-sig")
        csv_paths[name] = p
    fig_paths = {}
    main_fig = os.path.join(fig_dir, f"{prefix}.png")
    make_combined_figure(fields, main_fig, rule_footer=rule_footer)
    fig_paths["combined"] = main_fig
    for mode, key in (("repeat 1", "stacked_repeat1"), ("repeat 2", "stacked_repeat2"),
                      ("combined", "stacked_repeat12avg")):
        sp = os.path.join(fig_dir, f"{prefix}_{key}.png")
        make_stacked_figure(fields, sp, mode, rule_footer=rule_footer)
        fig_paths[key] = sp

    # optional screening summary table
    scr = None
    if screening_summary is not None:
        scr = (screening_summary.copy() if isinstance(screening_summary, pd.DataFrame)
               else pd.read_csv(screening_summary))
        if "repeat_key" in scr.columns and "repeat" not in scr.columns:
            scr["repeat"] = scr["repeat_key"].map({"repeat1": "repeat 1", "repeat2": "repeat 2"}).fillna(scr["repeat_key"])
        for c in ("total_original_small", "high_confidence_candidate", "probable_background_artifact",
                  "ambiguous_review"):
            if c not in scr.columns:
                raise ValueError(f"screening summary missing column {c!r}")
    ov = None
    if manual_overrides is not None:
        ov = (manual_overrides.copy() if isinstance(manual_overrides, pd.DataFrame)
              else pd.read_csv(manual_overrides))
    mb = None
    if manual_before is not None:
        mb = _load_counts(manual_before)

    L = []
    A = L.append
    A(f"# {title}")
    A("")
    A("## Revised 2026-12-22 rule (ASTRA-screened 5–100 px + >100 px vision AI + 100–500 px consensus-artifact regions = 1), obvious-outlier field set")
    A("")
    A("This report combines repeat 1 (18 Dec 2026) and repeat 2 (21 Dec 2026) under the ASTRA-consulted "
      "second-stage screening rule. Threshold = channel histogram mode + 40, 8-connected regions. **5–100 px "
      "components** are generated by the threshold and screened per component; **only high-confidence candidates "
      "count 1**. A component is retained when "
      f"`contrast_mean ≥ {ASTRA_CONTRAST_MEAN_MIN:g}` AND `snr_mean ≥ {ASTRA_SNR_MEAN_MIN:g}` AND "
      f"`contrast_max ≥ {ASTRA_CONTRAST_MAX_MIN:g}` AND `solidity_px ≥ {ASTRA_SOLIDITY_MIN:g}` AND "
      f"`aspect_ratio ≤ {ASTRA_ASPECT_MAX:g}` (contrast = component mean − local 2–3 px ring median; "
      "SNR = contrast / max(ring MAD×1.4826, 3); solidity = pixel area / filled convex-hull pixels; "
      "aspect ratio from the minimum-area rectangle). Components with "
      f"`contrast_mean < {ASTRA_ARTIFACT_CONTRAST_MAX:g}` AND `snr_mean < {ASTRA_ARTIFACT_SNR_MAX:g}` are "
      "flagged probable background artifacts; all remaining components are ambiguous/review. Neither probable "
      "artifacts nor ambiguous components are counted. This screen was applied without manual ground-truth "
      "labelling; no human audit of the 5–100 px screen was performed. Every **>100 px** component is counted "
      "from the frozen DeepSeek Flash vision consensus table (3 independent calls; Option 1 resolved-only; "
      "dense_aggregate / uncertain contribute 0; **100–500 px consensus-artifact regions count 1**). "
      "Counts are operational fluorescence detections (green = live proxy, red = dead proxy), not verified cells "
      "or CFU.")
    A("")
    if scr is not None:
        A("### 5–100 px ASTRA screening: retained vs excluded components")
        A("")
        A("| Repeat | Time | Channel | Original 5–100 px | Retained high-confidence | Probable background artifact | Ambiguous (not counted) | Retained (%) |")
        A("|---|---|---|---|---|---|---|---|")
        ch_tab = scr.groupby(["repeat", "time", "channel"], as_index=False)[
            ["total_original_small", "high_confidence_candidate", "probable_background_artifact", "ambiguous_review"]].sum()
        ch_tab["hc_pct"] = (ch_tab.high_confidence_candidate / ch_tab.total_original_small * 100).round(1)
        for _, r in ch_tab.sort_values(["repeat", "time", "channel"]).iterrows():
            A(f"| {r['repeat']} | {LAB.get(r['time'], r['time'])} | {'Green' if r.channel == 'g' else 'Red'} | "
              f"{int(r.total_original_small)} | {int(r.high_confidence_candidate)} | "
              f"{int(r.probable_background_artifact)} | {int(r.ambiguous_review)} | {r.hc_pct:.1f}% |")
        A("")
        g_tab = scr.groupby(["repeat", "time"], as_index=False)[
            ["total_original_small", "high_confidence_candidate", "probable_background_artifact", "ambiguous_review"]].sum()
        g_tab["hc_pct"] = (g_tab.high_confidence_candidate / g_tab.total_original_small * 100).round(1)
        A("| Repeat | Time | Original 5–100 px (both channels) | Retained high-confidence | Probable background artifact | Ambiguous (not counted) | Retained (%) |")
        A("|---|---|---|---|---|---|---|")
        for _, r in g_tab.sort_values(["repeat", "time"]).iterrows():
            A(f"| {r['repeat']} | {LAB.get(r['time'], r['time'])} | {int(r.total_original_small)} | "
              f"{int(r.high_confidence_candidate)} | {int(r.probable_background_artifact)} | "
              f"{int(r.ambiguous_review)} | {r.hc_pct:.1f}% |")
        A("")
        total = int(scr.total_original_small.sum())
        hc = int(scr.high_confidence_candidate.sum())
        art = int(scr.probable_background_artifact.sum())
        amb = int(scr.ambiguous_review.sum())
        A(f"Across all supplied fields: {total:,} original 5–100 px components → {hc:,} retained "
          f"({100*hc/total:.1f}%), {art:,} probable background artifacts ({100*art/total:.1f}%), "
          f"{amb:,} ambiguous ({100*amb/total:.1f}%). Retention depends strongly on group/channel; green objects "
          "are retained less often than red in several groups, so green/red counts and red fractions are "
          "screen-sensitive.")
        A("")
    if ov is not None and len(ov):
        A("### Manual review overrides (>100 px regions)")
        A("")
        A(f"Manual annotations changed **{int(ov.changed.sum()) if 'changed' in ov.columns else len(ov)}** >100 px "
          f"regions with **{int(ov.manual_points.sum())}** manual click points. Each reviewed region contributes its "
          "manual point count instead of the automated >100 px vision contribution; all other regions and fields keep "
          "the automated counts. The 5–100 px counts remain ASTRA-screened values.")
        A("")
        if mb is not None:
            cur7 = raw["repeat 2"][raw["repeat 2"].time == "7h"].sort_values("field")
            pre7 = mb[mb.time == "7h"].sort_values("field")
            A("| Field | Green automated → manual | Red automated → manual | Changed regions (G / R) | Manual points (G / R) | Field total automated → manual |")
            A("|---|---|---|---|---|---|")
            for fld in sorted(set(cur7.field.astype(int)) | set(pre7.field.astype(int))):
                crows = cur7[cur7.field.astype(int) == fld]
                prows = pre7[pre7.field.astype(int) == fld]
                if crows.empty:
                    continue
                c = crows.iloc[0]
                p = prows.iloc[0] if len(prows) else c
                og = ov[(ov.field.astype(int) == fld) & (ov.channel == "g")] if "field" in ov.columns else ov.iloc[0:0]
                orr = ov[(ov.field.astype(int) == fld) & (ov.channel == "r")] if "field" in ov.columns else ov.iloc[0:0]
                A(f"| {fld} | {int(p.live)} → {int(c.live)} | {int(p.dead)} → {int(c.dead)} | "
                  f"{len(og)} / {len(orr)} | {int(og.manual_points.sum()) if len(og) else 0} / "
                  f"{int(orr.manual_points.sum()) if len(orr) else 0} | {int(p.total)} → {int(c.total)} |")
            A("")
    A("### Outlier rule and field set (re-run on the current counts)")
    A("")
    A("Prior cell-level exclusions from the registry remain excluded. Within each repeat × time group the "
      "post-hoc screen flags a field when its total detection count is outside 0.4–2.5× the group median or its "
      "modified z-score (0.6745 × (x − median)/(MAD×1.4826)) exceeds 3.5 in absolute value; at most n−3 fields "
      "are removed so at least 3 included fields remain. Only total detection count is used. Status is "
      "recomputed on the present counts.")
    A("")
    removed = fields[fields.status != "included"].copy()
    A("| Repeat | Time | Field | Live | Dead | Total | Red fraction (%) | Group median | Ratio to median | Modified z | Action |")
    A("|---|---|---|---|---|---|---|---|---|---|---|")
    for _, r in removed.sort_values(["repeat", "time", "field"]).iterrows():
        A(f"| {r['repeat']} | {LAB.get(r['time'], r['time'])} | {int(r['field'])} | {int(r['live'])} | "
          f"{int(r['dead'])} | {int(r['total'])} | {r.red_fraction_pct:.1f} | {r.group_median_total:.0f} | "
          f"{_fmt(r.ratio_to_median)} | {_fmt(r.modified_z)} | {r.status} |")
    A("")
    A("Resulting fields per group (all ≥3): " + "; ".join(
        f"{c['repeat']} {LAB.get(c['time'], c['time'])}: {int(c.n_fields)} ({c.fields})"
        for _, c in cond.iterrows()) + ".")
    A("")
    A("### Counts and densities after outlier removal")
    A("")
    A("| Repeat | Time | Fields | Green detections (live proxy) | Red detections (dead proxy) | Total / field | Total density (×10⁶ detections cm⁻²) | Red fraction, pooled (%) | Red fraction, field mean ± SD (pp) |")
    A("|---|---|---|---|---|---|---|---|---|")
    for _, c in cond.iterrows():
        A(f"| {c['repeat']} | {LAB.get(c['time'], c['time'])} | {int(c.n_fields)} | "
          f"{c.live_mean:.1f} ± {c.live_sd:.1f} | {c.dead_mean:.1f} ± {c.dead_sd:.1f} | "
          f"{c.total_mean:.1f} ± {c.total_sd:.1f} | {c.total_density/1e6:.3f} ± {c.total_density_sd/1e6:.3f} | "
          f"{c.pooled_red:.2f} | {c.field_red_mean:.2f} ± {c.field_red_sd:.2f} |")
    A("")
    A("### Repeat 1 + repeat 2 equal-weight average (green and red densities ×10⁶ detections cm⁻²)")
    A("")
    A("| Time | R1 fields / R2 fields | Green density | Red density | Total density | Red fraction (%) | Green fraction (%) |")
    A("|---|---|---|---|---|---|---|")
    for _, r in av.iterrows():
        A(f"| {LAB.get(r['time'], r['time'])} | {int(r.n_fields_r1)} / {int(r.n_fields_r2)} | "
          f"{r.green_density/1e6:.3f} | {r.red_density/1e6:.3f} | {r.total_density/1e6:.3f} | "
          f"{r.red_fraction_pct:.2f} | {r.green_fraction_pct:.2f} |")
    A("")
    A("### Green + red stacked bar charts (outlier-trimmed fields)")
    A("")
    A("Green = SYTO 9-channel detections (live proxy), red = PI-channel detections (dead proxy); bars are stacked, "
      "error bars are SD of field totals, open symbols are individual fields and grey × are removed fields. The "
      "1+2 average is an equal-weight mean of the repeat 1 and repeat 2 group means at each time point (not a "
      "field-weighted pool); its error bars are the SD across all included fields from both repeats.")
    A("")
    A(f"![Figure 1. Repeat 1 — green + red stacked detection density, outlier-trimmed fields.]({_rel(fig_paths['stacked_repeat1'], out_dir)})")
    A("")
    A(f"![Figure 2. Repeat 2 — green + red stacked detection density, outlier-trimmed fields.]({_rel(fig_paths['stacked_repeat2'], out_dir)})")
    A("")
    A(f"![Figure 3. Repeat 1 + repeat 2 equal-weight average — green + red stacked detection density.]({_rel(fig_paths['stacked_repeat12avg'], out_dir)})")
    A("")
    A("Effect of removing outliers (untrimmed reference → trimmed):")
    A("")
    A("| Repeat | Time | Untrimmed density (×10⁶) | Trimmed density (×10⁶) | Untrimmed pooled red (%) | Trimmed pooled red (%) |")
    A("|---|---|---|---|---|---|")
    for _, c in cond.iterrows():
        u = untrim[(untrim.repeat == c["repeat"]) & (untrim.time == c["time"])]
        if len(u):
            u = u.iloc[0]
            A(f"| {c['repeat']} | {LAB.get(c['time'], c['time'])} | {u.total_density/1e6:.3f} | "
              f"{c.total_density/1e6:.3f} | {u.pooled_red:.2f} | {c.pooled_red:.2f} |")
    A("")
    A("### Field-level Welch tests (unadjusted, exploratory)")
    A("")
    A("| Scope | Pair | Fields A / B | p total | p green | p red | p red fraction |")
    A("|---|---|---|---|---|---|---|")
    for _, r in wel.iterrows():
        A(f"| {r['scope']} | {r['pair']} | {int(r.n_a)} / {int(r.n_b)} | {r.p_total:.4f} | "
          f"{r.p_live:.4f} | {r.p_dead:.4f} | {r.p_red_fraction:.4f} |")
    A("")
    A("### Notes and limits")
    A("")
    A("* The ASTRA screen is applied without manual ground-truth labels: thresholds come from ASTRA’s visual "
      "review and feature distributions, not from labelled objects. A 5–10 px component contains few pixels, and "
      "the rule can remove genuine dim bacteria; green objects are retained less often than red in several groups, "
      "so green/red counts, red fractions and viability percentages are screen-sensitive. Values are operational "
      "fluorescence detections, not verified cells or CFU.")
    A("* One coupon per time point per repeat; fields are sub-samples, not independent replicates. Welch p-values "
      "are unadjusted exploratory field-level comparisons; no time effect is established or excluded.")
    A("* Exposure differs between time points and between repeat-2 images; threshold is an absolute grey level. "
      "Green and red channels were counted independently without registration; overlap can double-count structures.")
    A("* The >100 px vision rule has no qualified human audit; the earlier blinded audit covered only the >500 px "
      "subset. Counts from different time points or repeats are not calibrated by exposure.")
    A("* Field-inclusion status is recomputed on the present counts; groups with exactly 3 included fields are "
      "descriptive and unstable. Untrimmed values are retained in the table above.")
    A("")
    A(f"![Figure 4. Combined repeat 1 and repeat 2 after obvious-outlier removal. Left: total detection density; "
      f"right: red fraction. Bars = group mean; open circles = individual fields; grey × = removed fields; error "
      f"bars = SD across fields.]({_rel(fig_paths['combined'], out_dir)})")
    A("")
    A("### Appendix — all fields and status")
    A("")
    A("| Repeat | Time | Field | Live | Dead | Total | Red fraction (%) | Status |")
    A("|---|---|---|---|---|---|---|---|")
    for _, r in fields.sort_values(["repeat", "time", "field"]).iterrows():
        A(f"| {r['repeat']} | {LAB.get(r['time'], r['time'])} | {int(r['field'])} | {int(r['live'])} | "
          f"{int(r['dead'])} | {int(r['total'])} | {r.red_fraction_pct:.1f} | {r.status} |")
    A("")
    md_path = os.path.join(out_dir, prefix + ".md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    out = {"markdown": md_path, "csv": csv_paths, "figures": fig_paths,
           "fields": fields, "condition_summary": cond, "welch": wel, "average": av, "untrimmed": untrim}
    if write_docx or write_pdf:
        from ._md_to_docx import md_to_docx
        docx_path = os.path.join(out_dir, prefix + ".docx")
        md_to_docx(md_path, docx_path, title=None)
        out["docx"] = docx_path
        if write_pdf:
            pdf_path = os.path.join(out_dir, prefix + ".pdf")
            _docx_to_pdf(docx_path, pdf_path)
            out["pdf"] = pdf_path
    if mirror:
        os.makedirs(os.path.join(mirror, "figures"), exist_ok=True)
        for p in [md_path, out.get("docx"), out.get("pdf")] + list(csv_paths.values()) + list(fig_paths.values()):
            if p and os.path.isfile(p):
                shutil.copy2(p, os.path.join(mirror, os.path.basename(p)))
                if p in fig_paths.values():
                    shutil.copy2(p, os.path.join(mirror, "figures", os.path.basename(p)))
    return out
