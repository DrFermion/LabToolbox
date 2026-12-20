"""Pagination for the generated Word reports; no measurement or data handling."""
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph


def fit_figure(section, picture):
    """Scale down proportionally, leaving room for the heading and caption."""
    width = section.page_width - section.left_margin - section.right_margin
    height = section.page_height - section.top_margin - section.bottom_margin - Cm(3.5)
    factor = min(1, width / picture.width, height / picture.height)
    if factor <= 0:
        raise ValueError('No space for a figure within the page margins')
    if factor < 1:
        w, h = picture.width, picture.height
        picture.width, picture.height = int(w * factor), int(h * factor)


def _page_number(footer, command):
    run = footer.add_run()
    run.font.size = Pt(9)
    for kind in ('begin', 'end'):
        mark = OxmlElement('w:fldChar')
        mark.set(qn('w:fldCharType'), kind)
        run._r.append(mark)
        if kind == 'begin':
            code = OxmlElement('w:instrText')
            code.text = command
            run._r.append(code)


def paginate(doc, *, captions_below_tables=False):
    """Keep short tables together; repeat headers if Word splits a long one."""
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2)
    section.top_margin = section.bottom_margin = Cm(2)
    for picture in doc.inline_shapes:
        fit_figure(section, picture)
    paras = doc.paragraphs
    for before, after in zip(paras, paras[1:]):
        if before._p.xpath('.//w:drawing'):
            before.paragraph_format.keep_with_next = True
            after.paragraph_format.keep_together = True
    for table in doc.tables:
        if captions_below_tables:
            caption = table._tbl.getnext()
            if caption is not None and caption.tag == qn('w:p') and Paragraph(caption, doc).text.startswith('Table '):
                table._tbl.addprevious(caption)
        prev = table._tbl.getprevious()
        if prev is not None and prev.tag == qn('w:p'):
            Paragraph(prev, doc).paragraph_format.keep_with_next = True
        n = len(table.rows)
        for i, row in enumerate(table.rows):
            properties = row._tr.get_or_add_trPr()
            if not properties.xpath('./w:cantSplit'):
                properties.insert_element_before(OxmlElement('w:cantSplit'), 'w:trHeight', 'w:tblHeader')
            if i == 0 and not properties.xpath('./w:tblHeader'):
                properties.append(OxmlElement('w:tblHeader'))
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = i == 0 or (n <= 17 and i < n - 1)
                    p.paragraph_format.space_after = Pt(2)
                    for run in p.runs:
                        if run.font.size is None:
                            run.font.size = Pt(9)
    footer = section.footer.paragraphs[0]
    if not footer.text and not footer._p.xpath('.//w:instrText'):
        footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _page_number(footer, 'PAGE')
        footer.add_run(' / ')
        _page_number(footer, 'NUMPAGES')
