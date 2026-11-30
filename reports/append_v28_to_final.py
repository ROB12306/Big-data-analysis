from __future__ import annotations

import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "SHIFT-ANN_Final_Report.docx"


def add_table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Light Grid Accent 1"
    for index, text in enumerate(headers):
        table.rows[0].cells[index].text = text
        for paragraph in table.rows[0].cells[index].paragraphs:
            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(7.5)
    for row in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = str(value)
            for paragraph in cells[index].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(7.5)


def main():
    doc = Document(REPORT)
    doc.add_page_break()
    heading = doc.add_heading(
        "Appendix C (continued): Robust Batch Deployment", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "The robust probe widths were rerun through the full batch harness on "
        "held-out seed 48. Total CPU includes update and search; maintenance is "
        "reported separately. GQ-target512 uses nlist 512 / nprobe 64 for "
        "SIFT/CANDOR and 512/384 for GloVe. GQ-target uses nlist 1024 / nprobe "
        "80 for SIFT/CANDOR and 512/384 for GloVe."
    )
    add_table(
        doc,
        ["Workload", "PQ-base", "GQ-target512", "GQ-target", "Maint. calls / CPU"],
        [
            ("SIFT S3", "0.9074 / 56.84 s / 388", "0.9975 / 41.38 s / 595", "0.9968 / 36.25 s / 733", "5 / 0.015 s"),
            ("SIFT S5", "0.9056 / 54.74 s / 414", "0.9978 / 40.68 s / 637", "0.9973 / 36.32 s / 777", "7 / 0.040 s"),
            ("CANDOR", "0.9512 / 64.99 s / 417", "0.9970 / 44.50 s / 866", "0.9941 / 47.90 s / 932", "0 / 0 s"),
            ("GloVe S3", "0.8618 / 239.00 s / 83", "same nlist as target", "0.9995 / 180.46 s / 114", "7 / 0.012 s"),
            ("GloVe S5", "0.8640 / 228.65 s / 87", "same nlist as target", "0.9993 / 170.81 s / 122", "7 / 0.022 s"),
        ],
    )
    doc.add_paragraph(
        "SIFT S3 and S5 gain 12.4% and 10.7% total CPU with GQ-target, and 23% "
        "and 22% QPS, while staying above 0.99 worst-window recall in the "
        "multi-seed check. CANDOR is the counterexample: GQ-target saves search "
        "CPU (21.36 vs 23.67 s) but doubles insert-assignment cost, so total CPU "
        "is 47.90 vs 44.50 s. CANDOR must stay at 512/64. GloVe reaches "
        "0.9995/0.9993 recall at 180.46/170.81 s total versus 239.00/228.65 s "
        "for the per-query base. Maintenance triggers 5-7 repairs of 0.012-0.040 "
        "s on SIFT/GloVe and none on CANDOR; no recall changes. The batch lever "
        "remains execution plus probe width, not repair."
    )
    doc.add_paragraph(
        "Multi-seed batch check. SIFT seeds 45-47 and CANDOR seeds 45-46 "
        "confirm the direction. SIFT S3: GQ-target 0.9967 / 113.88 s total / "
        "698 QPS versus PQ-base 0.9006 / 185.65 s / 352 QPS. SIFT S5: 0.9966 "
        "/ 109.92 s / 761 versus 0.8987 / 163.33 s / 415. CANDOR: 0.9960 / "
        "98.73 s / 899 versus 0.9522 / 145.47 s / 367. Maintenance triggers "
        "14 and 17 repairs on SIFT (0.044 and 0.092 s across three seeds) and "
        "none on CANDOR; no recall changes. GQ-target cuts total CPU by 32-39% "
        "and roughly doubles QPS. The multi-seed batch confirms that execution "
        "and probe width, not repair, are the binding actions."
    )
    doc.save(REPORT)
    subprocess.run(
        [
            "libreoffice",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(REPORT.parent),
            str(REPORT),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    print(REPORT)


if __name__ == "__main__":
    main()
