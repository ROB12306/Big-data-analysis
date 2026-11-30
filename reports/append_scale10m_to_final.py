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
        "Appendix G: SIFT10M Scale Pilot", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "First real 10M-vector run. Data: HuggingFace Nanvivi/sift10m-modify, "
        "10M x 128 uint8 SIFT base, 10k queries, top-100 ground truth. Raw "
        "files are git-ignored; SHA-256 values are recorded in "
        "docs/SCALE_10M.md. Official compiled Quake, 4 threads, 200 exact "
        "queries, nlist in {512, 1024, 2048}."
    )
    add_table(
        doc,
        ["nlist", "Build CPU", "Method", "Recall", "Partitions", "p95 ms", "Query CPU"],
        [
            ("512", "22.4 s", "Fixed 32", "0.9910", "32.0", "39.5", "5.73 s"),
            ("512", "22.4 s", "APS 0.99", "0.9970", "22.6", "38.0", "4.07 s"),
            ("1024", "33.6 s", "Fixed 64", "0.9965", "64.0", "39.4", "5.60 s"),
            ("1024", "33.6 s", "APS 0.99", "0.9970", "38.0", "35.3", "3.38 s"),
            ("2048", "57.7 s", "Fixed 128", "0.9975", "128.0", "37.6", "5.55 s"),
            ("2048", "57.7 s", "APS 0.99", "0.9965", "67.2", "33.9", "3.11 s"),
        ],
    )
    doc.add_paragraph(
        "Finer partitions win at 10M. nlist 1024/64 gives 0.9965 at 39.4 ms and "
        "5.60 s, versus nlist 512/32 at 0.9910, 39.5 ms and 5.73 s. nlist "
        "2048/128 gives 0.9975 at 37.6 ms and 5.55 s. At matched ~0.997 recall, "
        "nlist 2048 APS 0.99 is the cheapest: 3.11 s and 33.9 ms, versus 4.07 s "
        "and 38.0 ms at nlist 512. The 1M result that 2048 loses is a "
        "small-scale artifact."
    )
    doc.add_paragraph(
        "APS 0.99 also behaves differently here: 0.9970 at nlist 512/1024 and "
        "0.9965 at 2048, with p95 38/35/34 ms. The 1M drifted SIFT APS was "
        "0.991 mean / 0.987 min. The difference is the operating regime: this "
        "pilot is a static query set, while the 1M result is post-drift. This "
        "is a scale/regime boundary, not a contradiction."
    )
    doc.add_paragraph(
        "Limits: static base, no updates, no maintenance; 200 queries only. "
        "The 1M dynamic result remains the maintenance evidence. A 10M dynamic "
        "stream would require live-set ground truth at each checkpoint. Build "
        "CPU is 22.4/33.6/57.7 s for nlist 512/1024/2048 with 4 threads; the "
        "10M base is 5.12 GB as float32."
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
