from __future__ import annotations

import subprocess
from pathlib import Path

from docx import Document


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "SHIFT-ANN_Final_Report.docx"


def replace_paragraph(doc, prefix, text):
    for paragraph in doc.paragraphs:
        if paragraph.text.startswith(prefix):
            for run in paragraph.runs:
                run.text = ""
            paragraph.runs[0].text = text
            return True
    return False


def main():
    doc = Document(REPORT)
    assert replace_paragraph(
        doc,
        "With execution fixed",
        "With execution fixed, the study asks whether finer flat IVF partitions "
        "reduce the probe budget at a strict 0.99 worst-window Recall@10. Seed "
        "48 alone selected SIFT 1024/64 and CANDOR 512/48, but those choices "
        "fail on other seeds: SIFT falls to 0.989 over seeds 45-47 and CANDOR "
        "to 0.986 over seeds 45-46. Charging update plus search, the robust "
        "operating point is SIFT S3 1024/80, SIFT S5 512/48, CANDOR 512/64 "
        "and GloVe 512/384.",
    )
    assert replace_paragraph(
        doc,
        "SIFT S3 saves 15.0% search CPU",
        "Only SIFT S3 keeps a clear granularity win: 1024/80 uses 109.63 s "
        "total CPU versus 123.99 s for 512/64 (-11.6%) and raises QPS by 21%. "
        "CANDOR stays at 512/64 (88.59 s): 1024/80 saves 9.4% search CPU but "
        "raises insert-assignment CPU from 41.96 to 52.25 s, so total CPU is "
        "6.7% worse. SIFT S5 stays at 512/48 (104.98 s); 1024/80 is 2.5% "
        "slower, a tie. nlist 2048 loses on every workload because the "
        "required absolute nprobe doubles and the per-list matrix multiplies "
        "become small.",
    )
    table = None
    for candidate in doc.tables:
        if (
            len(candidate.columns) == 5
            and candidate.rows[0].cells[1].text == "Robust config"
        ):
            table = candidate
            break
    assert table is not None
    rows = [
        ("SIFT S3", "1024 / 80", "0.9967 / 0.993", "109.63 s", "723"),
        ("SIFT S5", "512 / 48", "0.9968 / 0.992", "104.98 s", "775"),
        ("CANDOR", "512 / 64", "0.9963 / 0.992", "88.59 s", "851"),
        ("GloVe S3", "512 / 384", "0.9995 / 0.998", "179.65 s", "114"),
        ("GloVe S5", "512 / 384", "0.9993 / 0.998", "170.62 s", "122"),
    ]
    headers = ("Workload", "Robust config", "Recall mean/min", "Total CPU", "QPS")
    for index, text in enumerate(headers):
        table.rows[0].cells[index].text = text
    for row_index, row in enumerate(rows, start=1):
        for column_index, value in enumerate(row):
            table.rows[row_index].cells[column_index].text = value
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
