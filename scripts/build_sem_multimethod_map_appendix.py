# -*- coding: utf-8 -*-
"""Collect the per-field tile-map sheets into one browsable PDF appendix.

Each page is one (dataset, rule) sheet: the fields of that dataset with their
2 um windows coloured green (regular) / yellow (irregular) / red (no texture).
"""
import argparse
import glob
import os

import matplotlib
matplotlib.use("Agg")
import numpy as np
import matplotlib.image as mpimg  # noqa: F401
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

ORDER = ["S1", "S2", "S3", "S4", "S5", "S6"]
GROUPS = ["650nm_LIPSS", "650nm_NP", "515nm_LIPSS"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    sheets = []
    for g in GROUPS:
        for m in ORDER:
            p = os.path.join(a.out, f"figA_{m}_{g}_maps.png")
            if os.path.exists(p):
                sheets.append(p)
    extra = sorted(glob.glob(os.path.join(a.out, "figA_*_maps.png")))
    for p in extra:
        if p not in sheets:
            sheets.append(p)
    if not sheets:
        raise SystemExit("no appendix sheets found")

    pdf = os.path.join(a.out, "SEM_multimethod_quality_map_appendix_20261123.pdf")
    MAXW = 1500                      # keep the appendix file emailable
    with PdfPages(pdf) as out:
        for p in sheets:
            from PIL import Image
            im = Image.open(p).convert("RGB")
            if im.width > MAXW:
                im = im.resize((MAXW, int(im.height * MAXW / im.width)), Image.LANCZOS)
            img = np.asarray(im)
            h, w = img.shape[:2]
            fig = plt.figure(figsize=(11.7, 11.7 * h / w + 0.4))    # A4 landscape width
            ax = fig.add_axes([0.01, 0.01, 0.98, 0.98])
            ax.imshow(img)
            ax.axis("off")
            out.savefig(fig, dpi=90)
            plt.close(fig)
    print("appendix pdf:", pdf, os.path.getsize(pdf), "bytes,", len(sheets), "sheets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
