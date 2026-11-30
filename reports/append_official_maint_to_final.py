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
        "Appendix E: Official Quake Maintenance at 1M", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "Official compiled Quake, SIFT1M S3/S5, seed 48, 12 windows, nlist 512, "
        "4 threads, default maintenance policy (window 1200, min/max partition "
        "100/3000). Maintenance is called once per window after updates. Query "
        "CPU is per variant; maintenance CPU is counted once and added to the "
        "total."
    )
    add_table(
        doc,
        ["Run", "Recall mean/min", "Query CPU", "Maint. CPU", "Total CPU", "p95 ms", "nlist"],
        [
            ("S3 APS 0.99 frozen", "0.9911 / 0.9867", "4.70 s", "0", "4.70 s", "5.83", "512"),
            ("S3 APS 0.99 maintained", "0.9914 / 0.9860", "4.57 s", "5.17 s", "9.73 s", "6.06", "535"),
            ("S5 APS 0.99 frozen", "0.9903 / 0.9840", "4.46 s", "0", "4.46 s", "5.30", "512"),
            ("S5 APS 0.99 maintained", "0.9923 / 0.9850", "4.53 s", "3.61 s", "8.14 s", "5.93", "531"),
            ("S3 fixed 48 frozen", "0.9947 / 0.9890", "6.40 s", "0", "6.40 s", "5.93", "512"),
            ("S3 fixed 48 maintained", "0.9952 / 0.9890", "6.04 s", "5.17 s", "11.20 s", "5.57", "535"),
        ],
    )
    doc.add_paragraph(
        "S3 maintenance performs 23 splits and grows nlist by 4.5%. APS 0.99 "
        "recall changes by +0.03 pp mean and -0.07 pp minimum; total CPU rises "
        "from 4.70 to 9.73 s (+107%) and p95 from 5.83 to 6.06 ms. S5 performs "
        "19 splits: recall improves by +0.20 pp mean and +0.10 pp minimum, but "
        "the minimum is still 0.985 and total CPU rises from 4.46 to 8.14 s "
        "(+83%). At the paper's 0.90 target: S3 total CPU 3.03 -> 8.28 s "
        "(+173%), recall +0.34 pp, p95 3.85 -> 4.23 ms; S5 2.91 -> 6.68 s "
        "(+130%), recall +0.43 pp, p95 3.98 -> 4.35 ms. "
        "Fixed 48 shows the same trade: +0.05 pp mean, no minimum gain, "
        "+75% total CPU. The 99% tail is a scan-width problem, not a partition "
        "repair problem at 1M. Seed 45 replicates with 50 queries: S3 APS 0.99 "
        "changes +0.20 pp mean / -0.20 pp minimum at +225% CPU; S5 changes "
        "-0.02 pp mean / -0.60 pp minimum at +144% CPU. The minimum does not "
        "consistently improve. CANDOR: 43 splits and 6.39 s; APS 0.99 changes "
        "+0.02 pp mean / -0.20 pp minimum at +471% CPU; fixed 48 changes "
        "+0.09 pp mean / +0.40 pp minimum at +333% CPU. Maintenance can lift "
        "the fixed-probe CANDOR tail, but not cost-effectively. GloVe: 48/38 "
        "splits and 7.38/5.36 s; APS 0.99 mean +1.3-1.6 pp but minimum still "
        "0.752-0.754; fixed 256 minimum drops 0.6-1.0 pp. Total CPU rises "
        "1.3-4.2x. Maintenance cannot fix the geometric under-scan. Seed 45 "
        "CANDOR: fixed 48 does not improve the minimum (0.994 to 0.994) and "
        "mean drops 0.05 pp at +343% CPU; the fixed-probe tail gain is "
        "seed-dependent. Seed 46: S3 +0.03 pp mean / +0.20 pp min at +214% "
        "CPU; S5 -0.23 pp mean / -0.20 pp min at +171%. Across seeds 45/46/48, "
        "no scenario improves the minimum consistently. CANDOR seed 46: "
        "+0.09 pp mean / -0.20 pp min at +414%; only seed 48 improves the "
        "fixed-probe minimum."
    )
    doc.add_paragraph(
        "This is the direct 1M answer to the SHIFT question. Even Quake's own "
        "maintenance is not worth its CPU under a 99% SLO once the query path "
        "uses a target-aware or conservative fixed scan. Quake's 12M workload "
        "has larger imbalance and leaves, so the paper's maintenance result can "
        "still hold there; this is a scale boundary, not a contradiction."
    )
    doc.add_paragraph(
        "Limits: one seed/dataset, default policy, 1M vectors, latency includes "
        "the Python binding. The maintained and frozen runs use the same initial "
        "index cache, so the difference is the maintenance calls."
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
