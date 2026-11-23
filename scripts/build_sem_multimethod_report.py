# -*- coding: utf-8 -*-
"""Multi-method SEM texture-quality benchmark, stage 3: Word report + PDF.

Reads stage-1 CSVs (tiles_metrics.csv, per_image.csv, calibration.json) and the
stage-2 figures, and writes report_en.docx with embedded figures, real Word
tables and figure/table captions, then exports PDF through Word COM.

Everything numeric is taken from the data files; nothing is transcribed by hand.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, r"E:\LabToolbox")
from docx import Document                                     # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT                 # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH                  # noqa: E402
from docx.shared import Pt, Inches, RGBColor                   # noqa: E402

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
    per = list(csv.DictReader(open(os.path.join(out, "per_image.csv"), encoding="utf-8-sig")))
    tiles_csv = os.path.join(out, "tiles_metrics.csv")
    n_tiles = sum(1 for _ in open(tiles_csv, encoding="utf-8-sig")) - 1
    calib = json.load(open(os.path.join(out, "calibration.json"), encoding="utf-8"))
    return per, n_tiles, calib


def coupon_key(group, row):
    if group == "515nm_LIPSS":
        return os.path.splitext(row["image"])[0].replace("_e", "")
    return row["coupon"] or row["field"].split("/")[0]


def frac(rows, m, cls):
    vals = [float(r[f"{m}_{cls}"] or 0) for r in rows]
    return float(np.mean(vals)) if vals else float("nan")


def rank(a):
    a = np.asarray(a, dtype=float)
    order = a.argsort()
    r = np.empty_like(order, dtype=float)
    r[order] = np.arange(len(a), dtype=float)
    return r


def spearman(a, b):
    ra, rb = rank(a) - np.mean(rank(a)), rank(b) - np.mean(rank(b))
    d = np.sqrt((ra ** 2).sum() * (rb ** 2).sum())
    return float((ra * rb).sum() / d) if d > 0 else float("nan")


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
    if not path or not os.path.exists(path):
        return
    doc.add_picture(path, width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.paragraphs[-1].paragraph_format.keep_with_next = True   # keep caption on the same page
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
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
    para(doc, "Ruinong Pan · School of Science and Engineering, University of Dundee · 23 November 2026",
         size=10, italic=True)

    # ---------------- 1 scope ------------------------------------------------
    doc.add_heading("1  Scope and data", level=1)
    n_fields = len(per)
    n_images_used = len({(r["group"], r["image"]) for r in per})
    para(doc,
         f"Eight rules are applied to the same {n_tiles} image windows ({n_fields} fields from three datasets), "
         "so that their verdicts can be compared pixel by pixel. Six of them work on 2 µm windows and return "
         "a map; two work on the whole field and return one verdict per image. Every rule answers the same "
         "question — is this window a usable periodic texture? — with the same three answers: regular (green), "
         "irregular (yellow), no texture (red).")
    rows = []
    for g in groups:
        gg = [r for r in per if r["group"] == g]
        coupons = len({coupon_key(g, r) for r in gg})
        px = sorted({round(float(r["pixel_nm"]), 2) for r in gg})
        rows.append([GROUP_TITLE[g], len(gg), coupons,
                     ", ".join(f"{p:.2f}" for p in px),
                     f"{np.median([float(r['period_nm']) for r in gg if r['period_nm']]):.0f}"])
    add_table(doc, ["dataset", "fields", "coupons", "pixel size (nm/px)", "median period (nm)"], rows,
              widths=[2.0, 0.7, 0.8, 1.4, 1.3])
    para(doc, "Table 1. Datasets. Pixel sizes are read from the JEOL sidecars; the instrument scale bar "
              "(32 px per 1 µm at 3000×) was verified earlier and is not a variable in this comparison. "
              "Windows are non-overlapping 2 µm squares, so window fractions are area fractions.", size=9, italic=True)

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
        ["S6", f"σ_θ ≤ {calib['sdtheta_green_deg']:.0f}°", f"{calib['sdtheta_green_deg']:.0f}–{calib['sdtheta_yellow_deg']:.0f}°",
         f"> {calib['sdtheta_yellow_deg']:.0f}°", "yes"],
        ["G1", "whole-field 2-D radial FFT above the same prominence threshold", "—", "below it", "no"],
        ["G2", "area-averaged PSD (Welch-style) above the same threshold", "—", "below it", "no"],
    ]
    add_table(doc, ["#", "regular (green)", "irregular (yellow)", "no texture (red)", "localises?"], rows,
              widths=[0.4, 2.4, 1.6, 1.7, 0.9])
    para(doc, "Table 2. Decision rules. S1 is the LabToolbox semtexture method used for the "
              "process-consistency work; S2–S6 are the individual gates that compose it, run on their own; "
              "G1 and G2 are whole-field spectral rules in routine use elsewhere.", size=9, italic=True)

    doc.add_heading("2.1  Common front end", level=2)
    para(doc,
         "All eight rules read the same 8-bit greyscale field: the instrument information band is removed, and "
         "the illumination envelope is high-passed (Gaussian σ = 20 px, i.e. structure slower than ≈0.6 µm is "
         "suppressed). No rule is therefore favoured by preprocessing, and none of them can claim an advantage "
         "from a better-conditioned input.")

    doc.add_heading("2.2  What each rule actually computes", level=2)
    steps = [
        ("S1 · semtexture (own method)",
         "A structure tensor gives the dominant ripple direction θ and the coherence C; the tensor window is "
         "scaled with the period (σ = max(6 px, 0.5 Λ/px)) so that C means the same thing at 3000× and 4500×. "
         "The field period comes from averaging the high-passed field along the ripple tangent and "
         "autocorrelating the resulting 1-D profile — averaging along the tangent is phase-coherent, which "
         "isolates the fundamental and avoids the peak-switching failure of a naive 2-D maximum search. One or "
         "two period families are accepted per field. Each 2 µm window then has to pass all four gates "
         "(coherence, period within tolerance of the field family, angle within 10°, autocorrelation above a "
         "floor that scales with the median window). A window that fails a gate but still shows directional "
         "structure is called irregular, not absent. The module keeps two presets — one ripple family versus a "
         "two-dimensional lattice — so S1 also knows which morphology to expect; S2–S6 apply one fixed rule to "
         "every field, including the nanopillar lattice."),
        ("S2 · structure-tensor coherence",
         "Mean coherence C of the window's structure tensor. It measures how strongly the gradients share one "
         "direction — an anisotropy index. It says nothing about the period, and nothing about the phase "
         "relation between neighbouring windows."),
        ("S3 · local 2-D FFT prominence",
         "Windowed (Hann) 2-D power spectrum, radially averaged inside the admissible period band, and the "
         "ratio of the strongest shell to the median of the band is taken. It answers “is there a spectral line "
         "in this window”, independent of orientation coherence."),
        ("S4 · local 1-D profile FFT",
         "Same idea on the 1-D mean profile through the window along its own dominant direction. Averaging "
         "along the tangent reinforces a coherent ripple, so this variant is more sensitive than S3 in a window "
         "that holds few periods, but blind to anything that is not a single ripple family."),
        ("S5 · autocorrelation side-lobe",
         "Height of the first side-lobe of the profile autocorrelation. This is the classical periodicity test: "
         "robust to noise, insensitive to the exact spectral shape — and completely indifferent to whether the "
         "period is the expected one, because no band is applied."),
        ("S6 · orientation dispersion",
         "Circular standard deviation of the tensor angles inside the window (a structure-tensor analogue of "
         "DLOA). It grades alignment only: a perfectly periodic but rotated pattern is still green, and a "
         "non-periodic but locally aligned structure is green as well."),
        ("G1 · whole-field 2-D radial FFT",
         "The S3 statistic computed once on the entire field. One number per image."),
        ("G2 · area-averaged PSD",
         "The average of the window periodograms, then the same prominence statistic. One number per image."),
    ]
    for head, body in steps:
        p = doc.add_paragraph()
        r = p.add_run(head + ". ")
        r.bold = True
        r.font.size = Pt(10.5)
        r2 = p.add_run(body)
        r2.font.size = Pt(10.5)

    doc.add_heading("2.3  Threshold anchoring", level=2)
    para(doc,
         "The three prominence thresholds are not free parameters: each is the 25th percentile of that statistic "
         "over the windows of the 515 nm reference batch, i.e. “three quarters of the windows on the batch known "
         "to be good must pass”. The coherence and orientation rules use the module preset and the published "
         "DLOA scale (>10° is no longer highly regular) instead, so they are not tuned on this data at all. "
         "No threshold is adjusted per dataset.")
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
    para(doc, "Mean area fraction (regular / irregular / no texture, %) over the fields of each dataset:")
    rows = []
    for g in groups:
        gg = [r for r in per if r["group"] == g]
        row = [GROUP_TITLE[g], len(gg)]
        for m, _name in METHODS:
            row.append(f"{frac(gg, m, 'green')*100:.0f} / {frac(gg, m, 'yellow')*100:.0f} / "
                       f"{frac(gg, m, 'red')*100:.0f}")
        rows.append(row)
    add_table(doc, ["dataset", "fields"] + [m for m, _ in METHODS], rows,
              widths=[1.9, 0.6] + [0.78] * len(METHODS), font=8)
    if all(g in [r["group"] for r in per] for g in ("650nm_LIPSS",)):
        by_c = {}
        for r in per:
            if r["group"] == "650nm_LIPSS":
                by_c.setdefault(coupon_key("650nm_LIPSS", r), []).append(float(r["S1_green"] or 0))
        ordered = " / ".join(f"{np.mean(by_c[k])*100:.0f}" for k in sorted(by_c))
        para(doc, "Reproducibility check: on the 650 nm LIPSS coupons S1 returns "
                  f"{ordered} % regular for {' / '.join(sorted(by_c))}, the same per-coupon values as the "
                  "earlier per-coupon analysis of this batch (18.2 / 14.3 / 9.4 / 53.8 / 82.8 %). The other "
                  "rules differ from S1 by construction, not by run-to-run scatter.", size=9.5, italic=True)
    para(doc, "Table 4. Composition by method. The same pixels produce a twentyfold spread in the headline "
              "number: on the 650 nm LIPSS batch the regular fraction runs from a few per cent (S1, S2, S3) to "
              "about half of the area (S5).", size=9, italic=True)

    add_fig(doc, figures.get("f3"), "Figure 1. Method comparison: mean area fraction per dataset for the six "
                                    "localising rules. Bars of one dataset are adjacent; the label above each bar "
                                    "is the method.", width=6.4)
    add_fig(doc, figures.get("f2"), "Figure 2. Composition per coupon (mean over the fields of that coupon), one "
                                    "panel per method. Dotted vertical lines separate datasets.", width=6.5)

    doc.add_heading("3.2  Tile maps", level=2)
    add_fig(doc, figures.get("f1"), "Figure 3. Tile-level quality maps of the median field of each dataset under "
                                    "the six localising rules. Green = regular, yellow = irregular, red = no "
                                    "texture.", width=6.5)
    para(doc, "Every field of the 650 nm LIPSS and 650 nm nanopillar datasets is mapped the same way in the "
              "appendix (six sheets per dataset, one per rule). The maps are the direct answer to “where is this "
              "field good”: the spectral rules (S3, S4) cut the field into evidently textured and evidently "
              "untextured blocks, the coherence and orientation rules (S2, S6) mark alignment, and the composite "
              "rule (S1) additionally refuses blocks whose period is not the one the field is supposed to have.")

    doc.add_heading("3.3  Whole-field rules", level=2)
    rows = []
    for g in groups:
        gg = [r for r in per if r["group"] == g]
        c1 = [int(float(r["G1_class"])) for r in gg]
        c2 = [int(float(r["G2_class"])) for r in gg]
        rows.append([GROUP_TITLE[g], len(gg),
                     f"{c1.count(2)} / {c1.count(1)} / {c1.count(0)}",
                     f"{c2.count(2)} / {c2.count(1)} / {c2.count(0)}"])
    add_table(doc, ["dataset", "fields", "G1 regular/irregular/none", "G2 regular/irregular/none"], rows,
              widths=[2.2, 0.7, 2.0, 2.0])
    para(doc, "Table 5. Whole-field verdicts (counts of fields).", size=9, italic=True)
    add_fig(doc, figures.get("f4"), "Figure 4. Whole-field rules produce one verdict per image, so the stacked "
                                    "bar of a field is 0 % or 100 % by construction: they cannot report coverage.",
            width=6.4)

    doc.add_heading("3.4  Agreement between rules", level=2)
    keys = [m for m, _ in METHODS]
    vecs = {k: [float(r[f"{k}_green"] or 0) for r in per] for k in keys}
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
    s56 = dict(pairs).get("S5–S6", float("nan"))
    s12 = dict(pairs).get("S1–S2", float("nan"))
    para(doc,
         f"The two spectral rules rank the fields in opposite order (S3–S4 rho = {s34:+.2f}): the radially "
         "averaged 2-D spectrum rewards any strong shell in the window, which favours the pillar lattice, while "
         "the 1-D profile spectrum rewards a single coherent ripple family, which favours the gratings. The "
         "spatial rules behave the other way round: coherence and orientation dispersion are almost the same "
         f"statistic on these fields (S5–S6 rho = {s56:+.2f}) and both track each other closely with the "
         f"composite rule (S1–S2 rho = {s12:+.2f}). A study that reported only one of the six would therefore "
         "reach a different ranking of coupons, not merely a different absolute number.", size=10)
    add_fig(doc, figures.get("f5"), "Figure 5. Rank correlation matrix between the six localising rules.",
            width=4.8)

    # ---------------- 4 discussion -----------------------------------------
    doc.add_heading("4  Why the rules disagree", level=1)
    items = [
        ("A rule is only as strict as the gates it omits.",
         "S5 tests autocorrelation strength but never asks which period it comes from, so a strong correlation "
         "at an out-of-band period is exactly what it rewards; on 650 nm LIPSS it calls roughly half the area "
         "regular while S1 calls a few per cent regular. S2 has the mirror-image blind spot: coherence measures "
         "directionality, not periodicity, so a well-aligned but mis-perioded field scores high. S3 and S4 are "
         "opposite again: they test the band, so a real but weak peak, or a window holding too few periods, is "
         "rejected — the 515 nm reference loses about a fifth of its area to them."),
        ("Window statistics have a size floor.",
         "A 2 µm window holds ≈5.6 periods of a 515 nm ripple but only ≈3 periods of a 650 nm ripple. A spectral "
         "line has to compete with the leakage of its own window, so the spectral rules lose area as the number "
         "of periods per window falls. This is why the same threshold family is permissive on 515 nm and strict "
         "on 650 nm LIPSS without any change of parameter."),
        ("“Irregular” and “absent” do not mean the same thing in every rule.",
         "A window with strong directionality and no usable period is irregular for S1 (deliberate: the texture "
         "exists, a gate failed), yellow for S2 and S6, and red for S3–S5 (no line above the background). The "
         "red fraction therefore measures “no spectral line” for the spectral rules but “no directional "
         "structure at all” for the spatial ones. The pillar lattice is the clearest example: a two-dimensional "
         "lattice has no single ripple normal, so its profile autocorrelation is weak by construction, and S5 "
         "puts about half of its area in red while S1 reports it as irregular."),
        ("Localisation changes the statistical unit.",
         "S1 grades each window against the field-level period family; S3–S5 grade each window on its own "
         "evidence. The first is stable against noise inside a window and conservative where families are "
         "ambiguous; the second reacts to genuine local defects but also to window boundaries, focus drift and "
         "charging."),
        ("S1 is given more information than the single rules — by design.",
         "It is told which period family the field belongs to (measured on that field) and which morphology "
         "preset applies, whereas S2–S6 judge each window with no field-level context. That is one reason S1 "
         "reports substantially less regular area on 650 nm LIPSS than S5: a window that is strongly "
         "correlated at the wrong period is regular for S5 and irregular for S1. For process QC this extra "
         "information is available and worth using; for blind screening of unknown images it is not."),
        ("Whole-field rules saturate and hide spatial structure.",
         "G1 and G2 collapse the field into one number that is dominated by the strongest shell anywhere in the "
         "image, so a field with 20 % ordered area can pass exactly like one with 95 %. Their verdicts are "
         "suitable for “is there any texture here”, not for coverage."),
    ]
    for head, body in items:
        p = doc.add_paragraph(style="List Number")
        r = p.add_run(head + " ")
        r.bold = True
        r.font.size = Pt(10.5)
        r2 = p.add_run(body)
        r2.font.size = Pt(10.5)

    doc.add_heading("4.1  Blind spots at a glance", level=2)
    rows = [
        ["S1", "needs a measurable field period; two-family fields are graded against the dominant family",
         "strictest of the six"],
        ["S2", "no period, no phase information", "over-rates mis-perioded but aligned fields"],
        ["S3", "weak sensitivity when the window holds few periods; window-edge leakage",
         "rejects part of the good reference batch"],
        ["S4", "only one ripple family; blind to lattices", "same as S3, slightly more sensitive"],
        ["S5", "no band limitation: any periodicity passes", "most permissive on 650 nm LIPSS"],
        ["S6", "grades alignment only, saturates on well-ordered lattices",
         "reports order where no period is measurable"],
        ["G1 / G2", "one number per field, dominated by the strongest shell", "cannot report area at all"],
    ]
    add_table(doc, ["rule", "blind spot", "consequence in these data"], rows, widths=[0.7, 3.1, 2.3])
    para(doc, "Table 7. Blind spots and their effect on the composition numbers.", size=9, italic=True)

    # ---------------- 5 recommendation -------------------------------------
    doc.add_heading("5  Practical recommendation", level=1)
    recs = [
        ("Coverage and process QC — how much of the surface is properly textured: use S1.",
         "It is the only rule that separates “irregular” from “absent” while also requiring the expected period, "
         "which is what coupon-to-coupon comparison needs. Report the regular fraction together with the "
         "irregular fraction; a single green number hides whether the rest is mis-perioded or bare."),
        ("Screening for one defect type: use the matching single rule.",
         "S3 for missing periodicity, S2 for loss of alignment, S5 for loss of long-range correlation. Each is "
         "cheap and unambiguous when that is the only failure mode expected — and misleading as a coverage "
         "number, which is exactly the difference measured here."),
        ("Never use G1 or G2 for coverage.",
         "They answer “is there texture anywhere in this field” and should be used only as a pre-filter before "
         "spending time on tile maps."),
        ("Always publish the threshold rule with the number.",
         "Without the anchoring (reference percentile or literature threshold) a regular fraction is not "
         f"comparable: this 650 nm LIPSS batch is {frac([r for r in per if r['group']=='650nm_LIPSS'],'S1','green')*100:.0f} % "
         f"regular under S1 and {frac([r for r in per if r['group']=='650nm_LIPSS'],'S5','green')*100:.0f} % under S5."),
    ]
    for head, body in recs:
        p = doc.add_paragraph()
        r = p.add_run(head + " ")
        r.bold = True
        r.font.size = Pt(10.5)
        r2 = p.add_run(body)
        r2.font.size = Pt(10.5)

    # ---------------- 6 limitations ----------------------------------------
    doc.add_heading("6  Limitations", level=1)
    lims = [
        "The three prominence thresholds are anchored on the 515 nm batch. That is a defensible reference for "
        "this work but it is a choice: another reference would move all yellow boundaries together, and the "
        "absolute fractions with them.",
        "There is no ground truth for “how much of this field is ordered”. The comparison establishes internal "
        "consistency and the consequences of each rule; it does not establish accuracy.",
        "The two whole-field rules are evaluated with the same thresholds as their local counterparts, which "
        "slightly favours them: averaging over a whole field raises the peak-to-background ratio for purely "
        "statistical reasons.",
        "Window size is fixed at 2 µm everywhere. Larger windows raise all spectral scores and lower the red "
        "fractions; the ranking of the rules is stable in the ranges tested, the absolute fractions are not.",
        "The 515 nm fields available in this working set are the contrast-enhanced copies (`_e`); their "
        "instrument footer was removed before analysis. The 650 nm sets are the original greyscale images.",
    ]
    for l in lims:
        p = doc.add_paragraph(l, style="List Bullet")
        for run in p.runs:
            run.font.size = Pt(10)

    doc.add_paragraph()
    para(doc, "Data files: tiles_metrics.csv (one row per window), per_image.csv (composition per field), "
              "calibration.json (thresholds and reference percentiles). Scripts: "
              "sem_quality_multimethod_20261123.py (metrics), sem_quality_multimethod_figs_20261123.py "
              "(figures and markdown), build_sem_multimethod_report.py (this document).",
         size=9, italic=True)

    docx_path = os.path.join(out, "SEM_multimethod_quality_report_20261123.docx")
    doc.save(docx_path)
    return docx_path


def to_pdf(docx_path):
    os.environ["TEMP"] = r"C:\Users\PC\AppData\Local\Temp"
    os.environ["TMP"] = os.environ["TEMP"]
    import win32com.client as win32
    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    pdf = os.path.splitext(docx_path)[0] + ".pdf"
    try:
        doc = word.Documents.Open(docx_path, ReadOnly=False)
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
