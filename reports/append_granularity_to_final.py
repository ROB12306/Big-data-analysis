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
        "Appendix C: Execution Bottleneck and Partition Granularity", level=1
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        "The grouped CPU values in Appendix B predate the vectorised merge; "
        "Appendix C/D report the current execution layer. The grouped scan was "
        "the strongest batch result, but its implementation "
        "had a hidden serial bottleneck: the running top-k was merged one query "
        "at a time for every list-query pair. On a 2048-list CANDOR index, that "
        "merge was about 80% of scan time. Merging all queries that share a list "
        "in one vectorised step leaves recall unchanged and cuts grouped search "
        "CPU by 16-29%. A unit test checks grouped against per-query top-k."
    )
    add_table(
        doc,
        ["Workload", "nlist / nprobe", "Row merge", "Vectorised", "Change"],
        [
            ("SIFT S3", "512 / 48", "36.56 s", "29.79 s", "-18.5%"),
            ("SIFT S3", "1024 / 64", "34.30 s", "26.08 s", "-24.0%"),
            ("SIFT S5", "512 / 48", "33.99 s", "27.81 s", "-18.2%"),
            ("CANDOR", "512 / 48", "24.49 s", "20.51 s", "-16.3%"),
            ("CANDOR", "2048 / 96", "29.55 s", "22.81 s", "-22.8%"),
            ("GloVe S3", "512 / 384", "242.08 s", "174.06 s", "-28.1%"),
            ("GloVe S5", "512 / 384", "230.36 s", "163.15 s", "-29.2%"),
        ],
    )
    doc.add_paragraph(
        "With execution fixed, the study asks whether finer flat IVF partitions "
        "reduce the probe budget at a strict 0.99 worst-window Recall@10. Seed "
        "48 alone selected SIFT 1024/64 and CANDOR 512/48, but those choices "
        "fail on other seeds: SIFT falls to 0.989 over seeds 45-47 and CANDOR "
        "to 0.986 over seeds 45-46. Charging update plus search, the robust "
        "operating point is SIFT S3 1024/80, SIFT S5 512/48, CANDOR 512/64 "
        "and GloVe 512/384."
    )
    add_table(
        doc,
        ["Workload", "Robust config", "Recall mean/min", "Total CPU", "QPS"],
        [
            ("SIFT S3", "1024 / 80", "0.9967 / 0.993", "109.63 s", "723"),
            ("SIFT S5", "512 / 48", "0.9968 / 0.992", "104.98 s", "775"),
            ("CANDOR", "512 / 64", "0.9963 / 0.992", "88.59 s", "851"),
            ("GloVe S3", "512 / 384", "0.9995 / 0.998", "179.65 s", "114"),
            ("GloVe S5", "512 / 384", "0.9993 / 0.998", "170.62 s", "122"),
        ],
    )
    doc.add_paragraph(
        "Only SIFT S3 keeps a clear granularity win: 1024/80 uses 109.63 s "
        "total CPU versus 123.99 s for 512/64 (-11.6%) and raises QPS by 21%. "
        "CANDOR stays at 512/64 (88.59 s): 1024/80 saves 9.4% search CPU but "
        "raises insert-assignment CPU from 41.96 to 52.25 s, so total CPU is "
        "6.7% worse. SIFT S5 stays at 512/48 (104.98 s); 1024/80 is 2.5% "
        "slower, a tie. nlist 2048 loses on every workload because the "
        "required absolute nprobe doubles and the per-list matrix multiplies "
        "become small."
    )
    doc.add_paragraph(
        "This also explains the Quake boundary. Quake's dynamic results are on "
        "Wikipedia-12M and MSTuring100M, where a 2048-list flat index still has "
        "about 50K vectors per list and a hierarchy is needed to keep centroid "
        "selection cheap. At 1M vectors, a flat 1024-list index already has "
        "600-800 vectors per list; finer partitions only help when the probe "
        "width is raised enough to restore the worst-window recall. Quake's APS "
        "is evaluated mainly at a 90% target; at 99% our geometric transfer "
        "scanned almost the full fixed width. The batch lever remains execution "
        "plus target-aware probe width, not maintenance."
    )
    doc.add_paragraph(
        "Limitations: the GloVe 512/384 row is seed 48 only, and the 0.995 "
        "target table is single-seed. The CANDOR result uses the compatible "
        "protocol, not the official PyCANDY harness. SIFT/CANDOR multi-seed "
        "claims use worst-window recall; mean-recall claims would select smaller "
        "nprobe and are not interchangeable. Integer SIFT/CANDOR ties add about "
        "0.1 pp recall noise; SIFT 0.989 is borderline, while CANDOR 0.986 is a "
        "larger gap."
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
