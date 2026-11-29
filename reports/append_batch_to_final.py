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
    headers = ["Workload", "Mode", "Recall", "Total CPU s", "QPS", "Maint. CPU s"]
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
        "Appendix B: Batch Serving Changes the Maintenance Conclusion", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "The main study measures per-query P95 latency. We additionally ran the "
        "held-out seed 48 stream in batch mode with queries grouped by IVF "
        "partition. Each list is scanned once per query batch. Grouped runs do "
        "not have a comparable per-query P95, so this appendix reports recall, "
        "total CPU and QPS only."
    )
    add_table(
        doc,
        [
            ("SIFT S3", "per-query base", "0.9074", "56.20", "391", "0"),
            ("SIFT S3", "grouped high", "0.9959", "41.79", "571", "0"),
            ("SIFT S3", "grouped high + Router", "0.9959", "41.81", "570", "0.008"),
            ("SIFT S5", "per-query base", "0.9056", "54.32", "416", "0"),
            ("SIFT S5", "grouped high", "0.9963", "41.42", "601", "0"),
            ("GloVe S3", "per-query base", "0.8618", "235.55", "84", "0"),
            ("GloVe S3", "grouped high", "0.9537", "96.48", "222", "0"),
            ("GloVe S3", "grouped high + Router", "0.9537", "96.50", "222", "0.012"),
            ("GloVe S5", "per-query base", "0.8640", "224.97", "88", "0"),
            ("GloVe S5", "grouped high", "0.9535", "93.67", "233", "0"),
        ],
    )
    doc.add_paragraph(
        "Grouped high-nprobe beats the per-query base on recall, total CPU and "
        "QPS simultaneously: +8.85 to +9.18 pp recall, 23.7-59.0% lower CPU, "
        "and 43-164% higher QPS. Adding Router maintenance changes no recall "
        "and costs only 0.008-0.022 s. In batch throughput mode, execution and "
        "scan width dominate maintenance; in per-query strict-P95 mode, the "
        "maintenance/scan controller remains relevant."
    )
    doc.add_paragraph(
        "This is a deployment-conditional conclusion, not a contradiction. The "
        "correct final claim is: adaptive maintenance is worth its cost only "
        "under per-query latency service with concentrated writes and limited "
        "live-set growth. Batch serving should first spend the budget on "
        "grouped execution and wider probing."
    )
    doc.add_paragraph(
        "Full evidence: docs/BATCH_STREAM.md, "
        "reports/SHIFT-ANN_Router_Update_Report.pdf, and "
        "reports/data/bench-v19/."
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
