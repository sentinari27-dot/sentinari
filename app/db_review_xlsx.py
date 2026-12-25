import io
from typing import Any

import openpyxl
from openpyxl.chart import RadarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill


def generate_peer_review_xlsx_bytes(report: dict[str, Any]) -> bytes:
    """Build an editable 4-tab Excel (.xlsx) workbook with live formulas and a RadarChart."""
    wb = openpyxl.Workbook()
    hdr_fill = PatternFill("solid", fgColor="0F172A")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    sub_fill = PatternFill("solid", fgColor="F1F5F9")
    bold_font = Font(bold=True, size=10)
    wrap_top = Alignment(wrap_text=True, vertical="top")

    # --- TAB 1: 36-ITEM EVALUATION RUBRIC ---
    ws1 = wb.active
    ws1.title = "1. Peer Review Rubric"
    ws1.append(["DOUBLE-BLIND PEER REVIEW EVALUATION RUBRIC"])
    ws1["A1"].font = Font(bold=True, size=13)
    ws1.append(["Research Title:", report.get("manuscript_title", ""), "Reference Number:", report.get("reference_number", "")])
    ws1.append(["Reviewer ID (Blind):", report.get("reviewer_id", ""), "Date Submitted:", report.get("submitted_date", "")])
    ws1.append(["Scoring Scale: 0 = Not Met | 1 = Partially Met | 2 = Fully Met"])
    ws1.append([])

    headers1 = ["Main Content Categories", "Items / Vectors Assessed", "Evidence from Review (Page, Line, Quotes)", "Score Achieved (0-2)", "Max Score", "Result %"]
    ws1.append(headers1)
    for col_idx in range(1, 7):
        c = ws1.cell(row=6, column=col_idx)
        c.fill, c.font = hdr_fill, hdr_font

    last_cat = ""
    for r in report.get("rows") or []:
        cat = str(r.get("category") or "")
        cat_label = cat if cat != last_cat else ""
        last_cat = cat
        ev_text = f"{r.get('evidence', '')}\n\n• {r.get('note', '')}"
        row_idx = ws1.max_row + 1
        ws1.append([cat_label, r.get("item", ""), ev_text, int(r.get("score", 0)), 2, f"=IF(E{row_idx}>0, D{row_idx}/E{row_idx}, 0)"])
        ws1.cell(row=row_idx, column=1).font = bold_font
        ws1.cell(row=row_idx, column=2).alignment = wrap_top
        ws1.cell(row=row_idx, column=3).alignment = wrap_top
        ws1.cell(row=row_idx, column=6).number_format = "0%"

    end_row = ws1.max_row
    tot_row = end_row + 1
    ws1.append(["TOTAL MARK ALLOCATED", "", "", f"=SUM(D7:D{end_row})", f"=SUM(E7:E{end_row})", f"=D{tot_row}/E{tot_row}"])
    for col_idx in range(1, 7):
        ws1.cell(row=tot_row, column=col_idx).font = bold_font
        ws1.cell(row=tot_row, column=col_idx).fill = sub_fill
    ws1.cell(row=tot_row, column=6).number_format = "0.0%"

    ws1.append(["EDITORIAL RECOMMENDATION", report.get("decision", ""), "", "", "", ""])
    for col, w in zip(["A", "B", "C", "D", "E", "F"], [24, 38, 56, 16, 12, 12]):
        ws1.column_dimensions[col].width = w

    # --- TAB 2: 7-VECTOR RADAR PERFORMANCE ENVELOPE ---
    ws2 = wb.create_sheet("2. 7-Vector Radar")
    ws2.append(["DOUBLE-BLIND PEER REVIEW: 7-VECTOR RADAR (SPIDER) PERFORMANCE ENVELOPE"])
    ws2["A1"].font = Font(bold=True, size=12)
    ws2.append(["Category / Assessment Dimension", "Reviewer 1 Score (%) (Gemma)", "Reviewer 2 Score (%) (Benchmark)"])
    for col_idx in range(1, 4):
        ws2.cell(row=2, column=col_idx).fill = hdr_fill
        ws2.cell(row=2, column=col_idx).font = hdr_font

    for c in report.get("category_summary") or []:
        ws2.append([c["category"], float(c["r1_pct"]), float(c["r2_pct"])])

    r2_end = ws2.max_row
    ws2.append(["MEAN RADAR PERFORMANCE", f"=AVERAGE(B3:B{r2_end})", f"=AVERAGE(C3:C{r2_end})"])
    for col_idx in range(1, 4):
        ws2.cell(row=r2_end + 1, column=col_idx).font = bold_font
        ws2.cell(row=r2_end + 1, column=col_idx).fill = sub_fill

    chart = RadarChart()
    chart.type = "filled"
    chart.title = "7-Vector Peer Review Envelope (Gemma vs. Benchmark)"
    chart.style = 10
    data_ref = Reference(ws2, min_col=2, max_col=3, min_row=2, max_row=r2_end)
    cats_ref = Reference(ws2, min_col=1, min_row=3, max_row=r2_end)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    chart.width, chart.height = 16, 11
    ws2.add_chart(chart, "E2")
    for col, w in zip(["A", "B", "C"], [32, 26, 26]):
        ws2.column_dimensions[col].width = w
    # --- TAB 3: WEIGHTED CATEGORY SCORING & INTER-RATER TDA ANALYSIS ---
    ws3 = wb.create_sheet("3. Weighted TDA Analysis")
    ws3.append(["WEIGHTED CATEGORY SCORING & INTER-RATER TDA ANALYSIS"])
    ws3["A1"].font = Font(bold=True, size=12)
    ws3.append(["Category", "Category Weight (%)", "Reviewer 1 Score (%)", "Reviewer 2 Score (%)", "Weighted Score (R1)", "Inter-Rater Discrepancy |R1 - R2|"])
    for col_idx in range(1, 7):
        ws3.cell(row=2, column=col_idx).fill = hdr_fill
        ws3.cell(row=2, column=col_idx).font = hdr_font

    for c in report.get("category_summary") or []:
        r_idx = ws3.max_row + 1
        ws3.append([
            c["category"],
            float(c["weight"]),
            float(c["r1_pct"]) / 100.0,
            float(c["r2_pct"]) / 100.0,
            f"=B{r_idx}*C{r_idx}",
            f"=ABS(C{r_idx}-D{r_idx})",
        ])
        for col_i in (2, 3, 4, 5, 6):
            ws3.cell(row=r_idx, column=col_i).number_format = "0.0%"

    r3_end = ws3.max_row
    r3_tot = r3_end + 1
    ws3.append(["TOTAL / MEAN TDA", f"=SUM(B3:B{r3_end})", f"=AVERAGE(C3:C{r3_end})", f"=AVERAGE(D3:D{r3_end})", f"=SUM(E3:E{r3_end})", f"=AVERAGE(F3:F{r3_end})"])
    for col_idx in range(1, 7):
        ws3.cell(row=r3_tot, column=col_idx).font = bold_font
        ws3.cell(row=r3_tot, column=col_idx).fill = sub_fill
        if col_idx >= 2:
            ws3.cell(row=r3_tot, column=col_idx).number_format = "0.0%"
    for col, w in zip(["A", "B", "C", "D", "E", "F"], [30, 20, 22, 22, 22, 28]):
        ws3.column_dimensions[col].width = w

    # --- TAB 4: PEER REVIEW & RESEARCH ETHICS TERMINOLOGY ---
    ws4 = wb.create_sheet("4. Ethics Terminology")
    ws4.append(["PEER REVIEW & RESEARCH ETHICS TERMINOLOGY"])
    ws4["A1"].font = Font(bold=True, size=12)
    ws4.append(["Term", "Explanation / Description", "Reference / Citation", "Application in Peer Review"])
    for col_idx in range(1, 5):
        ws4.cell(row=2, column=col_idx).fill = hdr_fill
        ws4.cell(row=2, column=col_idx).font = hdr_font

    for g in report.get("glossary") or []:
        r_idx = ws4.max_row + 1
        ws4.append([g["term"], g["explanation"], g["reference"], g["application"]])
        ws4.cell(row=r_idx, column=1).font = bold_font
        for col_i in range(1, 5):
            ws4.cell(row=r_idx, column=col_i).alignment = wrap_top
    for col, w in zip(["A", "B", "C", "D"], [18, 42, 38, 42]):
        ws4.column_dimensions[col].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
