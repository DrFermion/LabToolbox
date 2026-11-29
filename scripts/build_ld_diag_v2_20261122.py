"""Build v2 memo: md -> docx (CJK fonts, fixed table widths) -> PDF via Word."""
import os, shutil, subprocess
from docx import Document
from docx.shared import Pt, Cm
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.enum.table import WD_ALIGN_VERTICAL

SRC = r"F:\OneDrive - University of Dundee\Ruinong_Pan_Personal\LIVE-DEAD_流程诊断与采购_20261122\LIVE-DEAD_流程修订_v2_20261122.md"
OUTDIR = os.path.dirname(SRC)
SCRATCH = os.path.join(os.environ.get("TEMP", r"C:\Users\PC\AppData\Local\Temp"), "ld_diag_v2")
os.makedirs(SCRATCH, exist_ok=True)
MD = os.path.join(SCRATCH, "v2.md"); DOCX = os.path.join(SCRATCH, "v2.docx"); PDF = os.path.join(SCRATCH, "v2.pdf")
shutil.copy2(SRC, MD)

MD2DOCX = r"C:\Users\PC\AppData\Local\hermes\skills\research\lab-supply-research\scripts\md2docx.py"
r = subprocess.run([r"C:\Users\PC\miniconda3\python.exe", MD2DOCX, MD, DOCX],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout, r.stderr)

doc = Document(DOCX)

def fix_rfonts(el, ea="宋体", asc="Calibri"):
    if hasattr(el, "get_or_add_rPr"):
        rPr = el.get_or_add_rPr()
    else:
        rPr = el._element.get_or_add_rPr()
    rf = rPr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rPr.append(rf)
    rf.set(qn("w:eastAsia"), ea)
    rf.set(qn("w:ascii"), asc); rf.set(qn("w:hAnsi"), asc)

for name, ea in [("Normal", "宋体"), ("Heading 1", "微软雅黑"), ("Heading 2", "微软雅黑"),
                 ("Heading 3", "微软雅黑"), ("List Bullet", "宋体")]:
    try:
        fix_rfonts(doc.styles[name], ea)
    except KeyError:
        pass
for p in doc.paragraphs:
    for run in p.runs:
        fix_rfonts(run._element)
for tbl in doc.tables:
    for row in tbl.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    fix_rfonts(run._element)

WIDTHS = {
    "#": [0.9, 4.2, 6.2, 6.5],
    "项": [2.6, 11.9, 3.3],
    "环节": [2.2, 5.0, 5.0, 5.6],
    "方案": [2.8, 4.5, 3.0, 3.7, 3.8],
}
for tbl in doc.tables:
    if not tbl.rows:
        continue
    head = tbl.rows[0].cells[0].text.strip()
    tbl.autofit = False
    tblPr = tbl._tbl.tblPr
    layout = tblPr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout"); tblPr.append(layout)
    layout.set(qn("w:type"), "fixed")
    ws = WIDTHS.get(head)
    if ws and len(ws) == len(tbl.columns):
        for row in tbl.rows:
            for ci, w in enumerate(ws):
                row.cells[ci].width = Cm(w)
    for row in tbl.rows:
        for cell in row.cells:
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

for name, size in [("Heading 1", 15), ("Heading 2", 12), ("Heading 3", 11)]:
    try:
        doc.styles[name].font.size = Pt(size)
        doc.styles[name].font.bold = True
    except KeyError:
        pass

doc.save(DOCX)

ps = f'''
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$d = $w.Documents.Open("{DOCX}", $false, $true)
$d.ExportAsFixedFormat("{PDF}", 17)
$p = $d.ComputeStatistics(2)
$d.Close($false)
$w.Quit()
Write-Output "PAGES=$p"
'''
psf = os.path.join(SCRATCH, "topdf.ps1")
open(psf, "w", encoding="utf-8-sig").write(ps)
p2 = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", psf],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
print(p2.stdout, p2.stderr)

out_docx = os.path.join(OUTDIR, "LIVE-DEAD_流程修订_v2_20261122.docx")
out_pdf = os.path.join(OUTDIR, "LIVE-DEAD_流程修订_v2_20261122.pdf")
shutil.copy2(DOCX, out_docx); shutil.copy2(PDF, out_pdf)
print("docx", os.path.getsize(out_docx), "pdf", os.path.getsize(out_pdf))
