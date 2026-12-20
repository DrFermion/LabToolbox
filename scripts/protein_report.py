"""Data-only Word and Markdown renderer for the dated model scripts."""
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from scripts.report_layout import paginate


def _caption(doc, kind, ordinal, text):
    p = doc.add_paragraph(style='Caption')
    p.add_run(kind + ' ')
    for action in ('begin', 'separate', 'end'):
        tag = OxmlElement('w:fldChar')
        tag.set(qn('w:fldCharType'), action)
        p.add_run()._r.append(tag)
        if action == 'begin':
            code = OxmlElement('w:instrText')
            code.text = ' SEQ ' + kind + ' '
            p.add_run()._r.append(code)
        elif action == 'separate':
            p.add_run(str(ordinal))
    p.add_run('. ' + text)
    p.paragraph_format.keep_together = True
    return f'{kind} {ordinal}. {text}'


def render(out, stem, title, notes, tables, figures):
    """All table rows and figure paths must come from this run, not an archive."""
    doc = Document()
    doc.add_heading(title, 0)
    md = ['# ' + title]
    for note in notes:
        doc.add_paragraph(note)
        md.append(note)
    for i, (caption, header, rows) in enumerate(tables, 1):
        md.append(_caption(doc, 'Table', i, caption))
        table = doc.add_table(rows=0, cols=len(header))
        table.style = 'Light Shading Accent 1'
        lines = []
        for j, row in enumerate([header, *rows]):
            if len(row) != len(header):
                raise ValueError('Mismatched table width')
            cells = table.add_row().cells
            for cell, text in zip(cells, row):
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(2)
                r = p.add_run(str(text))
                r.bold = j == 0
                r.font.size = Pt(9)
            lines.append('| ' + ' | '.join(map(str, row)) + ' |')
            if j == 0:
                lines.append('|' + '---|' * len(header))
        md.append('\n'.join(lines))
    for i, (image, caption) in enumerate(figures, 1):
        doc.add_picture(str(image), width=Cm(16.9))
        md.extend([f'![]({image.name})', _caption(doc, 'Figure', i, caption)])
    paginate(doc)
    doc.save(out / (stem + '.docx'))
    (out / (stem + '.md')).write_text('\n\n'.join(md) + '\n', encoding='utf-8')


def diagnostics(series):
    negative = series[series.negative_root.eq(True)]
    missing = series.negative_root.isna().sum()
    rows = ', '.join(f'{r.surface}, day {r.day}' for r in negative.itertuples())
    return (f'Negative expressions before squaring: {rows or "none recorded"}. '
            f'Blocks without sign information: {missing}. A proxy computed from a negative '
            'root is retained for sensitivity only, not as a physical inversion.')
