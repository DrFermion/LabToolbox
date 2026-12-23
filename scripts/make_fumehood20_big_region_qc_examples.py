# -*- coding: utf-8 -*-
"""make_fumehood20_big_region_qc_examples.py — native-resolution contextual QC for >500 px vision crops.

For representative components from each consensus super-class, show:
  left  = native-resolution full-field crop (1:1 pixels, no resampling) with the component outline;
  right = isolated 512x512 crop used for the Flash vision call (auto contrast inside mask, 10 µm scale bar).
Saves PNGs + a multi-page PDF in <DS>/fumehood20_big_region_vision_20261221/qc/.
Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/make_fumehood20_big_region_qc_examples.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_common as common

import numpy as np
import pandas as pd
import tifffile
from PIL import Image
from scipy import ndimage as ndi
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle

DS = common.DS_ROOT
PKG = common.BIG_VISION_PKG
CROPS = os.path.join(PKG, 'crops')
QC = os.path.join(PKG, 'qc')
os.makedirs(QC, exist_ok=True)

# representative examples (repeat,time,field,ch,label) — selected from annotated majority classes
EXAMPLES = [
    ('repeat1', '7h', 5, 'g', 91),    # resolved A/F
    ('repeat2', '5h', 4, 'g', 48),    # resolved A/F big cluster
    ('repeat2', '3h', 3, 'r', 503),   # dense saturated aggregate E
    ('repeat2', '5h', 1, 'g', 49),    # out-of-focus ring artifact B
    ('repeat2', '3h', 1, 'g', 38),    # diffuse haze artifact C
    ('repeat1', '7h', 6, 'r', 4),     # streak artifact D
    ('repeat2', '3h', 1, 'g', 199),   # uncertain / low-count
    ('repeat1', '5h', 5, 'g', 141),   # mixed F
]


def main():
    ann = common.load_big_region_annotations()
    raw = {}
    for rep in ('repeat1', 'repeat2'):
        ic = 'imagej_counts_clumpsplit' + ('_repeat2' if rep == 'repeat2' else '')
        raw[rep] = pd.read_csv(os.path.join(DS, ic, 'livedead_raw_counts.csv'))
    pdf_path = os.path.join(QC, 'fumehood20_big_region_vision_context_QC_20261221.pdf')
    with PdfPages(pdf_path) as pdf:
        for rep, t, f, ch, lab in EXAMPLES:
            m = ann[(ann.repeat_key == rep) & (ann.time == t) & (ann.field == int(f)) &
                    (ann.channel == ch) & (ann.label == int(lab))]
            if len(m) != 1:
                raise ValueError(f'example annotation missing/not unique: {(rep, t, f, ch, lab)}')
            a = m.iloc[0]
            dirn = 'repeat 1' if rep == 'repeat1' else 'repeat 2'
            r = raw[rep][(raw[rep].time == t) & (raw[rep].field == int(f))].iloc[0]
            im = tifffile.imread(os.path.join(DS, dirn, r['g_image' if ch == 'g' else 'r_image']))
            c = im[..., 1 if ch == 'g' else 0]
            bg = int(np.bincount(c.ravel()).argmax())
            mask = c >= bg + 40
            labarr, _ = ndi.label(mask, np.ones((3, 3)))
            comp = labarr == int(lab)
            ys, xs = np.where(comp)
            y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
            # native 600x600 context window centred on component
            win = 600
            cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
            ya = max(0, min(cy - win // 2, c.shape[0] - win))
            xa = max(0, min(cx - win // 2, c.shape[1] - win))
            native = c[ya:ya + win, xa:xa + win]
            ncomp = comp[ya:ya + win, xa:xa + win]
            iso = Image.open(os.path.join(CROPS, a['crop_file'])).convert('RGB')
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 6.7),
                                           gridspec_kw={'width_ratios': [1.15, 1.0]})
            vm = max(60, float(np.percentile(native, 99.7)))
            ax1.imshow(native, cmap='gray', vmin=0, vmax=vm, interpolation='nearest')
            if ncomp.any():
                ax1.contour(ncomp.astype(float), levels=[0.5], colors=['#ff9a00'], linewidths=0.9)
            ax1.set_title(f'native-resolution context (1:1 px, {win}×{win} window)', fontsize=10)
            ax1.set_xticks([]); ax1.set_yticks([])
            ax2.imshow(iso, interpolation='nearest')
            ax2.set_title('isolated 512×512 crop used for the Flash vision call', fontsize=10)
            ax2.set_xticks([]); ax2.set_yticks([])
            title = (f"{rep} · {t} field {int(f)} · {ch} channel · label {int(lab)} · {int(a['area_px']):,} px · "
                     f"{a['consensus_superclass']} (votes {a['vision_votes_class']}, counts {a['vision_votes_count']}; "
                     f"resolved {int(a['resolved_count_final'])}, primary {int(a['primary_contribution'])})")
            fig.suptitle(title, fontsize=10.5)
            fig.tight_layout(rect=(0, 0, 1, 0.94))
            png = os.path.join(QC, f"vision_context_{rep}_{t}_f{int(f)}_{ch}_L{int(lab)}.png")
            fig.savefig(png, dpi=150)
            pdf.savefig(fig)
            plt.close(fig)
            print('saved', png)
    print('PDF', pdf_path)


if __name__ == '__main__':
    main()
