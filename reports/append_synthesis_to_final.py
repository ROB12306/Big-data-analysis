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
        "Appendix F: Official Quake Synthesis", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "This appendix combines the official compiled-Quake APS and maintenance "
        "runs. It is the strongest evidence in the report because it does not "
        "rely on a Python reimplementation of Quake's controller."
    )
    add_table(
        doc,
        ["Benchmark", "APS 0.99 mean/min", "Partitions", "Fixed probe", "Fixed mean/min"],
        [
            ("SIFT S3", "0.9911 / 0.987", "28.7", "48", "0.9947 / 0.989"),
            ("SIFT S5", "0.9903 / 0.984", "28.8", "48", "0.9942 / 0.989"),
            ("CANDOR", "0.9876 / 0.980", "26.6", "48", "0.9962 / 0.990"),
            ("GloVe S3", "0.8263 / 0.744", "48.2", "256", "0.9860 / 0.980"),
            ("GloVe S5", "0.8272 / 0.750", "48.2", "256", "0.9873 / 0.980"),
        ],
    )
    doc.add_paragraph(
        "APS at 0.99 is a tail miss on SIFT/CANDOR and a catastrophic under-scan "
        "on GloVe. It is a 90%-class controller. On SIFT/CANDOR it saves about "
        "27% CPU against fixed 48, but it does not meet the worst-window 99% "
        "target. On GloVe it scans 48 of 512 partitions and loses 16 pp recall."
    )
    add_table(
        doc,
        ["Benchmark", "Maintenance", "Recall change", "Total CPU", "p95"],
        [
            ("SIFT S3 APS 0.99", "23 splits, 5.17 s", "+0.03 / -0.07 pp", "+107%", "5.83 -> 6.06 ms"),
            ("SIFT S5 APS 0.99", "19 splits, 3.61 s", "+0.20 / +0.10 pp", "+83%", "5.30 -> 5.93 ms"),
            ("SIFT S3 APS 0.90", "23 splits, 5.17 s", "+0.34 pp", "+173%", "3.85 -> 4.23 ms"),
            ("SIFT S5 APS 0.90", "19 splits, 3.61 s", "+0.43 pp", "+130%", "3.98 -> 4.35 ms"),
            ("CANDOR APS 0.99", "43 splits, 6.39 s", "+0.02 / -0.20 pp", "+471%", "4.57 -> 5.19 ms"),
            ("CANDOR fixed 48", "43 splits, 6.39 s", "+0.09 / +0.40 pp", "+333%", "5.32 -> 4.61 ms"),
        ],
    )
    doc.add_paragraph(
        "The recall benefit is at most 0.43 pp even at the 90% target, and the "
        "CPU cost is 83-471%. On SIFT and GloVe the 99% minimum is not repaired. "
        "CANDOR fixed 48 is the one case where the minimum improves (0.990 to "
        "0.994), but it costs 4.3x total CPU. That is not a justified 99% SLO "
        "action."
    )
    doc.add_paragraph(
        "The SHIFT thesis is strengthened. At 1M, under a 99% SLO, the binding "
        "action is execution and probe width, not partition repair. Quake's 12M "
        "and 100M workloads have larger imbalance and leaves, so its published "
        "maintenance result can still hold there; this is a scale boundary. APS "
        "should not be presented as a general 99% controller. The fair "
        "comparison is matched total CPU: query CPU plus the maintenance CPU "
        "that enables it. On that ledger, maintenance loses at 1M."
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
