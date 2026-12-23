# -*- coding: utf-8 -*-
"""build_fumehood20_recheck_note.py — build docx/pdf for the 2026-12-20 recount note
and copy the note set into the personal folder.

Usage: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/build_fumehood20_recheck_note.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from md_to_docx import md_to_docx  # noqa: E402

OUT = r'E:/LabToolbox/output/fumehood20_recheck_20261220'
PERSONAL = (r'F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
            r'LIVE-DEAD_fumehood20_repeat1_20261218')
STEM = 'fumehood20_recheck_note_20261220'


def to_pdf(docx_path: str, pdf_path: str) -> bool:
    try:
        import win32com.client as win32
    except Exception as exc:  # pragma: no cover
        print('!! win32com unavailable:', exc)
        return False
    tmpdir = os.path.join(tempfile.gettempdir(), 'fumehood20_recheck_docx')
    os.makedirs(tmpdir, exist_ok=True)
    tmp_docx = os.path.join(tmpdir, 'note.docx')
    tmp_pdf = os.path.join(tmpdir, 'note.pdf')
    shutil.copy2(docx_path, tmp_docx)
    try:
        word = win32.Dispatch('Word.Application')
        word.Visible = False
        doc = word.Documents.Open(tmp_docx)
        doc.ExportAsFixedFormat(tmp_pdf, 17)
        doc.Close(False)
        word.Quit()
        shutil.copy2(tmp_pdf, pdf_path)
        return True
    except Exception as exc:  # pragma: no cover
        print('!! PDF failed:', exc)
        try:
            word.Quit()
        except Exception:
            pass
        return False


def main() -> None:
    md_path = os.path.join(OUT, STEM + '.md')
    docx_path = os.path.join(OUT, STEM + '.docx')
    pdf_path = os.path.join(OUT, STEM + '.pdf')
    md_to_docx(md_path, docx_path, title=None)
    ok = to_pdf(docx_path, pdf_path)
    print('docx ok:', docx_path)
    print('pdf ok:', ok)

    os.makedirs(PERSONAL, exist_ok=True)
    for p in (md_path, docx_path, pdf_path):
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(PERSONAL, os.path.basename(p)))
    sol_src = os.path.join(OUT, 'sol', 'sol_recheck_report.md')
    if os.path.exists(sol_src):
        shutil.copy2(sol_src, os.path.join(PERSONAL, 'fumehood20_recheck_20261220_detailed_review.md'))
    print('copied to personal folder')


if __name__ == '__main__':
    main()
