# -*- coding: utf-8 -*-
"""build_ecoli_comparison_pdf.py — 把 3 张对比图合成一个 PDF (无正文文字, 每页一张图)
页序: (1) 过往盖玻片 control 3 组 vs 本次   (2) 本次 vs Yuhua 论文 S.S (不同单位, 左右轴)   (3) 红比例 (proxy) 对比 (a)(b)
输出: <20261218 dataset>/ecoli_control_comparisons_20261218.pdf + personal + mirror
用法: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" scripts/build_ecoli_comparison_pdf.py
"""
from __future__ import annotations

import os

import fitz  # PyMuPDF

BASE = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
        'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test')
DS_NEW = os.path.join(BASE, 'LIVE-DEAD_316L-control-fumehood-20min_20261218')
FIG = os.path.join(DS_NEW, 'figures')
MIRROR = 'E:/LabToolbox/output/ecoli_control_comparison_20261218'
PERSONAL = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            'LIVE-DEAD_fumehood20_repeat1_20261218')
FIGS = ['ecoli_control_comparison_clumpsplit_20261218.png',
        'ecoli_control_vs_yuhua_20261218.png',
        'ecoli_mortality_comparison_20261218.png']
OUT_NAME = 'ecoli_control_comparisons_20261218.pdf'


def main():
    doc = fitz.open()
    for name in FIGS:
        p = os.path.join(FIG, name)
        img = fitz.Pixmap(p)
        # A4 landscape in points
        pw, ph = 841.89, 595.28
        page = doc.new_page(width=pw, height=ph)
        margin = 16
        avail_w, avail_h = pw - 2 * margin, ph - 2 * margin
        scale = min(avail_w / img.width, avail_h / img.height)
        w, h = img.width * scale, img.height * scale
        rect = fitz.Rect((pw - w) / 2, (ph - h) / 2, (pw + w) / 2, (ph + h) / 2)
        page.insert_image(rect, filename=p)
    out = os.path.join(DS_NEW, OUT_NAME)
    doc.set_metadata({'title': '316L control comparisons (detection proxies) — 20261218 repeat 1'})
    doc.save(out, deflate=True)
    doc.close()
    for d in (PERSONAL, MIRROR):
        os.makedirs(d, exist_ok=True)
        import shutil
        shutil.copy2(out, os.path.join(d, OUT_NAME))
    d2 = fitz.open(out)
    print('pages', d2.page_count, 'size', os.path.getsize(out), 'bytes')
    print('saved', out)


if __name__ == '__main__':
    main()
