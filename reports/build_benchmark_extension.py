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
DATA = ROOT / "reports" / "data" / "bench-v3"
OUT = ROOT / "reports"

TEAL = RGBColor(0x17, 0x83, 0x6D)
INK = RGBColor(0x22, 0x2A, 0x35)
GREY = RGBColor(0x5D, 0x69, 0x78)


def fmt(value: float, digits: int = 4) -> str:
    return f"{value:.{digits}f}"


def add_table(doc, frame: pd.DataFrame, columns: list[str], widths=None):
    table = doc.add_table(rows=1, cols=len(columns))
    table.style = "Light Grid Accent 1"
    hdr = table.rows[0].cells
    for index, column in enumerate(columns):
        hdr[index].text = column
        for paragraph in hdr[index].paragraphs:
            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(7.5)
    for _, row in frame.iterrows():
        cells = table.add_row().cells
        for index, column in enumerate(columns):
            value = row[column]
            if isinstance(value, float):
                value = fmt(value)
            cells[index].text = str(value)
            for paragraph in cells[index].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(7.5)
    if widths:
        for row in table.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Inches(width)


def table_for(aggregate: pd.DataFrame, benchmark: str, scenario: str) -> pd.DataFrame:
    frame = aggregate[
        (aggregate.benchmark == benchmark) & (aggregate.scenario == scenario)
    ].copy()
    order = [
        "Frozen",
        "GrowthScan",
        "SHIFT",
        "SHIFT-Budget",
        "SHIFT-Arbitrate",
        "PeriodicLocal",
        "PeriodicFull",
        "DeDrift",
        "SPFresh-LIRE",
        "Ada-IVF",
        "Quake-Cost",
    ]
    frame["_order"] = frame.method.map({name: index for index, name in enumerate(order)})
    frame = frame.sort_values("_order")
    frame["Recall@10"] = frame.recall_median.map(lambda x: f"{x:.4f}")
    frame["p95 (ms)"] = frame.p95_median.map(lambda x: f"{x:.3f}")
    frame["Serving CPU (s)"] = frame.serving_cpu_s.map(lambda x: f"{x:.2f}")
    frame["Maint. CPU (s)"] = frame.maintenance_cpu_s.map(lambda x: f"{x:.2f}")
    frame["Calls"] = frame.calls.fillna(0).astype(int).astype(str)
    return frame


def build_docx(aggregate: pd.DataFrame, prediction: pd.DataFrame):
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    styles = doc.styles
    styles["Normal"].font.name = "Times New Roman"
    styles["Normal"].font.size = Pt(10)
    for name in ("Title", "Heading 1", "Heading 2"):
        styles[name].font.name = "Times New Roman"

    title = doc.add_heading(
        "When Is Adaptive Index Maintenance Worth Its Cost?", level=0
    )
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = doc.add_paragraph(
        "External-Baseline Extension: SIFT1M, GloVe-1.2M and CANDOR-Bench"
    )
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.runs[0].bold = True
    subtitle.runs[0].font.size = Pt(12.5)
    line = doc.add_paragraph("SHIFT-ANN · DS4083 Big Data Analytics · 30 November 2026")
    line.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("Abstract", level=1)
    doc.add_paragraph(
        "This extension asks when an adaptive IVF maintenance schedule is worth "
        "its serving CPU. We compare Frozen, growth-scaled scanning, local "
        "repair under a carried budget, growth plus repair, periodic local "
        "repair, periodic full rebuild, DeDrift-Split, SPFresh/LIRE, Ada-IVF, "
        "and Quake-Cost on SIFT1M, GloVe-1.2M and a CANDOR-compatible SIFT "
        "stream. All methods share one IVF-Flat backend, one event stream, exact "
        "live-set Top-10 ground truth, a calibrated scan fraction and one CPU "
        "ledger. The answer is conditional. Under fixed-size churn, "
        "SHIFT-Budget gains 1.04 pp recall and 6.2% p95 on SIFT S5 at roughly "
        "Frozen CPU, and 0.71 pp recall with lower p95 on GloVe S5. Under "
        "insert-only growth, scan-width growth explains the recall recovery: "
        "SIFT S3 GrowthScan gains 1.49 pp for zero maintenance CPU, and CANDOR "
        "scan-only recovers 1.42 pp while full rebuilding does not. Diffuse "
        "writes make local repair untargetable; a cheap top-8 write-list share "
        "separates the regimes without label leakage."
    )

    doc.add_heading("1. Research Question and Protocol", level=1)
    doc.add_paragraph(
        "The treatment is the maintenance scheduler, not the mutation primitive. "
        "We separate five actions: no maintenance (Frozen), no maintenance plus "
        "growth-scaled scan width (GrowthScan), write-gated local repair (SHIFT), "
        "the same repair under a carried CPU-token budget (SHIFT-Budget), and "
        "growth-scaled scanning plus budgeted repair (SHIFT-Arbitrate). "
        "PeriodicLocal, PeriodicFull, DeDrift-Split, SPFresh/LIRE, Ada-IVF and "
        "Quake-Cost are external baselines."
    )
    doc.add_paragraph(
        "SIFT and GloVe use 12 windows, 10K inserts per window, 95% hotspot "
        "inserts after window 6, 600 online queries and 300 held-out queries per "
        "checkpoint, with seeds 45-47. S5 adds 10K deletes per window and uses "
        "insert-then-delete order. CANDOR uses 50K initial points, 9x100K "
        "sequential inserts to 1M, and exact dynamic ground truth. The base "
        "nprobe is calibrated on validation queries to the smallest value "
        "reaching Recall@10 >= 0.90 and then scaled by active nlist, so a "
        "splitting method is not penalized by a shrinking scan fraction."
    )
    doc.add_paragraph(
        "Baseline labels are strict: DeDrift and Ada-IVF have no official code "
        "that we found; SPFresh's official SPDK/SPTAG build was not executed; "
        "CANDOR uses a compatible protocol rather than the official PyCANDY "
        "harness. Those rows are paper-reproduced, not official results."
    )

    for heading, benchmark, scenario in [
        ("2. SIFT1M S3: Insert Growth", "SIFT1M", "S3"),
        ("3. SIFT1M S5: Fixed-Size Churn", "SIFT1M", "S5"),
        ("4. GloVe-1.2M S3", "GloVe-1.2M", "S3"),
        ("5. GloVe-1.2M S5", "GloVe-1.2M", "S5"),
        ("6. CANDOR-Compatible SIFT Growth", "CANDOR-Bench", "CANDOR"),
    ]:
        doc.add_heading(heading, level=1)
        frame = table_for(aggregate, benchmark, scenario)
        add_table(
            doc,
            frame,
            ["method", "Recall@10", "p95 (ms)", "Serving CPU (s)", "Maint. CPU (s)", "Calls"],
            [1.45, 0.85, 0.85, 1.0, 0.95, 0.55],
        )
        if benchmark == "SIFT1M" and scenario == "S3":
            doc.add_paragraph(
                "GrowthScan explains most of the recall recovery: +1.49 pp over "
                "Frozen for zero maintenance CPU. SHIFT-Budget adds 0.80 pp "
                "(paired median) but still does not reach GrowthScan. "
                "SHIFT-Arbitrate reaches 0.9168 at +18% serving CPU. Periodic "
                "full rebuild reaches 0.9130 but costs 2.19x Frozen serving CPU."
            )
        elif benchmark == "SIFT1M" and scenario == "S5":
            doc.add_paragraph(
                "With a stable live size, GrowthScan has no recall benefit. "
                "SHIFT-Budget gains 1.04 pp paired recall and reduces p95 by "
                "6.2% at essentially the Frozen CPU cost. Periodic full "
                "rebuilding gains another 0.23 pp recall and 14.6% p95 but uses "
                "2.06x serving CPU."
            )
        elif benchmark == "GloVe-1.2M" and scenario == "S3":
            doc.add_paragraph(
                "Local repair is the useful action here: SHIFT cuts p95 by 16.2% "
                "relative to Frozen at no measurable CPU increase. GrowthScan "
                "raises recall by 0.86 pp, but costs 12.4% more CPU and does not "
                "improve p95."
            )
        elif benchmark == "GloVe-1.2M" and scenario == "S5":
            doc.add_paragraph(
                "SHIFT-Budget is the best low-budget method: +0.71 pp recall and "
                "-10.9% raw p95 against Frozen at a slightly lower measured CPU. "
                "Full rebuilding gains 2.20 pp but costs 35.1% more serving CPU."
            )
        else:
            doc.add_paragraph(
                "The CANDOR stream is diffuse. The top eight lists cover only "
                "4-9% of each 100K-insert burst, so the SHIFT concentration gate "
                "makes zero maintenance calls and matches Frozen. Only scan-width "
                "growth recovers recall, at +64.6% serving CPU. Full rebuild buys "
                "0.22 pp recall for +93.3% CPU and does not reach scan-only recall."
            )

    doc.add_heading("7. Error and Signal Analysis", level=1)
    doc.add_paragraph(
        "The current-window signals are useful as gates but not as a portable "
        "predictor. Median Spearman correlation with next-window p95 change is "
        "0.10-0.36 across SIFT/GloVe, and negative on CANDOR. The top-8 write "
        "share is the strongest hand-designed separator: 0.265-0.295 on SIFT S3, "
        "0.144-0.170 on SIFT S5, 0.120-0.140 on GloVe S5, and only 0.037-0.093 on "
        "CANDOR. The scheduler uses the relative rule max(0.10, 8/K)."
    )
    doc.add_paragraph(
        "Two mechanisms must not be conflated. In growth workloads, the index "
        "scans a shrinking fraction of the live set. Local maintenance with a "
        "fixed K cannot recover that loss; growing nprobe can. In churn "
        "workloads, the live size is stable, so scan growth is wasted; local "
        "repair is the relevant action. This is the central insight for the next "
        "SHIFT controller."
    )
    doc.add_paragraph(
        "Monitoring is cheap: 0.05-0.07 s per SIFT/GloVe stream versus 100-600 s "
        "of serving CPU. Local maintenance is 1-10 s; six full rebuilds are "
        "128-171 s. The expensive mistake is therefore the maintenance primitive "
        "and the extra scan width, not the monitor."
    )

    doc.add_heading("8. Decision and Next Method Step", level=1)
    doc.add_paragraph(
        "The defensible thesis is: adaptive maintenance is worth its cost only "
        "when writes are spatially concentrated and the live set is not growing "
        "enough to require a scan-fraction correction. A write counter is "
        "necessary but not sufficient. The next method is a two-action controller "
        "that chooses local repair versus scan-width growth from the write-"
        "concentration histogram and live-size growth under one CPU budget."
    )
    doc.add_paragraph(
        "This is a boundary result. It is not a claim that SHIFT beats every "
        "periodic policy. See docs/GO_NO_GO.md for the formal GO/NO-GO revision."
    )

    doc.add_heading("Reproduction and Evidence", level=1)
    doc.add_paragraph(
        "Evidence: reports/data/bench-v3/ (combined_windows.csv, "
        "aggregate_summary.csv, paired_summary.csv, prediction_analysis.csv, "
        "maintenance_effect_summary.csv, figures/). Protocol details and run "
        "commands: docs/BENCHMARK_EXTENSION.md. Tests: .venv/bin/python -m "
        "pytest -q."
    )

    path = OUT / "SHIFT-ANN_Benchmark_Extension_Report.docx"
    doc.save(path)
    return path


def add_slide(prs, title: str, subtitle: str | None = None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(
        PInches(0.65), PInches(0.35), PInches(11.9), PInches(0.8)
    )
    frame = box.text_frame
    paragraph = frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = title
    run.font.size = PPt(28)
    run.font.bold = True
    run.font.color.rgb = INK
    if subtitle:
        paragraph = frame.add_paragraph()
        run = paragraph.add_run()
        run.text = subtitle
        run.font.size = PPt(14)
        run.font.color.rgb = GREY
    return slide


def add_bullets(slide, bullets, left=0.75, top=1.45, width=11.7, height=5.6):
    box = slide.shapes.add_textbox(
        PInches(left), PInches(top), PInches(width), PInches(height)
    )
    frame = box.text_frame
    frame.word_wrap = True
    for index, text in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = f"• {text}"
        run.font.size = PPt(18)
        run.font.color.rgb = INK
        paragraph.space_after = PPt(8)
    return slide


def build_pptx(aggregate: pd.DataFrame):
    prs = Presentation()
    prs.slide_width = PInches(13.333)
    prs.slide_height = PInches(7.5)
    slide = add_slide(
        prs,
        "When Is Adaptive Maintenance Worth Its Cost?",
        "External baselines on SIFT1M, GloVe-1.2M and CANDOR-Bench",
    )
    add_bullets(
        slide,
        [
            "Same IVF backend, event stream, exact live-set Top-10 and CPU ledger",
            "DeDrift-Split, SPFresh/LIRE, Ada-IVF, Quake-Cost, periodic local/full rebuild",
            "Separate maintenance from growth-scaled search width",
        ],
    )

    slide = add_slide(prs, "SIFT1M: growth and churn need different actions")
    add_bullets(
        slide,
        [
            "S3: GrowthScan +1.49 pp recall for zero maintenance CPU; SHIFT-Arbitrate +2.16 pp but +18% CPU",
            "S5: GrowthScan has no recall benefit; SHIFT-Budget +1.04 pp recall and -6.2% p95 at Frozen CPU",
            "PeriodicFull gains quality on S5 but costs 2.06x serving CPU",
        ],
    )

    slide = add_slide(prs, "GloVe-1.2M: local repair helps p95")
    add_bullets(
        slide,
        [
            "S3: SHIFT cuts p95 from 17.07 ms to 14.31 ms at similar CPU",
            "S5: SHIFT-Budget 0.8714 recall / 14.37 ms / 372.5 s versus Frozen 0.8634 / 16.13 ms / 411.0 s",
            "Full rebuild reaches 0.8853 recall but costs 555.3 s",
        ],
    )

    slide = add_slide(prs, "CANDOR: diffuse writes make repair untargetable")
    add_bullets(
        slide,
        [
            "Top-8 lists cover only 3.7-9.3% of each 100K-insert burst",
            "SHIFT-Budget makes zero calls and matches Frozen: 0.9806 / 6.12 ms / 119.6 s",
            "Scan-only reaches 0.9948 but costs 196.9 s and 10.27 ms p95; full rebuild does not recover recall",
        ],
    )

    slide = add_slide(prs, "The signal is a gate, not a portable predictor")
    add_bullets(
        slide,
        [
            "Top-8 write share: SIFT S3 0.27, SIFT S5 0.15, GloVe S5 0.13, CANDOR 0.04-0.09",
            "Rule: local repair only if top8_share >= max(0.10, 8/K)",
            "Spearman correlation with next-window p95 is only 0.10-0.36 and negative on CANDOR",
        ],
    )

    slide = add_slide(
        prs,
        "Decision: boundary claim, not a universal win",
        "Repair only when writes are concentrated and the live set is not growing much",
    )
    add_bullets(
        slide,
        [
            "Growth -> correct scan fraction or split lists",
            "Concentrated churn -> local repair under a carried CPU budget",
            "Diffuse growth -> skip maintenance; scan-only if recall matters more than p95",
            "Next step: two-action controller with marginal recall per CPU second",
        ],
    )

    path = OUT / "SHIFT-ANN_Benchmark_Extension_Talk.pptx"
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
    prediction = pd.read_csv(DATA / "prediction_analysis.csv")
    docx_path = build_docx(aggregate, prediction)
    pptx_path = build_pptx(aggregate)
    convert_pdf(docx_path)
    convert_pdf(pptx_path)
    print(docx_path)
    print(pptx_path)


if __name__ == "__main__":
    main()
