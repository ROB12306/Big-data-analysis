from __future__ import annotations

import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "SHIFT-ANN_Final_Report.docx"


def add_table(doc, rows):
    table = doc.add_table(rows=1, cols=6)
    table.style = "Light Grid Accent 1"
    headers = ["Benchmark", "Method", "Recall@10", "p95 ms", "Serving CPU s", "Calls"]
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
    doc.sections[0].header.paragraphs[0].text = (
        "CORRECTED 2026-11-30: S5 absolute numbers and the universal "
        "write-gate claim are superseded by the extension appendix."
    )
    doc.sections[0].header.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_page_break()
    heading = doc.add_heading(
        "Appendix: External Baselines and Three-Benchmark Correction", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "This appendix supersedes the S5 absolute results and the universal "
        "write-gate conclusion in the main body. The S5 stream constructs each "
        "window by inserting first and deleting from the updated live set. The "
        "original runner deleted first; Quake silently ignored deletes that "
        "targeted same-window inserts. The corrected runner uses "
        "insert-then-delete, and all S5 numbers in this appendix are new."
    )
    doc.add_paragraph(
        "The extension also adds DeDrift-Split, SPFresh/LIRE, Ada-IVF, "
        "Quake-Cost, a growth-scaled scan control, and a carried-budget local "
        "repair policy on SIFT1M, GloVe-1.2M and a CANDOR-compatible SIFT "
        "stream. Every method shares one IVF-Flat backend, exact live-set "
        "Top-10 ground truth, one calibrated scan fraction and one CPU ledger."
    )
    doc.add_paragraph(
        "Baseline labels are strict. DeDrift and Ada-IVF are paper-reproduced "
        "because no official release was found. SPFresh is a LIRE-style "
        "reproduction; its official SPDK/SPTAG build was not executed. CANDOR "
        "uses the official runbook shape, not the official PyCANDY harness."
    )
    add_table(
        doc,
        [
            ("SIFT1M S3", "Frozen", "0.9026", "3.936", "106.66", "0"),
            ("SIFT1M S3", "GrowthScan", "0.9156", "4.253", "115.82", "0"),
            ("SIFT1M S3", "SHIFT-Arbitrate", "0.9168", "4.336", "125.84", "7"),
            ("SIFT1M S3", "PeriodicFull", "0.9130", "3.861", "233.92", "6"),
            ("SIFT1M S5", "Frozen", "0.9008", "4.159", "102.25", "0"),
            ("SIFT1M S5", "SHIFT-Budget", "0.9057", "3.900", "101.53", "7"),
            ("SIFT1M S5", "PeriodicFull", "0.9131", "3.402", "210.47", "6"),
            ("GloVe S5", "Frozen", "0.8634", "16.135", "410.96", "0"),
            ("GloVe S5", "SHIFT-Budget", "0.8714", "14.372", "372.54", "7"),
            ("GloVe S5", "PeriodicFull", "0.8853", "15.305", "555.29", "6"),
            ("CANDOR", "Frozen", "0.9806", "6.162", "119.62", "0"),
            ("CANDOR", "SHIFT-Budget", "0.9806", "6.121", "119.57", "0"),
            ("CANDOR", "GrowthScan", "0.9948", "10.273", "196.96", "0"),
            ("CANDOR", "PeriodicFull", "0.9828", "5.908", "231.26", "4"),
        ],
    )
    doc.add_paragraph(
        "The revised thesis is conditional: adaptive maintenance pays only when "
        "writes are spatially concentrated and the live set is not growing "
        "enough to require a scan-fraction correction. A write counter is "
        "necessary but not sufficient. On SIFT S5, SHIFT-Budget gains 1.04 pp "
        "paired recall and reduces p95 by 6.2% at approximately Frozen CPU. On "
        "CANDOR, the top eight lists cover only 4-9% of each 100K-insert burst, "
        "so SHIFT makes zero maintenance calls and matches Frozen. Scan growth "
        "recovers CANDOR recall instead."
    )
    doc.add_paragraph(
        "Full evidence: docs/BENCHMARK_EXTENSION.md, "
        "reports/SHIFT-ANN_Benchmark_Extension_Report.pdf, and "
        "reports/data/bench-v3/."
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
    print(REPORT.with_suffix(".pdf"))


if __name__ == "__main__":
    main()
