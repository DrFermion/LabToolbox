"""Fill the SSE order form for Agar Scientific: 3 x 15x15 mm square coverglasses + 3 x 200 mm long tweezers.

Follows the same template/procedure as fill_sse_order_forms_20261122.py (SSE order form -> SSEOrders@dundee.ac.uk).
Prices: Agar Scientific website, GBP, checked 2026-11-23 (net; the site does not state VAT treatment on the
product page, so the form uses the standard-rate 20 % line like the earlier orders).
"""
import datetime
import os

import openpyxl
from openpyxl.styles import Alignment
from openpyxl.worksheet.properties import PageSetupProperties

SHARED = r"F:\OneDrive - University of Dundee\Svetlana Zolotovskaya (Staff) 的文件 - Ruinong Pan_Antibacterial Surfaces"
TPL = os.path.join(SHARED, "Order form-ScientificLaboratorySupplies.xlsx")
OUT = r"F:\OneDrive - University of Dundee\Ruinong_Pan_Personal\LIVE-DEAD_流程诊断与采购_20261122\orders"
OUTFILE = os.path.join(OUT, "Order form-AgarScientific_20261123.xlsx")

SUPPLIER = "AGAR SCIENTIFIC (https://www.agarscientific.com/)"
REASON = ("LIVE/DEAD viability staining of 10 x 10 mm coupons: 15 x 15 mm square coverglasses "
          "(3 packs) + 200 mm long tweezers for lifting coupons/coverslips out of wells")

ITEMS = [
    ("NI-AGL46S15-00",
     "Square coverglasses, 15 x 15 mm, No. 2 thickness (0.19-0.23 mm), optical-quality borosilicate, "
     "optically clean (Agar cat. AGL46S15); pack of 100",
     3, 5.27),
    ("AGT5022",
     "Long stainless steel tweezers, 200 mm, slim shaft, blunt tips - for retrieving samples from deep "
     "wells and containers",
     3, 13.28),
]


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


def build():
    wb = openpyxl.load_workbook(TPL)
    ws = wb["Sheet1"]
    ws["B4"] = datetime.date(2026, 11, 23)
    ws["B8"] = SUPPLIER
    ws["C9"] = REASON
    ws["C9"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    clear_rows(ws)
    ws["F24"] = "Net total (goods)"
    ws["F24"].alignment = Alignment(horizontal="right", vertical="center")
    for i, (code, desc, qty, price) in enumerate(ITEMS):
        r = 18 + i
        fill_row(ws, r, code, desc, qty, price)
        if i > 0 and f"B{r}:C{r}" not in [str(m) for m in ws.merged_cells.ranges]:
            ws.merge_cells(f"B{r}:C{r}")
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
    wb.save(OUTFILE)
    return ws


if __name__ == "__main__":
    ws = build()
    net = sum(q * p for _, _, q, p in ITEMS)
    print("saved:", OUTFILE, os.path.getsize(OUTFILE), "bytes")
    for i, (code, desc, q, p) in enumerate(ITEMS):
        r = 18 + i
        print(f"  row{r}: {ws[f'A{r}'].value} | qty {ws[f'D{r}'].value} | £{ws[f'E{r}'].value} "
              f"| F formula {ws[f'F{r}'].value} | G {ws[f'G{r}'].value} | H {ws[f'H{r}'].value}")
    print(f"  expected: net £{net:.2f}  VAT £{net * 0.2:.2f}  total £{net * 1.2:.2f}")
    print("  summary cells:", ws["F25"].value, ws["F26"].value, ws["F27"].value, ws["F28"].value)
