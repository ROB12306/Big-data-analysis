from __future__ import annotations

import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "SHIFT-ANN_Final_Report.docx"


def add_table(doc, rows):
    table = doc.add_table(rows=1, cols=4)
    table.style = "Light Grid Accent 1"
    headers = ["Workload", "Per-query base", "Grouped high", "Change"]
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
        "Appendix B (continued): Seed and CANDOR Batch Replication", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "The batch result was replicated on SIFT/GloVe seeds 45-47 and on the "
        "CANDOR-compatible SIFT stream. PQ-base is per-query scan at the "
        "calibrated nprobe. GQ-high is grouped scan with nprobe 48 on SIFT and "
        "CANDOR, 128 on GloVe."
    )
    add_table(
        doc,
        [
            (
                "SIFT S3",
                "0.9006 / 179.76 s / 363 QPS",
                "0.9968 / 128.65 s / 558 QPS",
                "+9.62 pp, -28.4% CPU",
            ),
            (
                "SIFT S5",
                "0.8987 / 166.91 s / 404 QPS",
                "0.9969 / 126.55 s / 592 QPS",
                "+9.82 pp, -24.2% CPU",
            ),
            (
                "GloVe S3",
                "0.8610 / 681.01 s / 87 QPS",
                "0.9529 / 285.95 s / 225 QPS",
                "+9.19 pp, -58.0% CPU",
            ),
            (
                "GloVe S5",
                "0.8601 / 687.21 s / 87 QPS",
                "0.9528 / 282.64 s / 232 QPS",
                "+9.27 pp, -58.9% CPU",
            ),
            (
                "CANDOR",
                "0.9572 / 65.41 s / 423 QPS",
                "0.9957 / 45.01 s / 711 QPS",
                "+3.85 pp, -31.2% CPU",
            ),
        ],
    )
    doc.add_paragraph(
        "Every replication has the same direction: grouped high-nprobe improves "
        "recall, total CPU and QPS together. The deployment-conditional final "
        "claim therefore holds across the three benchmark families and all "
        "available SIFT/GloVe seeds."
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
