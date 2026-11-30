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
        "Appendix D: Official Quake APS at 0.90, 0.95 and 0.99", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "This is the compiled official Quake library, not a reimplementation. "
        "Protocol: SIFT1M S3, seed 48, 12 windows, 100 evaluation queries per "
        "window with exact live-set truth, nlist 512, 4 threads, frozen index, "
        "APS initial nprobe 8. Search is issued through the Python binding, so "
        "absolute latency includes dispatch overhead; compare rows within the "
        "table."
    )
    add_table(
        doc,
        ["Method", "Recall mean/min", "Partitions", "p95 ms", "CPU s"],
        [
            ("APS 0.90", "0.9318 / 0.921", "12.49", "3.85", "3.03"),
            ("APS 0.95", "0.9634 / 0.956", "17.35", "5.12", "3.75"),
            ("APS 0.99", "0.9911 / 0.987", "28.68", "5.83", "4.70"),
            ("Fixed 48", "0.9947 / 0.989", "48.00", "5.93", "6.40"),
            ("Fixed 64", "0.9983 / 0.992", "64.00", "7.88", "8.06"),
        ],
    )
    doc.add_paragraph(
        "Official APS at 0.90 over-shoots to 0.9318. At 0.99 it reaches 0.9911 "
        "mean but dips to 0.9867 in the worst window. Against fixed 48 it saves "
        "27% CPU and 0.1 ms p95, but loses 0.36 pp mean and 0.23 pp minimum "
        "recall. APS is therefore a 90%-class soft-average controller, not a "
        "worst-window 99% guard. The same direction appears in our Python "
        "transfer; the official run shows it is a property of the controller, "
        "not only of the flat-IVF implementation. At a strict 99% SLO, "
        "target-aware or conservative fixed probe width is safer. S5 replicates "
        "the ranking: APS 0.99 is 0.9903 / 0.984 at 28.8 partitions; fixed 48 "
        "is 0.9942 / 0.989 at 48 partitions."
    )
    doc.add_paragraph(
        "Limits: one dataset/scenario/seed; the index is frozen, so Quake's "
        "maintenance is not exercised; latency includes Python dispatch and is "
        "not Quake's native C++ latency."
    )
    doc.add_paragraph(
        "GloVe: the geometric model breaks down. On GloVe S3 (50 queries per "
        "window, nlist 512), official Quake APS at 0.99 scans 48.2 partitions "
        "and reaches only 0.826 mean / 0.744 minimum recall. Fixed 256 scans "
        "256 partitions and reaches 0.986 / 0.980. APS under-scans "
        "high-dimensional GloVe by roughly 5x; this is outside Quake's "
        "validated SIFT1M/12M regime. For GloVe, target-aware fixed probe "
        "width is the safe action. GloVe S5 replicates: 0.827 / 0.750 at 48.2 "
        "partitions versus fixed 256 at 0.987 / 0.980. CANDOR is SIFT-like: "
        "APS 0.99 is 0.9876 / 0.980 at 26.6 partitions; fixed 48 is 0.9962 / "
        "0.990. It is a tail miss, not a GloVe-style under-scan."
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
