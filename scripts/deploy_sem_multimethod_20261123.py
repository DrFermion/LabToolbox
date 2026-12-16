# -*- coding: utf-8 -*-
"""Deploy the multi-method SEM quality report (2026-11-23) to the shared and personal folders.

Layout created in both places:
    SEM_multimethod_quality_report_20261123.docx / .pdf
    SEM_multimethod_quality_map_appendix_20261123.pdf
    report_en.md
    tiles_metrics.csv, per_image.csv, calibration.json
    figures/            (fig1..fig5 + the twelve per-field map sheets)
    scripts/            (the three analysis scripts, for reproduction)
    README_CN_EN.md
"""
import os
import shutil

SRC = r"E:\LabToolbox\output\sem_multimethod_20261123"
SHARED = (r"F:\OneDrive - University of Dundee\Svetlana Zolotovskaya (Staff) 的文件 - "
          r"Ruinong Pan_Antibacterial Surfaces\SEM-EDX graphics\01_reports_and_metadata"
          r"\SEM_multimethod_quality_20261123")
PERSONAL = (r"F:\OneDrive - University of Dundee\Ruinong_Pan_Personal"
            r"\SEM多方法质量横评_20261123")
SCRIPTS = [
    r"E:\LabToolbox\scripts\sem_quality_multimethod_20261123.py",
    r"E:\LabToolbox\scripts\sem_quality_multimethod_figs_20261123.py",
    r"E:\LabToolbox\scripts\build_sem_multimethod_report.py",
    r"E:\LabToolbox\scripts\build_sem_multimethod_map_appendix.py",
]

README = """# SEM texture quality: six local rules and two whole-field rules compared

**Date** 2026-11-23 · Ruinong Pan (SSEN, University of Dundee)

## What this is / 这是什么
Eight quality rules scored on the same 2 um windows of three SEM datasets
(515 nm LIPSS reference, 650 nm LIPSS, 650 nm nanopillars): six rules that
produce a per-window map (green = regular, yellow = irregular, red = no texture)
and two whole-field rules that can only give one verdict per image.
三个数据集的同一批 2 um 窗口上横评八条判据：六条能出逐窗口图（绿=正常、黄=不规律、
红=无形貌），两条只能对整张图给一个结论。

## Files / 文件
- `SEM_multimethod_quality_report_20261123.pdf` — the report (10 pages, English)
- `SEM_multimethod_quality_map_appendix_20261123.pdf` — every field of every
  dataset under all six mapping rules (one sheet per rule per dataset)
- `report_en.md` — same text as markdown
- `tiles_metrics.csv` — one row per window (46 194 rows): all six scores + classes
- `per_image.csv` — composition per field
- `calibration.json` — thresholds and the reference percentiles they were anchored on
- `figures/` — report figures and the twelve map sheets
- `scripts/` — the three scripts that regenerate everything from the raw SEM images

## Headline numbers / 主要数字
- 515 nm reference: 94 % regular under the composite rule (S1), 98 % under
  coherence alone (S2), 75 % under the spectral rules (S3/S4)
- 650 nm LIPSS: 36 % (S1) up to 57 % (S5, autocorrelation). The spread is a
  property of the rules, not of the sample: S5 never checks the period, S3/S4
  check nothing else.
- 650 nm nanopillars: 19 % (S1); S5 drops to 2 % because a 2-D lattice has no
  single ripple normal for its autocorrelation.

## Reproduce / 复现
```
set PYTHONPATH=            # the Hermes PYTHONPATH overlay breaks miniconda numpy
C:\\Users\\PC\\miniconda3\\python.exe scripts\\sem_quality_multimethod_20261123.py --out <out>
C:\\Users\\PC\\miniconda3\\python.exe scripts\\sem_quality_multimethod_figs_20261123.py --out <out>
C:\\Users\\PC\\miniconda3\\python.exe scripts\\build_sem_multimethod_map_appendix.py --out <out>
C:\\Users\\PC\\miniconda3\\python.exe scripts\\build_sem_multimethod_report.py --out <out>
```
Raw images: `SEM-EDX graphics/02_SEM_raw_images/{SEM_515nm-LIPSS-nanopillar_20260622,SEM_650nm-LIPSS-nanopillars_20261026-20261120}`.
"""


def deploy(dst):
    os.makedirs(dst, exist_ok=True)
    os.makedirs(os.path.join(dst, "figures"), exist_ok=True)
    os.makedirs(os.path.join(dst, "scripts"), exist_ok=True)
    n = 0
    for f in ("SEM_multimethod_quality_report_20261123.docx",
              "SEM_multimethod_quality_report_20261123.pdf",
              "SEM_multimethod_quality_map_appendix_20261123.pdf",
              "report_en.md", "tiles_metrics.csv", "per_image.csv", "calibration.json"):
        p = os.path.join(SRC, f)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(dst, f)); n += 1
    for f in sorted(os.listdir(SRC)):
        if f.startswith("fig") and f.endswith(".png"):
            shutil.copy2(os.path.join(SRC, f), os.path.join(dst, "figures", f)); n += 1
    for p in SCRIPTS:
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(dst, "scripts", os.path.basename(p))); n += 1
    with open(os.path.join(dst, "README_CN_EN.md"), "w", encoding="utf-8") as fh:
        fh.write(README)
    n += 1
    return n


if __name__ == "__main__":
    for dst in (SHARED, PERSONAL):
        cnt = deploy(dst)
        print(f"{dst}: {cnt} files")
        for root, _d, files in os.walk(dst):
            rel = os.path.relpath(root, dst)
            print(f"  {rel}/: {len(files)} files")
