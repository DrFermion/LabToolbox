"""Build the LIVE/DEAD diagnosis + procurement memo (md -> docx with CJK fonts, then PDF via Word)."""
import os, shutil, subprocess, sys
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.oxml.ns import qn

SRC = r"F:\OneDrive - University of Dundee\Ruinong_Pan_Personal\LIVE-DEAD_流程诊断与采购_20261122\LIVE-DEAD_诊断与采购_20261122.md"
OUTDIR = r"F:\OneDrive - University of Dundee\Ruinong_Pan_Personal\LIVE-DEAD_流程诊断与采购_20261122"
SCRATCH = os.path.join(os.environ.get("TEMP", r"C:\Users\PC\AppData\Local\Temp"), "ld_diag_build")
os.makedirs(SCRATCH, exist_ok=True)
MD_ASCII = os.path.join(SCRATCH, "memo.md")
DOCX_ASCII = os.path.join(SCRATCH, "memo.docx")
shutil.copy2(SRC, MD_ASCII)

MD2DOCX = r"C:\Users\PC\AppData\Local\hermes\skills\research\lab-supply-research\scripts\md2docx.py"
r = subprocess.run([r"C:\Users\PC\miniconda3\python.exe", MD2DOCX, MD_ASCII, DOCX_ASCII],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout, r.stderr)
assert os.path.exists(DOCX_ASCII)

doc = Document(DOCX_ASCII)

def set_eastasia(style_or_run, ea="宋体", ascii_="Calibri"):
    rPr = style_or_run._element.get_or_add_rPr()
    rf = rPr.find(qn("w:rFonts"))
    if rf is None:
        from docx.oxml import OxmlElement
        rf = OxmlElement("w:rFonts")
        rPr.append(rf)
    rf.set(qn("w:ascii"), ascii_)
    rf.set(qn("w:hAnsi"), ascii_)
    rf.set(qn("w:eastAsia"), ea)

# body / headings styles
for name, ea, ascii_ in [("Normal", "宋体", "Calibri"),
                         ("Heading 1", "微软雅黑", "Calibri"),
                         ("Heading 2", "微软雅黑", "Calibri"),
                         ("Heading 3", "微软雅黑", "Calibri"),
                         ("List Bullet", "宋体", "Calibri")]:
    try:
        st = doc.styles[name]
        set_eastasia(st, ea, ascii_)
    except KeyError:
        pass

for p in doc.paragraphs:
    for run in p.runs:
        rPr = run._element.get_or_add_rPr()
        rf = rPr.find(qn("w:rFonts"))
        if rf is None:
            from docx.oxml import OxmlElement
            rf = OxmlElement("w:rFonts"); rPr.append(rf)
        rf.set(qn("w:eastAsia"), "宋体")
        if not rf.get(qn("w:ascii")):
            rf.set(qn("w:ascii"), "Calibri")
            rf.set(qn("w:hAnsi"), "Calibri")
for tbl in doc.tables:
    for row in tbl.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    rPr = run._element.get_or_add_rPr()
                    rf = rPr.find(qn("w:rFonts"))
                    if rf is None:
                        from docx.oxml import OxmlElement
                        rf = OxmlElement("w:rFonts"); rPr.append(rf)
                    rf.set(qn("w:eastAsia"), "宋体")
                    rf.set(qn("w:ascii"), "Calibri"); rf.set(qn("w:hAnsi"), "Calibri")

# ---- fixed column widths + heading sizes ----
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.shared import Cm as _Cm

WIDTHS = {
    "容器": [3.1, 2.1, 1.8, 2.1, 2.1, 6.6],
    "用途": [2.3, 4.0, 2.5, 3.4, 1.1, 2.9, 1.6],
    "#": [0.8, 3.2, 5.4, 6.8, 1.6],
    "排序": [1.1, 4.4, 6.5, 5.8],
    "编号": [1.1, 2.5, 6.6, 4.0, 3.6],
    "采购": [3.8, 6.0, 8.0],
    "块间 log SD": [4.2, 2.72, 2.72, 2.72, 2.72, 2.72],
}
for tbl in doc.tables:
    if not tbl.rows:
        continue
    head = tbl.rows[0].cells[0].text.strip()
    tbl.autofit = False
    tblPr = tbl._tbl.tblPr
    layout = tblPr.find(qn("w:tblLayout"))
    if layout is None:
        from docx.oxml import OxmlElement
        layout = OxmlElement("w:tblLayout"); tblPr.append(layout)
    layout.set(qn("w:type"), "fixed")
    ws = WIDTHS.get(head)
    if ws and len(ws) == len(tbl.columns):
        for row in tbl.rows:
            for ci, w in enumerate(ws):
                row.cells[ci].width = _Cm(w)
    for row in tbl.rows:
        for cell in row.cells:
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

for name, size in [("Heading 1", 15), ("Heading 2", 12), ("Heading 3", 11)]:
    try:
        doc.styles[name].font.size = Pt(size)
        doc.styles[name].font.bold = True
    except KeyError:
        pass

doc.save(DOCX_ASCII)

# ---- PDF via Word COM (ASCII paths only) ----
PDF_ASCII = os.path.join(SCRATCH, "memo.pdf")
ps = f'''
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$d = $w.Documents.Open("{DOCX_ASCII}", $false, $true)
$d.ExportAsFixedFormat("{PDF_ASCII}", 17)
$pages = $d.ComputeStatistics(2)
$d.Close($false)
$w.Quit()
Write-Output "PAGES=$pages"
'''
psfile = os.path.join(SCRATCH, "topdf.ps1")
open(psfile, "w", encoding="utf-8-sig").write(ps)
p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", psfile],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print(p.stdout, p.stderr)

DOCX_OUT = os.path.join(OUTDIR, "LIVE-DEAD_诊断与采购_20261122.docx")
PDF_OUT = os.path.join(OUTDIR, "LIVE-DEAD_诊断与采购_20261122.pdf")
shutil.copy2(DOCX_ASCII, DOCX_OUT)
if os.path.exists(PDF_ASCII):
    shutil.copy2(PDF_ASCII, PDF_OUT)
print("docx:", DOCX_OUT, os.path.getsize(DOCX_OUT))
print("pdf :", PDF_OUT, os.path.getsize(PDF_OUT) if os.path.exists(PDF_OUT) else "MISSING")
