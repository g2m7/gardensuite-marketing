#!/usr/bin/env python3
"""
Generate a styled executive Excel workbook for the Assam Tea Master Registry,
matching the North Bengal Tea Master Registry workbook quality.

Inputs:
- marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.json
- marketing/outreach/assam-intelligence/data/build_report.json (optional)

Output:
- marketing/outreach/assam-intelligence/data/Assam_Tea_Master_Registry.xlsx
"""

import json
import os
import re
from collections import Counter

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

DATA_DIR = "marketing/outreach/assam-intelligence/data"
JSON_FILE = os.path.join(DATA_DIR, "Assam_Tea_Master_Registry.json")
REPORT_FILE = os.path.join(DATA_DIR, "build_report.json")
XLSX_FILE = os.path.join(DATA_DIR, "Assam_Tea_Master_Registry.xlsx")


def parse_ha(scale_str):
    if not scale_str:
        return 0.0
    m = re.search(r"([\d,.]+)\s*Ha", str(scale_str), re.IGNORECASE)
    if not m:
        return 0.0
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return 0.0


def main():
    if not os.path.exists(JSON_FILE):
        raise FileNotFoundError(f"Missing {JSON_FILE}")

    with open(JSON_FILE, "r", encoding="utf-8") as f:
        master_rows = json.load(f)

    report = {}
    if os.path.exists(REPORT_FILE):
        with open(REPORT_FILE, "r", encoding="utf-8") as f:
            report = json.load(f)

    wb = openpyxl.Workbook()
    ws_data = wb.active
    ws_data.title = f"Master Registry ({len(master_rows)} Units)"
    ws_legend = wb.create_sheet(title="Legend & Outreach Guide")

    font_family = "Segoe UI"
    font_header = Font(name=font_family, size=10, bold=True, color="FFFFFF")
    fill_header = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")

    font_title = Font(name=font_family, size=16, bold=True, color="0F172A")
    font_subtitle = Font(name=font_family, size=10, color="64748B")

    font_body = Font(name=font_family, size=9, color="1E293B")
    font_bold = Font(name=font_family, size=9, bold=True, color="0F172A")
    font_muted = Font(name=font_family, size=8.5, color="64748B")
    font_link = Font(name=font_family, size=9, color="0284C7", underline="single")

    fill_estate = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
    font_estate = Font(name=font_family, size=9, bold=True, color="166534")

    fill_blf = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
    font_blf = Font(name=font_family, size=9, bold=True, color="1E40AF")

    region_styles = {
        "Upper Assam": (
            PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid"),
            Font(name=font_family, size=9, color="1D4ED8"),
        ),
        "Central Assam": (
            PatternFill(start_color="F3E8FF", end_color="F3E8FF", fill_type="solid"),
            Font(name=font_family, size=9, color="6B21A8"),
        ),
        "Barak Valley": (
            PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid"),
            Font(name=font_family, size=9, color="065F46"),
        ),
        "Lower Assam": (
            PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
            Font(name=font_family, size=9, color="92400E"),
        ),
    }

    hq_styles = {
        "Guwahati": (
            PatternFill(start_color="D1FAE5", end_color="D1FAE5", fill_type="solid"),
            Font(name=font_family, size=9, bold=True, color="065F46"),
        ),
        "Dibrugarh": (
            PatternFill(start_color="CCFBF1", end_color="CCFBF1", fill_type="solid"),
            Font(name=font_family, size=9, bold=True, color="0F766E"),
        ),
        "Tinsukia": (
            PatternFill(start_color="E0F2FE", end_color="E0F2FE", fill_type="solid"),
            Font(name=font_family, size=9, bold=True, color="0369A1"),
        ),
        "Jorhat": (
            PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid"),
            Font(name=font_family, size=9, color="854D0E"),
        ),
        "Kolkata": (
            PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid"),
            Font(name=font_family, size=9, color="334155"),
        ),
    }

    thin_side = Side(border_style="thin", color="E2E8F0")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    headers = [
        ("Sl.", 6, "center"),
        ("Unit Name", 34, "left"),
        ("Unit Type", 22, "center"),
        ("Region", 16, "center"),
        ("District", 16, "left"),
        ("Operating Company / Group", 32, "left"),
        ("Key Decision Maker", 24, "left"),
        ("HQ City", 15, "center"),
        ("HQ Address", 38, "left"),
        ("Phone / Mobile", 18, "left"),
        ("Email Address", 28, "left"),
        ("Scale / Capacity", 18, "right"),
        ("Registration / Marks", 24, "left"),
        ("HQ / Estate Map", 24, "left"),
    ]

    ws_data.row_dimensions[1].height = 28
    for col_idx, (h_name, width, _) in enumerate(headers, start=1):
        cell = ws_data.cell(row=1, column=col_idx, value=h_name)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = cell_border
        ws_data.column_dimensions[get_column_letter(col_idx)].width = width

    for row_idx, r in enumerate(master_rows, start=2):
        ws_data.row_dimensions[row_idx].height = 22
        is_even = row_idx % 2 == 0
        base_fill = zebra_fill if is_even else PatternFill(fill_type=None)

        reg_display = r.get("reg_no", "-") or "-"
        marks_val = (r.get("marks") or "").strip()
        if marks_val and marks_val not in reg_display:
            reg_marks = f"{reg_display} | {marks_val}" if reg_display != "-" else marks_val
        else:
            reg_marks = reg_display

        phone_val = (r.get("phone") or "-").strip() or "-"
        email_val = (r.get("email") or "-").strip() or "-"
        dm_val = (r.get("decision_maker") or "-").strip() or "-"
        maps_val = (r.get("maps_url") or "").strip()

        vals = [
            (r.get("sl", row_idx - 1), "center", font_muted, base_fill),
            (r.get("name", ""), "left", font_bold, base_fill),
            (
                r.get("type", ""),
                "center",
                font_estate if r.get("type") == "Organized Estate" else font_blf,
                fill_estate if r.get("type") == "Organized Estate" else fill_blf,
            ),
            (
                r.get("region", ""),
                "center",
                region_styles.get(r.get("region", ""), (base_fill, font_body))[1],
                region_styles.get(r.get("region", ""), (base_fill, font_body))[0],
            ),
            (r.get("district", ""), "left", font_body, base_fill),
            (r.get("company", ""), "left", font_body, base_fill),
            (dm_val, "left", font_muted if dm_val == "-" else font_body, base_fill),
            (
                r.get("hq_city", ""),
                "center",
                hq_styles.get(r.get("hq_city", ""), (base_fill, font_body))[1],
                hq_styles.get(r.get("hq_city", ""), (base_fill, font_body))[0],
            ),
            (r.get("hq_address", ""), "left", font_muted, base_fill),
            (phone_val, "left", font_body if phone_val != "-" else font_muted, base_fill),
            (email_val, "left", font_body if email_val != "-" else font_muted, base_fill),
            (r.get("scale", "-"), "right", font_body, base_fill),
            (reg_marks, "left", font_muted, base_fill),
            (maps_val if maps_val else "", "left", font_link if maps_val else font_muted, base_fill),
        ]

        for col_idx, (val, align, fnt, fl) in enumerate(vals, start=1):
            c = ws_data.cell(row=row_idx, column=col_idx, value=val)
            c.alignment = Alignment(horizontal=align, vertical="center")
            c.font = fnt
            c.fill = fl
            c.border = cell_border
            if col_idx == 14 and maps_val.startswith("http"):
                c.hyperlink = maps_val

    ws_data.freeze_panes = "C2"
    ws_data.auto_filter.ref = ws_data.dimensions

    # Sheet 2: Legend & Outreach Guide
    ws_legend.column_dimensions["A"].width = 4
    ws_legend.column_dimensions["B"].width = 28
    ws_legend.column_dimensions["C"].width = 22
    ws_legend.column_dimensions["D"].width = 62

    ws_legend["B2"].value = "Assam Tea Master Registry - Legend & Outreach Guide"
    ws_legend["B2"].font = font_title
    ws_legend["B3"].value = (
        f"Unified census of {len(master_rows)} tea estates and bought leaf factories across Assam. "
        "Built by Sarbani Associates (GardenSuite)."
    )
    ws_legend["B3"].font = font_subtitle

    estates_count = sum(1 for r in master_rows if r.get("type") == "Organized Estate")
    blf_count = sum(1 for r in master_rows if "BLF" in (r.get("type") or ""))
    with_phone = sum(1 for r in master_rows if (r.get("phone") or "").strip() not in ("", "-"))
    with_email = sum(1 for r in master_rows if (r.get("email") or "").strip() not in ("", "-"))
    with_dm = sum(1 for r in master_rows if (r.get("decision_maker") or "").strip() not in ("", "-"))
    with_maps = sum(1 for r in master_rows if (r.get("maps_url") or "").strip() not in ("", "-"))
    total_ha = sum(parse_ha(r.get("scale", "")) for r in master_rows)
    hq_counts = Counter(r.get("hq_city", "") for r in master_rows if r.get("hq_city"))

    ws_legend["B5"].value = "Metric"
    ws_legend["C5"].value = "Count"
    ws_legend["D5"].value = "Scope & Business Relevance"
    for col in ["B", "C", "D"]:
        c = ws_legend[f"{col}5"]
        c.font = font_header
        c.fill = fill_header
        c.alignment = Alignment(horizontal="left", vertical="center")
        c.border = cell_border

    metrics_data = [
        ("Total Operating Units", str(len(master_rows)), "Tea Board estates + Trustea/GTAC bought leaf factories across Assam"),
        ("Organized Tea Estates", str(estates_count), "Captive plantations with resident workforce and statutory Tea Board registration"),
        ("Bought Leaf Factories (BLF)", str(blf_count), "Factories processing green leaf bought from small tea growers"),
        ("Eligible Target Candidates", str(report.get("eligible_prospect_targets", "-")), "Independent estates/BLFs after excluding current clients & conglomerates"),
        ("Units with Phone", str(with_phone), "Business phone numbers from directories, websites, pilot audits, or Google Maps"),
        ("Units with Email", str(with_email), "Published business emails from Tea Board, directories, or pilot research (never guessed)"),
        ("Units with Decision Maker", str(with_dm), "Named owner, managing director, director, or manager"),
        ("Units with HQ / Estate Map link", str(with_maps), "Link points to the owner HQ or the estate. Rows sharing one URL point to the same owner HQ, not the garden."),
        ("Kolkata Corporate HQs", str(hq_counts.get("Kolkata", 0)), "Group head offices for clustered executive outreach"),
        ("Guwahati HQs", str(hq_counts.get("Guwahati", 0)), "Regional corporate offices along GS Road / Assam hub"),
        ("Tracked Tea Area", f"{total_ha:,.1f} Ha" if total_ha > 0 else "-", "Sum of documented estate tea/grant hectares across matched records"),
    ]

    for idx, (m, cnt, desc) in enumerate(metrics_data, start=6):
        ws_legend[f"B{idx}"].value = m
        ws_legend[f"B{idx}"].font = font_bold
        ws_legend[f"B{idx}"].border = cell_border
        ws_legend[f"C{idx}"].value = cnt
        ws_legend[f"C{idx}"].font = font_bold
        ws_legend[f"C{idx}"].border = cell_border
        ws_legend[f"D{idx}"].value = desc
        ws_legend[f"D{idx}"].font = font_body
        ws_legend[f"D{idx}"].border = cell_border

    start_type = 6 + len(metrics_data) + 2
    ws_legend[f"B{start_type}"].value = "Unit Type Color"
    ws_legend[f"C{start_type}"].value = "Classification"
    ws_legend[f"D{start_type}"].value = "GardenSuite Product Fit & Outreach Angle"
    for col in ["B", "C", "D"]:
        c = ws_legend[f"{col}{start_type}"]
        c.font = font_header
        c.fill = fill_header
        c.border = cell_border

    type_rows = [
        (
            "Soft Green (DCFCE7)",
            f"Organized Estate ({estates_count})",
            "Captive garden + factory. Pitch: Face Attendance (helps stop proxy hazira) + Smart Weighing Scale + Daily MIS.",
        ),
        (
            "Soft Blue (DBEAFE)",
            f"Bought Leaf Factory ({blf_count})",
            "Standalone processor buying STG leaf. Pitch: Small-Grower Weighing Scale + Factory Production + Daily MIS.",
        ),
    ]
    for offset, (col_code, cls_name, pitch) in enumerate(type_rows, start=1):
        r_num = start_type + offset
        cb = ws_legend[f"B{r_num}"]
        cb.value = col_code
        cb.font = font_estate if "Green" in col_code else font_blf
        cb.fill = fill_estate if "Green" in col_code else fill_blf
        cb.border = cell_border

        cc = ws_legend[f"C{r_num}"]
        cc.value = cls_name
        cc.font = font_bold
        cc.border = cell_border

        cd = ws_legend[f"D{r_num}"]
        cd.value = pitch
        cd.font = font_body
        cd.border = cell_border

    wb.save(XLSX_FILE)
    print(f"Saved styled Excel workbook: {XLSX_FILE}")


if __name__ == "__main__":
    main()
