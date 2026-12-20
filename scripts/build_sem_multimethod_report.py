# -*- coding: utf-8 -*-
"""Multi-method SEM texture-quality benchmark, stage 3: Word report + PDF.

Reads stage-1 CSVs (tiles_metrics.csv, per_image.csv, calibration.json) and the
stage-2 figures, and writes a Word report with embedded figures, real Word
tables and figure/table captions, then exports PDF through Word COM.

Everything numeric is taken from the data files; nothing is transcribed by hand.
"""
from __future__ import annotations

import argparse
from datetime import date
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from labtoolbox.semtexture.benchmark import read_tables, spearman  # noqa: E402
from scripts.report_layout import fit_figure, paginate  # noqa: E402
from docx import Document                                     # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT                 # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH                  # noqa: E402
from docx.shared import Pt, Inches                   # noqa: E402

GROUP_TITLE = {
    "515nm_LIPSS": "515 nm LIPSS (reference batch)",
    "650nm_LIPSS": "650 nm LIPSS",
    "650nm_NP": "650 nm nanopillars",
}
METHODS = [
    ("S1", "semtexture composite (own method)"),
    ("S2", "structure-tensor coherence"),
    ("S3", "local 2-D FFT prominence"),
    ("S4", "local 1-D profile FFT prominence"),
    ("S5", "autocorrelation side-lobe"),
    ("S6", "orientation dispersion (DLOA-style)"),
]


# --------------------------------------------------------------------------- #
def load(out):
    tiles, per, calib = read_tables(out)
    return per, len(tiles), calib


def coupon_key(group, row):
    if group == "515nm_LIPSS":
        return os.path.splitext(row["image"])[0].replace("_e", "")
    return row["coupon"] or row["field"].split("/")[0]


def frac(rows, m, cls):
    vals = [float(r[f"{m}_{cls}"]) for r in rows]
    return float(np.mean(vals)) if vals else float("nan")


def add_table(doc, header, rows, widths=None, font=8.5):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, h in enumerate(header):
        hdr[i].text = ""
        run = hdr[i].paragraphs[0].add_run(str(h))
        run.bold = True
        run.font.size = Pt(font)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(str(v))
            run.font.size = Pt(font)
    if widths:
        for r in t.rows:
            for i, w in enumerate(widths):
                r.cells[i].width = Inches(w)
    return t


def add_fig(doc, path, caption, width=6.3):
    if path is None:  # table-only export
        return
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    picture = doc.add_picture(str(path), width=Inches(width))
    fit_figure(doc.sections[0], picture)
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.paragraphs[-1].paragraph_format.keep_with_next = True   # keep caption on the same page
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_together = True
    run = p.add_run(caption)
    run.italic = True
    run.font.size = Pt(9)


def para(doc, text, size=10.5, bold=False, italic=False, space_after=6):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    p.paragraph_format.space_after = Pt(space_after)
    return p


# --------------------------------------------------------------------------- #
def build(out, figures):
    per, n_tiles, calib = load(out)
    groups = [g for g in GROUP_TITLE if any(r["group"] == g for r in per)]

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10.5)

    ttl = doc.add_heading("Quality assessment of laser-textured SEM fields: six local rules and two whole-field rules compared on identical pixels", level=0)
    ttl.alignment = WD_ALIGN_PARAGRAPH.LEFT
    para(doc, f"Multi-method comparison · generated {date.today().isoformat()}",
         size=10, italic=True)

    # ---------------- 1 scope ------------------------------------------------
    doc.add_heading("1  Scope and data", level=1)
    n_fields = len(per)
    tile_um = float(calib["tile_um"])
    reference = GROUP_TITLE[calib["reference_group"]]
    para(doc,
         f"The analysis covers {n_fields} fields across {len(groups)} groups. The six local rules use "
         f"the same {n_tiles} valid windows of nominal side length {tile_um:g} µm. Two whole-field "
         "rules return one verdict per field. Local classes are regular, irregular and no texture.")
    rows = []
    for g in groups:
        gg = [r for r in per if r["group"] == g]
        coupons = len({coupon_key(g, r) for r in gg})
        px = sorted({round(float(r["pixel_nm"]), 2) for r in gg})
        periods = [float(r["period_nm"]) for r in gg if r["period_nm"] and np.isfinite(float(r["period_nm"]))]
        rows.append([GROUP_TITLE[g], len(gg), coupons,
                     ", ".join(f"{p:.2f}" for p in px),
                     f"{np.median(periods):.0f}" if periods else "n/a"])
    add_table(doc, ["group", "fields", "coupons", "pixel size (nm/px)", "median period (nm)"], rows,
              widths=[2.0, 0.7, 0.8, 1.4, 1.3])
    para(doc, "Table 1. Images grouped by surface. The period is the median of the finite field estimates; "
              "window fractions refer to the area covered by valid non-overlapping windows.", size=9, italic=True)

    # ---------------- 2 methods --------------------------------------------
    doc.add_heading("2  Methods", level=1)
    rows = [
        ["S1", "order + period + angle + autocorrelation, all inside tolerance",
         "directional but one gate outside tolerance", "no directional structure", "yes, per window"],
        ["S2", f"C ≥ {calib['coherence_green']:.2f}", f"{calib['coherence_floor']:.2f} ≤ C < {calib['coherence_green']:.2f}",
         f"C < {calib['coherence_floor']:.2f}", "yes"],
        ["S3", f"band peak / median ≥ {calib['prom2d_green']:.2f}", "1 ≤ ratio < threshold", "no peak above band background", "yes"],
        ["S4", f"band peak / median ≥ {calib['snr1d_green']:.2f}", "1 ≤ ratio < threshold", "no peak above band background", "yes"],
        ["S5", f"side-lobe ≥ {calib['ac_green']:.3f}", "0.10 ≤ side-lobe < threshold", "side-lobe < 0.10", "yes"],
        ["S6", f"angular SD ≤ {calib['sdtheta_green_deg']:.0f}°", f"{calib['sdtheta_green_deg']:.0f}–{calib['sdtheta_yellow_deg']:.0f}°",
         f"> {calib['sdtheta_yellow_deg']:.0f}°", "yes"],
        ["G1", "whole-field 2-D radial FFT above the same prominence threshold", "—", "below it", "no"],
        ["G2", "mean window prominence above the same threshold", "—", "below it", "no"],
    ]
    add_table(doc, ["#", "regular (green)", "irregular (yellow)", "no texture (red)", "localises?"], rows,
              widths=[0.4, 2.4, 1.6, 1.7, 0.9])
    para(doc, "Table 2. S1 combines several criteria; S2–S6 each classify one property. "
              "G1 and G2 assign classes to whole images, not windows.", size=9, italic=True)

    doc.add_heading("2.1  Processing and calibration", level=2)
    para(doc, "The six local rules use the same field after footer removal and high-pass filtering. "
              "S1 compares each window with the period families fitted to its field, with tolerances "
              "adapted to texture type. C denotes orientation coherence. S2 tests C; S3 and S4 use "
              "spectral peak-to-background ratios in two dimensions and in a profile, respectively. "
              "S5 measures autocorrelation strength. S6 measures angular dispersion. G1 uses radial "
              "spectral prominence on the full field; G2 averages finite S3 scores within each field.")
    para(doc, f"The reference is {reference}. The S3, S4 and S5 cut-offs are reference percentiles, "
              "not external acceptance limits.")
    rows = [
        ["local 2-D FFT prominence (S3)", f"{calib['prom2d_green']:.2f}",
         f"25th percentile of {calib['n_reference_tiles']} reference windows"],
        ["local 1-D profile FFT (S4)", f"{calib['snr1d_green']:.2f}", "same anchoring"],
        ["autocorrelation side-lobe (S5)", f"{calib['ac_green']:.3f}", "same anchoring"],
        ["structure-tensor coherence (S2)", f"{calib['coherence_green']:.2f}", "module preset, calibrated 2026-11-03"],
        ["orientation dispersion (S6)", f"{calib['sdtheta_green_deg']:.0f}°", "Sladek 2023 DLOA scale"],
    ]
    add_table(doc, ["statistic", "green threshold", "origin"], rows, widths=[2.6, 1.2, 3.0])
    para(doc, "Table 3. Thresholds. The reference batch distributions (5th/25th/50th/75th/95th percentile) are "
              f"stored in calibration.json: 2-D prominence {calib['prom2d_percentiles_ref']['5']:.2f} / "
              f"{calib['prom2d_percentiles_ref']['25']:.2f} / {calib['prom2d_percentiles_ref']['50']:.2f} / "
              f"{calib['prom2d_percentiles_ref']['75']:.2f} / {calib['prom2d_percentiles_ref']['95']:.2f}; "
              f"autocorrelation {calib['ac_percentiles_ref']['5']:.2f} / {calib['ac_percentiles_ref']['25']:.2f} / "
              f"{calib['ac_percentiles_ref']['50']:.2f} / {calib['ac_percentiles_ref']['75']:.2f} / "
              f"{calib['ac_percentiles_ref']['95']:.2f}.", size=9, italic=True)

    # ---------------- 3 results --------------------------------------------
    doc.add_heading("3  Results", level=1)
    doc.add_heading("3.1  Composition of the field area", level=2)
    para(doc, "Mean area fraction (regular / irregular / no texture, %) over the fields of each group:")
    rows = []
    for g in groups:
        gg = [r for r in per if r["group"] == g]
        row = [GROUP_TITLE[g], len(gg)]
        for m, _name in METHODS:
            row.append(f"{frac(gg, m, 'green')*100:.0f} / {frac(gg, m, 'yellow')*100:.0f} / "
                       f"{frac(gg, m, 'red')*100:.0f}")
        rows.append(row)
    add_table(doc, ["group", "fields"] + [m for m, _ in METHODS], rows,
              widths=[1.9, 0.6] + [0.78] * len(METHODS), font=8)
    para(doc, "Table 4. Mean percentages over fields, in class order. Each field receives equal weight.",
         size=9, italic=True)
    for group in groups:
        rows = [r for r in per if r["group"] == group]
        scores = [100 * frac(rows, method, "green") for method, _ in METHODS]
        para(doc, f"{GROUP_TITLE[group]}: the mean regular fraction ranges from {min(scores):.1f} % "
                  f"to {max(scores):.1f} % across rules; S1 gives {scores[0]:.1f} %.")

    add_fig(doc, figures.get("f3"), "Figure 1. Method comparison: mean area fraction per group for the six "
                                    "localising rules. Bars of one group are adjacent; the label above each bar "
                                    "is the method.", width=6.4)
    add_fig(doc, figures.get("f2"), "Figure 2. Composition per coupon (mean over the fields of that coupon), one "
                                    "panel per method. Dotted vertical lines separate groups.", width=6.5)

    doc.add_heading("3.2  Tile maps", level=2)
    add_fig(doc, figures.get("f1"), "Figure 3. Tile-level quality maps of the median field of each group under "
                                    "the six localising rules. Green = regular, yellow = irregular, red = no "
                                    "texture.", width=6.5)
    para(doc, "The displayed field is selected by its S1 regular fraction. It represents one field, "
              "not a mean image or an additional coupon.")

    doc.add_heading("3.3  Whole-field rules", level=2)
    rows = []
    for g in groups:
        gg = [r for r in per if r["group"] == g]
        c1 = [int(float(r["G1_class"])) for r in gg]
        c2 = [int(float(r["G2_class"])) for r in gg]
        rows.append([GROUP_TITLE[g], len(gg),
                     f"{c1.count(2)} / {c1.count(1)} / {c1.count(0)}",
                     f"{c2.count(2)} / {c2.count(1)} / {c2.count(0)}"])
    add_table(doc, ["group", "fields", "G1 regular/irregular/none", "G2 regular/irregular/none"], rows,
              widths=[2.2, 0.7, 2.0, 2.0])
    para(doc, "Table 5. Whole-field verdicts (counts of fields).", size=9, italic=True)
    add_fig(doc, figures.get("f4"), "Figure 4. Whole-field rules produce one verdict per image, so the stacked "
                                    "bar of a field is 0 % or 100 % by construction: they cannot report coverage.",
            width=6.4)

    doc.add_heading("3.4  Agreement between rules", level=2)
    keys = [m for m, _ in METHODS]
    vecs = {k: [float(r[f"{k}_green"]) for r in per] for k in keys}
    pairs = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            pairs.append((f"{a}–{b}", spearman(vecs[a], vecs[b])))
    pairs.sort(key=lambda t: t[1])
    add_table(doc, ["method pair", "Spearman ρ of the per-field regular fraction"],
              [[p, f"{v:+.2f}"] for p, v in pairs], widths=[2.0, 3.4])
    para(doc, "Table 6. Rank agreement. ρ is computed across all fields; values near 1 mean the two rules rank "
              "the fields in the same order even if their absolute fractions differ.", size=9, italic=True)
    s34 = dict(pairs).get("S3–S4", float("nan"))
    s26 = dict(pairs).get("S2–S6", float("nan"))
    s12 = dict(pairs).get("S1–S2", float("nan"))
    para(doc,
         f"Across fields, the two spectral rules give S3–S4 rho = {s34:+.2f}. The correlation between "
         f"coherence and orientation dispersion is S2–S6 rho = {s26:+.2f}; that between the composite "
         f"and coherence is S1–S2 rho = {s12:+.2f}. Ties receive average ranks. These are field-level "
         "correlations, not rankings of independent coupons.", size=10)
    add_fig(doc, figures.get("f5"), "Figure 5. Rank correlation matrix between the six localising rules.",
            width=4.8)

    doc.add_heading("4  Interpretation and limits", level=1)
    para(doc, "Alignment and spectral periodicity are different observables. A strongly aligned field "
              "can have a weak spectral peak, and a strong shell need not indicate a single direction. "
              "Neither whole-field score identifies the position of a defect.")
    para(doc, "The threshold reference, finite window size and pixel calibration enter the estimates. "
              "Fractions describe valid windows; a change in the fraction of excluded area can change "
              "their denominator. Agreement between rules is not a measurement of absolute accuracy.")

    docx_path = os.path.join(out, "SEM_multimethod_quality_report_20261123.docx")
    paginate(doc, captions_below_tables=True)
    doc.save(docx_path)
    return docx_path


def to_pdf(docx_path):
    docx_path = os.path.abspath(docx_path)
    import win32com.client as win32
    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    pdf = os.path.splitext(docx_path)[0] + ".pdf"
    try:
        doc = word.Documents.Open(docx_path, ReadOnly=True, AddToRecentFiles=False)
        doc.Fields.Update()
        doc.ExportAsFixedFormat(pdf, 17)          # wdExportFormatPDF
        doc.Close(False)
    finally:
        word.Quit()
    return pdf


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()
    figs = {k: os.path.join(a.out, v) for k, v in {
        "f1": "fig1_maps_representative.png", "f2": "fig2_composition_stacked.png",
        "f3": "fig3_method_comparison.png", "f4": "fig4_global_methods.png",
        "f5": "fig5_agreement.png"}.items()}
    p = build(a.out, figs)
    print("docx:", p, os.path.getsize(p))
    if not a.no_pdf:
        print("pdf:", to_pdf(p))
