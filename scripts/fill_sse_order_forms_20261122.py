"""Fill the SSE order form templates for (a) 10 mm coverslips + Sylgard 184 (SLS) and (b) Sylgard 184 (Silmid)."""
import os, shutil, datetime
import openpyxl
from openpyxl.styles import Alignment
from openpyxl.worksheet.properties import PageSetupProperties

SHARED = r"F:\OneDrive - University of Dundee\Svetlana Zolotovskaya (Staff) 的文件 - Ruinong Pan_Antibacterial Surfaces"
SLS_TPL = os.path.join(SHARED, "Order form-ScientificLaboratorySupplies.xlsx")
OUT = r"F:\OneDrive - University of Dundee\Ruinong_Pan_Personal\LIVE-DEAD_流程诊断与采购_20261122\orders"
os.makedirs(OUT, exist_ok=True)

REASON = ("LIVE/DEAD viability staining of 10 x 10 mm stainless steel coupons: "
          "10 mm coverslips for wet-mount imaging and PDMS for single-face masking")

def clear_rows(ws, rows=(18, 19, 20, 21, 22, 23)):
    for r in rows:
        for col in ("A", "B", "C", "D", "E"):
            try:
                ws[f"{col}{r}"].value = None
            except AttributeError:
                pass  # merged-cell placeholder

def fill_row(ws, r, code, desc, qty, price):
    ws[f"A{r}"].value = code
    ws[f"B{r}"].value = desc
    ws[f"D{r}"].value = qty
    ws[f"E{r}"].value = price
    ws[f"A{r}"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws[f"B{r}"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws[f"D{r}"].alignment = Alignment(horizontal="center", vertical="center")
    ws[f"E{r}"].alignment = Alignment(horizontal="right", vertical="center")

def build(tpl, out_path, supplier, reason, items):
    wb = openpyxl.load_workbook(tpl)
    ws = wb["Sheet1"]
    ws["B4"] = datetime.date(2026, 11, 23)
    ws["B8"] = supplier
    # the template's reason field is the merged block C9:D10; keep it, just fill C9
    ws["C9"] = reason
    ws["C9"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    clear_rows(ws)
    # label the subtotal in H24, which otherwise sits directly above "Delivery Charge"
    ws["F24"] = "Net total (goods)"
    ws["F24"].alignment = Alignment(horizontal="right", vertical="center")
    for i, (code, desc, qty, price) in enumerate(items):
        r = 18 + i
        fill_row(ws, r, code, desc, qty, price)
        # description spans B:C like the template's other rows
        if i > 0 and f"B{r}:C{r}" not in [str(m) for m in ws.merged_cells.ranges]:
            ws.merge_cells(f"B{r}:C{r}")
    # one-page print: the template ships with no print area and 150% scale
    ws.print_area = "A1:H30"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.page_setup.scale = None
    ws.page_setup.paperSize = 9
    ws.page_setup.orientation = "portrait"
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    wb.calculation.fullCalcOnLoad = True
    wb.save(out_path)
    return out_path

sls = build(
    SLS_TPL,
    os.path.join(OUT, "Order form-ScientificLaboratorySupplies_20261123.xlsx"),
    "SCIENTIFIC LABORATORY SUPPLIES (https://www.scientificlabs.co.uk/)",
    "LIVE/DEAD staining: coverslips (MIC3330) + PDMS (63416.5S)",
    [
        ("MIC3330",
         "SLS Select Coverslips No 1.5, 10 mm diameter, circular, borosilicate glass, pack of 100",
         1, 20.40),
        ("63416.5S",
         "Dow SYLGARD(TM) 184 Silicone Elastomer Kit, 1.1 kg (base + curing agent, 10:1), for casting single-face masking wells",
         1, 313.00),
    ],
)

silmid = build(
    SLS_TPL,
    os.path.join(OUT, "Order form-Silmid-SYLGARD184_20261123.xlsx"),
    "SILMID (https://www.silmid.com/silicones/silicone-elastomers/dow-corning-sylgard-184-1-1kg-kit/)",
    "PDMS for single-face masking, SYLGARD 184 1.1 kg",
    [
        ("SG18400110",
         "Dow SYLGARD(TM) 184 Clear Silicone Elastomer, 1.1 kg kit (base + curing agent, 10:1), for casting single-face masking wells",
         1, 179.29),
    ],
)
print("built:", sls, os.path.getsize(sls))
print("built:", silmid, os.path.getsize(silmid))
