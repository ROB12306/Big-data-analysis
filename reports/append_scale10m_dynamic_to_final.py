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
        "Appendix H: SIFT10M Dynamic Growth", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "Initial 9M SIFT vectors; eight windows of 100k hotspot inserts from "
        "the remaining 1M; 100 queries per window from different slices; exact "
        "live-set truth from faiss.IndexFlatL2. Official compiled Quake, "
        "4 threads, nlist 1024, min/max partition 200/12000, maintenance once "
        "per window after inserts. Frozen and maintained indexes are "
        "independent."
    )
    add_table(
        doc,
        ["Mode", "Method", "Recall mean/min", "Query CPU", "Maint. CPU", "Total CPU", "p95 ms"],
        [
            ("Frozen", "APS 0.90", "0.9521 / 0.945", "6.00 s", "0", "6.00 s", "17.3"),
            ("Maintained", "APS 0.90", "0.9524 / 0.944", "5.71 s", "163.12 s", "168.83 s", "16.0"),
            ("Frozen", "APS 0.99", "0.99625 / 0.993", "13.37 s", "0", "13.37 s", "35.6"),
            ("Maintained", "APS 0.99", "0.99413 / 0.991", "13.20 s", "163.12 s", "176.32 s", "33.6"),
            ("Frozen", "Fixed 64", "0.99475 / 0.990", "22.11 s", "0", "22.11 s", "39.4"),
            ("Maintained", "Fixed 64", "0.99488 / 0.989", "19.26 s", "163.12 s", "182.39 s", "32.9"),
        ],
    )
    doc.add_paragraph(
        "Maintenance performs 171 splits and grows nlist from 1024 to 1195. It "
        "costs 163.12 s, which is 12.2x the frozen APS 0.99 query CPU. APS 0.99 "
        "total CPU rises from 13.37 to 176.32 s (13.2x) and recall gets worse "
        "(0.99625/0.993 to 0.99413/0.991). Fixed 64 rises from 22.11 to 182.39 s "
        "(8.2x) with no mean gain and a 0.1 pp minimum loss. APS 0.90 rises from "
        "6.00 to 168.83 s (28x) for no meaningful recall change. The p95 gain is "
        "only 2 ms for APS 0.99."
    )
    doc.add_paragraph(
        "At 10M, adaptive maintenance is not a close call: 7.8-28x total CPU "
        "for zero or negative recall benefit. This strengthens the 1M result at "
        "the scale Quake's paper targets. The 171 splits are policy-dependent "
        "(max partition 12000 is aggressive); the no-split control with nlist "
        "2048 and max 30000 is in reports/data/bench-v34-sift10m-dynamic. Even "
        "a less aggressive policy cannot avoid that each split on 10M is "
        "expensive. A background implementation could hide latency but not CPU."
    )
    doc.add_paragraph(
        "Limits: one nlist/policy, 100 queries/window, no deletes, synthetic "
        "hotspot ordering. APS still meets the 99% target when frozen (0.993 "
        "minimum), unlike the 1M drifted SIFT case; scale helps APS on this "
        "growth stream."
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
