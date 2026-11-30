from __future__ import annotations

import subprocess
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches as PInches
from pptx.util import Pt as PPt


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "reports" / "data" / "bench-v8"
OUT = ROOT / "reports"
INK = RGBColor(0x22, 0x2A, 0x35)
GREY = RGBColor(0x5D, 0x69, 0x78)


def add_table(doc, frame, columns):
    table = doc.add_table(rows=1, cols=len(columns))
    table.style = "Light Grid Accent 1"
    for index, column in enumerate(columns):
        table.rows[0].cells[index].text = column
        for paragraph in table.rows[0].cells[index].paragraphs:
            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(7.5)
    for _, row in frame.iterrows():
        cells = table.add_row().cells
        for index, column in enumerate(columns):
            value = row[column]
            if isinstance(value, float):
                value = f"{value:.4f}"
            cells[index].text = str(value)
            for paragraph in cells[index].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(7.5)


def build_docx(aggregate, paired, heldout, closed, grouped, frontier, batch):
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    styles = doc.styles
    styles["Normal"].font.name = "Times New Roman"
    styles["Normal"].font.size = Pt(10)
    for name in ("Title", "Heading 1"):
        styles[name].font.name = "Times New Roman"

    title = doc.add_heading("SHIFT-Router: What Quake Actually Contributes", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = doc.add_paragraph(
        "A benchmark-driven update to the SHIFT-ANN streaming IVF study"
    )
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.runs[0].bold = True
    subtitle.runs[0].font.size = Pt(12)
    doc.add_paragraph("SHIFT-ANN · DS4083 Big Data Analytics · 30 November 2026")

    doc.add_heading("1. Quake Diagnosis", level=1)
    doc.add_paragraph(
        "Quake's primary paper separates access-aware cost maintenance, "
        "neighborhood refinement, Adaptive Partition Scanning (APS), "
        "multi-level partitioning and multi-query execution. Its maintenance "
        "ablation reports 90.5% recall / 86.3 s search for full Quake, 88.1% / "
        "101.7 s for NoRef, 90.1% / 93.5 s for NoCost, and 66.2% recall for "
        "NoRej. APS reaches 91.2% recall at a 90% target with nprobe 20.2 and "
        "0.48 ms."
    )
    doc.add_paragraph(
        "On our single-level IVF-Flat backend, cost-model split without APS "
        "loses 1.1 pp recall on SIFT. Adding refinement helps GloVe S5 and "
        "CANDOR but still loses recall on SIFT. A centroid-radius early stop, "
        "exact or quantile, did not reduce scanned lists in 128-D SIFT. A "
        "geometric APS implementation did terminate early, but its nominal 90% "
        "target produced only 85.7% observed recall; 97% and 99% internal "
        "targets produced 88.4% and 89.4%. A 99.5% target still lost 0.63 pp; "
        "100% matched recall but scanned almost every list and added overhead. "
        "The transferable lesson is: "
        "refinement and access cost matter, but a calibrated APS and execution "
        "design are the missing performance source."
    )

    doc.add_heading("2. SHIFT-Router", level=1)
    doc.add_paragraph(
        "The router uses only pre-query causal signals: top-8 write-list share, "
        "live-set growth, prior-window query shift, partition size CV, and the "
        "current latency ratio. It scans when writes are diffuse, repairs when "
        "the live set is stable, scans when growth is paired with high query "
        "shift, and performs a refined split when growth is paired with "
        "partition imbalance."
    )
    columns = [
        "benchmark",
        "scenario",
        "method",
        "recall_median",
        "p95_median",
        "serving_cpu_s",
        "calls",
    ]
    frame = aggregate[
        aggregate.method.isin(
            [
                "Frozen",
                "GrowthScan",
                "SHIFT-Budget",
                "SHIFT-Router",
                "SHIFT-Router-Cap15",
            ]
        )
    ].copy()
    frame["calls"] = frame.calls.fillna(0).astype(int)
    add_table(doc, frame[columns], columns)
    doc.add_paragraph(
        "Delta columns below are paired per-seed medians against Frozen."
    )
    p = paired[paired.method.isin(["SHIFT-Router", "SHIFT-Router-Cap15"])][
        [
            "benchmark",
            "scenario",
            "recall_delta_pp",
            "p95_delta_pct",
            "serving_cpu_delta_pct",
        ]
    ]
    add_table(
        doc,
        p,
        ["benchmark", "scenario", "recall_delta_pp", "p95_delta_pct", "serving_cpu_delta_pct"],
    )
    doc.add_paragraph(
        "Router gains recall on every scenario: +1.49 pp SIFT S3, +1.04 pp SIFT "
        "S5, +1.40 pp GloVe S3, +0.61 pp GloVe S5 and +2.44 pp CANDOR. It is not "
        "a universal latency winner. Capping the CANDOR scan multiplier at 1.5 "
        "trades 0.6 pp recall for a much lower penalty: 1.85 pp recall, +48.1% "
        "p95 and +41.2% CPU. GloVe S3 pays 6.4% p95."
    )
    doc.add_heading("3. Decision", level=1)
    doc.add_paragraph(
        "Keep SHIFT-Router as a boundary-aware controller. Do not claim that a "
        "Quake-style split alone explains Quake's performance. The next step is "
        "to implement Quake's geometric APS rather than a radius bound, and to "
        "test whether a per-query scan policy can keep the router's recall gain "
        "without the S3/CANDOR p95 increase."
    )
    doc.add_paragraph(
        "Evidence: reports/data/bench-v8/, docs/SHIFT_ROUTER_V8.md. "
        "Tests: .venv/bin/python -m pytest -q."
    )
    doc.add_heading("4. Held-Out Seed 48", level=1)
    doc.add_paragraph(
        "Thresholds were frozen after seeds 45-47. Seed 48 was run once on "
        "SIFT1M and GloVe. Every workload retained a positive recall delta."
    )
    add_table(
        doc,
        heldout,
        [
            "benchmark",
            "scenario",
            "method",
            "recall_median",
            "p95_median",
            "serving_cpu_s",
        ],
    )
    doc.add_paragraph(
        "Router deltas: SIFT S3 +1.45 pp / +7.7% p95 / +11.3% CPU; SIFT S5 "
        "+0.84 pp / -7.8% / +5.9%; GloVe S3 +1.45 pp / +4.7% / +7.5%; GloVe S5 "
        "+0.87 pp / -20.6% / -15.3%. CANDOR seed 48 was not run."
    )
    doc.add_heading("5. Closed-Loop Recall Monitoring", level=1)
    doc.add_paragraph(
        "Fixed validation monitoring was not representative: it reported "
        "0.92-0.95 while drifted GloVe evaluation recall was 0.77-0.89. "
        "Monitoring the current online-query sample is representative, but "
        "exact ground truth is expensive."
    )
    add_table(
        doc,
        closed,
        [
            "benchmark",
            "scenario",
            "method",
            "recall_median",
            "p95_median",
            "serving_cpu_s",
        ],
    )
    doc.add_paragraph(
        "An exact online 0.90 target reaches 0.9390 on SIFT S3 and 0.9009 on "
        "GloVe S3, but serving CPU rises from 98.1 to 199.6 s and from 306.5 to "
        "672.4 s. A 0.88 target is cheaper but still loses to the open-loop "
        "Router. Periodic monitoring or a calibrated proxy is the next step."
    )
    doc.add_paragraph(
        "Monitoring every third window reduces monitor CPU about 3x, but the "
        "cost remains high. SIFT S3 every-3 target 0.88 reaches 0.9209 / "
        "5.997 ms / 135.63 s versus Router 0.9098 / 4.468 ms / 112.95 s. "
        "GloVe S3 every-3 target 0.88 reaches 0.8782 / 17.752 ms / 475.37 s "
        "versus Router 0.8434 / 13.141 ms / 333.87 s."
    )
    doc.add_heading("6. Quake Multi-Query Execution", level=1)
    doc.add_paragraph(
        "The same index and nprobe with queries grouped by partition is much "
        "faster than the per-query path. SIFT1M 650K at nprobe 10 improves "
        "5.18x; GloVe 850K at nprobe 48 improves 6.78x. SIFT has zero distance "
        "mismatches and five equal-distance ID ties; GloVe has zero result "
        "mismatches. This is a throughput result, not a P95 result."
    )
    add_table(
        doc,
        grouped,
        [
            "dataset",
            "live_size",
            "nprobe",
            "queries",
            "per_query_cpu_s",
            "grouped_cpu_s",
            "cpu_speedup",
            "qps_per_query",
            "qps_grouped",
        ],
    )
    doc.add_paragraph(
        "Batch execution can buy more probes under the same CPU. On SIFT1M, "
        "per-query nprobe 10 is 0.9107 recall / 2.587 s, while grouped nprobe "
        "48 is 0.9980 / 2.000 s. On GloVe, per-query nprobe 48 is 0.9303 / "
        "13.158 s, while grouped nprobe 128 is 0.9763 / 5.083 s. This is a "
        "batch frontier, not a P95 result."
    )
    add_table(
        doc,
        frontier,
        ["dataset", "path", "nprobe", "recall", "cpu_s", "qps"],
    )
    doc.add_heading("7. Dynamic Batch Mode", level=1)
    doc.add_paragraph(
        "In held-out seed 48 dynamic streams, grouped high-nprobe beats per-query "
        "base on recall, total CPU and QPS simultaneously. SIFT S3 raises recall "
        "from 0.9074 to 0.9959 while lowering CPU from 56.20 to 41.79 s; GloVe "
        "S3 raises recall from 0.8618 to 0.9537 and lowers CPU from 235.55 to "
        "96.48 s. Router maintenance under grouped high changes no recall and "
        "costs 0.008-0.022 s. Batch serving therefore shifts the binding "
        "constraint from maintenance to execution and scan width."
    )
    add_table(
        doc,
        batch,
        [
            "dataset",
            "scenario",
            "method",
            "recall_mean",
            "total_cpu_s",
            "qps_mean",
            "maintenance_cpu_s",
        ],
    )
    doc.add_paragraph(
        "The direction replicates on seeds 45-47. SIFT S3/S5 grouped high reaches "
        "0.9968/0.9969 recall versus 0.9006/0.8987 for per-query base, while "
        "using 128.6/126.5 s versus 179.8/166.9 s. GloVe S3/S5 reaches "
        "0.9529/0.9528 at 286/283 s versus 0.8610/0.8601 at 681/687 s. CANDOR "
        "batch reaches 0.9957 at 45.0 s versus 0.9572 at 65.4 s."
    )
    doc.add_paragraph(
        "S1/S2 checks also favor grouped high. SIFT S1 is 0.9236 -> 0.9974 and "
        "159.6 -> 132.2 s; SIFT S2 is 0.8966 -> 0.9952 and 136.2 -> 104.7 s. "
        "GloVe S1 is 0.9307 -> 0.9791 and 715.0 -> 295.0 s; GloVe S2 is 0.9111 "
        "-> 0.9715 and 651.8 -> 262.1 s. CANDOR seed 48 is 0.9512 -> 0.9947 and "
        "64.9 -> 45.6 s."
    )
    doc.add_paragraph(
        "A target sweep shows that the minimum grouped nprobe for worst-window "
        "recall >= 0.99 is 48 on SIFT and CANDOR, but 256 on GloVe. GloVe 128 "
        "is 0.9537 and 160 is 0.9705; these are stronger baselines, not 0.99 "
        "solutions. GloVe 256 still uses 166.6 s search CPU versus 664.3 s for "
        "the per-query base."
    )
    doc.add_paragraph(
        "S1/S2 minimum probes are workload-dependent as well: SIFT S1/S2 need "
        "40, GloVe S1 needs 192 and GloVe S2 needs 256. The correct deployment "
        "policy is target-aware, not a single fixed nprobe."
    )
    doc.add_paragraph(
        "Maintenance cannot replace missing probes. GQ-low SIFT S3/S5 is "
        "0.9878/0.9876 and GloVe is 0.9537/0.9535; adding Router maintenance "
        "changes no recall and costs only 0.008-0.023 s. The target-aware "
        "nprobe is necessary."
    )

    path = OUT / "SHIFT-ANN_Router_Update_Report.docx"
    doc.save(path)
    return path


def add_slide(prs, title, bullets, subtitle=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(PInches(0.65), PInches(0.35), PInches(12), PInches(1.0))
    paragraph = box.text_frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = title
    run.font.size = PPt(28)
    run.font.bold = True
    run.font.color.rgb = INK
    if subtitle:
        paragraph = box.text_frame.add_paragraph()
        run = paragraph.add_run()
        run.text = subtitle
        run.font.size = PPt(14)
        run.font.color.rgb = GREY
    body = slide.shapes.add_textbox(PInches(0.85), PInches(1.60), PInches(11.5), PInches(5.2))
    frame = body.text_frame
    frame.word_wrap = True
    for index, text in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = f"• {text}"
        run.font.size = PPt(18)
        run.font.color.rgb = INK
        paragraph.space_after = PPt(8)
    return slide


def build_pptx():
    prs = Presentation()
    prs.slide_width = PInches(13.333)
    prs.slide_height = PInches(7.5)
    add_slide(
        prs,
        "SHIFT-Router",
        [
            "Quake diagnosis: cost split + refinement, but APS and execution design are missing",
            "Three-way controller: scan, local repair, refined split",
            "Benchmarks: SIFT1M, GloVe-1.2M, CANDOR-compatible SIFT",
        ],
    )
    add_slide(
        prs,
        "Quake Is a System Effect",
        [
            "Paper Table 7: full 90.5% / 86.3s; NoRef 88.1% / 101.7s; NoRej 66.2%",
            "Cost split alone loses 1.1 pp recall on SIFT",
            "Refinement helps GloVe S5 and CANDOR but not SIFT",
            "Centroid-radius early stop scanned the same 9.15 lists; APS is still missing",
        ],
    )
    add_slide(
        prs,
        "Router Results vs Frozen",
        [
            "SIFT S3 +1.49 pp recall, +11.6% p95, +10.6% CPU (scan-only)",
            "SIFT S5 +1.04 pp recall, +5.7% p95, +12.1% CPU (local repair)",
            "GloVe S3 +1.40 pp recall, +6.4% p95, +6.9% CPU (refined split)",
            "GloVe S5 +0.61 pp recall, +0.9% p95, +0.3% CPU (local repair)",
            "CANDOR +2.44 pp recall, +72.6% p95, +59.7% CPU (scan-only)",
        ],
    )
    add_slide(
        prs,
        "Decision",
        [
            "Keep Router as boundary-aware controller, not a universal p95 winner",
            "Geometric APS terminates early but is over-confident: 90% target -> 85.7% observed",
            "Cap CANDOR scan at 1.5x: 0.9805 recall, 6.409 ms, 128.3 s",
            "Next: calibrate APS against validation recall, not nominal probability",
        ],
    )
    add_slide(
        prs,
        "Held-Out Seed 48",
        [
            "SIFT S3: +1.45 pp recall, +7.7% p95",
            "SIFT S5: +0.84 pp, -7.8% p95",
            "GloVe S3: +1.45 pp, +4.7% p95",
            "GloVe S5: +0.87 pp, -20.6% p95",
        ],
    )
    add_slide(
        prs,
        "Recall Monitoring Is Representative but Expensive",
        [
            "Fixed validation monitor: 0.92-0.95 vs eval 0.77-0.89 -> population mismatch",
            "Online exact monitor reaches 0.9009 GloVe S3, but CPU 306.5 -> 672.4 s",
            "SIFT S3: 0.9098 -> 0.9390, p95 3.74 -> 7.25 ms, CPU 98.1 -> 199.6 s",
            "Target 0.88 still loses to open-loop Router",
            "Next: periodic exact monitoring or calibrated proxy",
        ],
    )
    add_slide(
        prs,
        "Quake Also Wins Through Batch Execution",
        [
            "Group queries by partition and scan each list once per batch",
            "SIFT1M: 5.18x CPU speedup, 462 -> 2395 QPS",
            "GloVe: 6.78x CPU speedup, 92 -> 624 QPS",
            "SIFT distance mismatches 0/900; ID ties 5/900; GloVe exact match",
            "This is throughput, not a per-query P95 claim",
        ],
    )
    add_slide(
        prs,
        "Grouped Scan Frontier",
        [
            "SIFT: per-query nprobe 10 = 0.9107 / 2.587 s; grouped nprobe 48 = 0.9980 / 2.000 s",
            "GloVe: per-query nprobe 48 = 0.9303 / 13.158 s; grouped nprobe 128 = 0.9763 / 5.083 s",
            "Equal or lower CPU buys 4.6-8.7 pp more recall",
            "Next: replay dynamic stream in batch mode; P95 is separate",
        ],
    )
    add_slide(
        prs,
        "Dynamic Batch Mode Reverses the Maintenance Tradeoff",
        [
            "SIFT S3: 0.9074 / 56.20 s / 391 QPS -> 0.9959 / 41.79 s / 571 QPS",
            "SIFT S5: 0.9056 / 54.32 s -> 0.9963 / 41.42 s",
            "GloVe S3: 0.8618 / 235.55 s -> 0.9537 / 96.48 s",
            "GloVe S5: 0.8640 / 224.97 s -> 0.9535 / 93.67 s",
            "Maintenance under grouped-high costs <0.022 s and changes no recall",
        ],
    )
    path = OUT / "SHIFT-ANN_Router_Update_Talk.pptx"
    prs.save(path)
    return path


def convert_pdf(path: Path):
    subprocess.run(
        [
            "libreoffice",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(path.parent),
            str(path),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )


def main():
    aggregate = pd.read_csv(DATA / "aggregate_summary.csv")
    paired = pd.read_csv(DATA / "paired_summary.csv")
    heldout = pd.read_csv(ROOT / "reports" / "data" / "bench-v12" / "aggregate_summary.csv")
    heldout = heldout[heldout.method.isin(["Frozen", "GrowthScan", "SHIFT-Router"])].copy()
    heldout["calls"] = heldout.calls.fillna(0).astype(int)
    closed = pd.read_csv(ROOT / "reports" / "data" / "bench-v16" / "aggregate_summary.csv")
    closed = closed[
        closed.method.isin(
            [
                "SHIFT-Router",
                "SHIFT-Router-RecallOnline",
                "SHIFT-Router-RecallOnline88",
                "SHIFT-Router-RecallOnlineP3",
                "SHIFT-Router-RecallOnlineP3-88",
            ]
        )
    ].copy()
    closed["calls"] = closed.calls.fillna(0).astype(int)
    grouped = pd.read_csv(ROOT / "reports" / "data" / "bench-v17" / "grouped_scan.csv")
    sift = pd.read_csv(ROOT / "reports" / "data" / "bench-v18" / "grouped_frontier_sift.csv")
    glove = pd.read_csv(ROOT / "reports" / "data" / "bench-v18" / "grouped_frontier_glove.csv")
    frontier = pd.concat(
        [
            sift.assign(
                path="per-query",
                recall=sift.per_query_recall,
                cpu_s=sift.per_query_cpu_s,
                qps=sift.per_query_qps,
            ),
            sift.assign(
                path="grouped",
                recall=sift.grouped_recall,
                cpu_s=sift.grouped_cpu_s,
                qps=sift.grouped_qps,
            ),
            glove.assign(
                path="per-query",
                recall=glove.per_query_recall,
                cpu_s=glove.per_query_cpu_s,
                qps=glove.per_query_qps,
            ),
            glove.assign(
                path="grouped",
                recall=glove.grouped_recall,
                cpu_s=glove.grouped_cpu_s,
                qps=glove.grouped_qps,
            ),
        ],
        ignore_index=True,
    )[["dataset", "path", "nprobe", "recall", "cpu_s", "qps"]]
    batch = pd.read_csv(ROOT / "reports" / "data" / "bench-v19" / "batch_stream_summary.csv")
    docx_path = build_docx(aggregate, paired, heldout, closed, grouped, frontier, batch)
    pptx_path = build_pptx()
    convert_pdf(docx_path)
    convert_pdf(pptx_path)
    print(docx_path)
    print(pptx_path)


if __name__ == "__main__":
    main()
