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
REPORT = ROOT / "results" / "report-writegate2"
GLOVE = ROOT / "results" / "report-glove"
REBUILD = ROOT / "results" / "final-test-rebuild" / "rebuild_reference.csv"
PREDICT = ROOT / "results" / "final-writegate2-predictive" / "risk_predictive_summary.csv"
OUT = ROOT / "reports"


def pct(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}%"


def load_tables():
    aggregate = pd.read_csv(REPORT / "aggregate_summary.csv")
    seeds = pd.read_csv(REPORT / "seed_summary.csv")
    paired = pd.read_csv(REPORT / "paired_vs_clock_summary.csv")
    glove = pd.read_csv(GLOVE / "seed_summary.csv")
    rebuild = pd.read_csv(REBUILD) if REBUILD.exists() else pd.DataFrame()
    predict = pd.read_csv(PREDICT) if PREDICT.exists() else pd.DataFrame()
    return aggregate, seeds, paired, glove, rebuild, predict


def clock_budget_table():
    rows = []
    sources = [
        ("2", ROOT / "results" / "final-writegate2" / "window_records.csv", 6),
        ("4", ROOT / "results" / "final-test" / "window_records.csv", 3),
        ("8", ROOT / "results" / "clock-sweep-8" / "window_records.csv", 1),
    ]
    for period, path, calls in sources:
        if not path.exists():
            continue
        frame = pd.read_csv(path)
        frame = frame[(frame.method == "Clock") & (frame.window > 0)]
        per_seed = (
            frame.groupby(["scenario", "stream_seed"], as_index=False)
            .agg(
                recall=("eval_recall", "mean"),
                p95=("eval_p95_ms", "median"),
                maintenance=("maintenance_cpu_s", "sum"),
            )
        )
        med = (
            per_seed.groupby("scenario", as_index=False)
            .agg(
                recall_median=("recall", "median"),
                p95_median_ms=("p95", "median"),
                maintenance_cpu_median_s=("maintenance", "median"),
            )
            .assign(period=int(period), calls=int(calls))
        )
        rows.append(med)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def add_table(doc: Document, frame: pd.DataFrame, columns: list[str], widths: list[float] | None = None):
    table = doc.add_table(rows=1, cols=len(columns))
    table.style = "Light Grid Accent 1"
    hdr = table.rows[0].cells
    for i, column in enumerate(columns):
        hdr[i].text = column
        for paragraph in hdr[i].paragraphs:
            for run in paragraph.runs:
                run.bold = True
                run.font.size = Pt(8)
    for _, row in frame.iterrows():
        cells = table.add_row().cells
        for i, column in enumerate(columns):
            value = row[column]
            if isinstance(value, float):
                value = f"{value:.4f}"
            cells[i].text = str(value)
            for paragraph in cells[i].paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(8)
    if widths:
        for row in table.rows:
            for idx, width in enumerate(widths):
                row.cells[idx].width = Inches(width)
    return table


def build_docx(aggregate, seeds, paired, glove, rebuild, predict):
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)
    styles = doc.styles
    styles["Normal"].font.name = "Times New Roman"
    styles["Normal"].font.size = Pt(10.5)
    for name in ("Title", "Heading 1", "Heading 2"):
        styles[name].font.name = "Times New Roman"

    title = doc.add_heading(
        "When Is Adaptive Index Maintenance Worth Its Cost?", level=0
    )
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle = doc.add_paragraph(
        "A Matched-Cost Study of Streaming IVF Vector Search"
    )
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.runs[0].bold = True
    subtitle.runs[0].font.size = Pt(13)
    line = doc.add_paragraph("SHIFT-ANN · DS4083 Big Data Analytics · 29 November 2026")
    line.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("Abstract", level=1)
    doc.add_paragraph(
        "Streaming vector search shares one CPU envelope between serving queries and "
        "maintaining the index. This report asks when spending that CPU on index "
        "maintenance is better than not spending it, and whether a query-aware "
        "monitor improves the decision. We evaluate Quake IVF on full SIFT1M with "
        "650k initial live vectors, 12 streaming windows, exact live-set top-10 at "
        "every checkpoint, and three held-out workload seeds. Under write-heavy "
        "growth or fixed-size churn, Frozen p95 latency rises by roughly 31--50%, "
        "while a period-2 clock with six maintenance calls recovers it. Under "
        "query-only drift, the same maintenance has no quality benefit and costs "
        "about 1.1 s of "
        "scheduler CPU. A write-activity gate matches periodic maintenance in "
        "write-heavy regimes while skipping all maintenance under query-only drift. "
        "A fixed-region query-aware monitor adds 1--3% CPU and does not produce a "
        "consistent decision advantage. Doubling nprobe raises recall by 5--7 points "
        "but raises p95 latency by about 80--90%, which is not competitive under the "
        "SLO. GloVe exposes a harder boundary: strong content shift lowers recall, "
        "and local maintenance alone does not recover it. The defensible claim is "
        "conditional: adaptive maintenance is worth its cost when writes create "
        "structural pressure, not when only queries move."
    )

    doc.add_heading("1. Motivation and Prior Evidence", level=1)
    doc.add_paragraph(
        "Quake, Ada-IVF, SPFresh, DeDrift and CrackIVF establish that index "
        "maintenance matters and that adaptive indexing is possible. Quake prices an "
        "individual maintenance action but leaves the call schedule to the user. "
        "Ada-IVF triggers per-partition re-clustering and reports metadata tracking "
        "taking up to 20% of maintenance time. SPFresh and DeDrift focus on how to "
        "repair or refresh the index. CANDOR-Bench makes the workload dynamic but "
        "does not make the trigger the treatment. A 2026 matched-budget study finds "
        "that a navigability-triggered repair schedule does not beat a fixed-cadence "
        "schedule for graph ANN, and warns that interpolating a concave budget curve "
        "manufactures false gains."
    )
    doc.add_paragraph(
        "The earlier SHIFT-ANN pilot on a 50k SIFT subset reported PILOT_NO_GO. That "
        "result is preserved: S3 passed in one of three seeds and S5 in zero of "
        "three. The audit identified two reasons that the pilot could not answer the "
        "research question: Frozen recall stayed near the 0.90 target, so there was "
        "no headroom for repair, and the comparison was not run at matched realized "
        "CPU. This report replaces the 50k workload with a held-out full-scale one."
    )

    doc.add_heading("2. Experimental Design", level=1)
    doc.add_heading("2.1 Formal control view", level=2)
    doc.add_paragraph(
        "Let L_t be the live set at window t and I_t the index. A maintenance "
        "primitive m maps (I_t, region) to a new index at measured CPU cost c_m. "
        "A scheduler chooses a set of maintenance calls and a query probe width at "
        "each opportunity. The control objective is to minimize the sum of SLO "
        "violations over a horizon subject to the charged monitor, maintenance and "
        "extra-scan CPU staying within the run budget. We do not assume that "
        "maintenance is the only action: ScanOnly is the alternative use of the "
        "same CPU. This is why a positive result for Clock is not automatically a "
        "negative result for the research question; it localizes where maintenance "
        "is the right action."
    )
    prior_rows = pd.DataFrame(
        [
            ["Quake", "OSDI 2025", "adaptive split/merge", "user-triggered; scheduling future work"],
            ["Ada-IVF", "arXiv 2024", "per-partition re-cluster", "score after update batch; monitoring up to 20%"],
            ["SPFresh", "SOSP 2023", "in-place split/merge", "posting-size policy"],
            ["CrackIVF", "PVLDB 2025", "incremental IVF build", "query volume; static workload"],
            ["CANDOR-Bench", "PACMMOD 2026", "dynamic ANNS benchmark", "trigger is not the treatment"],
            ["Matched-budget repair", "arXiv 2026 v2", "graph edge repair", "trigger treated; negative at matched budget"],
            ["This study", "2026", "fixed IVF split/merge", "4-window gate, charged monitor, test seeds"],
        ],
        columns=["Work", "Venue", "Repair object", "Trigger / limitation"],
    )
    add_table(doc, prior_rows, list(prior_rows.columns))
    doc.add_paragraph(
        "The matrix makes the narrow contribution precise: the repair operator is "
        "held fixed, the trigger is the treatment, monitoring is charged, and the "
        "evaluation uses a point-in-time live-set oracle. The contribution is an "
        "empirical boundary, not a new split/merge algorithm."
    )
    doc.add_paragraph(
        "We use the public ANN-Benchmarks SIFT1M vectors and queries. A 50k "
        "calibration sample fits 64 fixed monitoring regions. Each stream starts "
        "with 650k live vectors. S2 changes only the query hotspot and inserts "
        "nothing. S3 inserts 50k vectors outside the future hotspot before drift and "
        "then 70k vectors into the hotspot. S5 uses equal insert and delete volume "
        "and keeps the live set at 650k. Each stream has 12 windows, 10k updates and "
        "1,200 online requests per window. The held-out evaluation panel contains "
        "200 test queries per checkpoint, drawn from the test query pool, and exact "
        "top-10 is recomputed over the current live set."
    )
    doc.add_paragraph(
        "Quake is pinned at commit 0651c88c5c71343191ef06ee4ed292cb4a01e1aa. We use "
        "512 IVF partitions and one search thread. Validation selects nprobe=10 at "
        "≈0.91 initial Recall@10. The internal maintenance primitive is a fixed "
        "split/merge policy with a 3,000-vector upper bound. We patched the pinned "
        "Quake delete path to remove a reproducible batch-deletion crash; the patch "
        "does not change split or search semantics. Timing uses process CPU time, "
        "separately accounting for monitoring, maintenance, online query and update "
        "work. The final comparison uses two-window decision opportunities for "
        "Clock, UpdateGate and SHIFT."
    )
    doc.add_paragraph(
        "Frozen performs no maintenance. Clock maintains every two windows; a "
        "four- and eight-window cadence sweep is reported below. UpdateGate performs "
        "the same calls only if at least 10k updates occurred since the previous "
        "call. SHIFT-Maint uses a fixed-region risk estimate with the same "
        "opportunity. ScanOnly doubles nprobe and does no "
        "maintenance. All results below use test queries and workload seeds 45--47, "
        "which were not used for policy design."
    )

    doc.add_heading("3. Results", level=1)
    doc.add_heading("3.1 What degrades: latency, not recall", level=2)
    frozen = seeds[(seeds.method == "Frozen") & seeds.scenario.isin(["S3", "S5"])].copy()
    frozen_h1 = frozen.groupby("scenario", as_index=False).agg(
        p95_max_increase_median=("p95_increase_max_pct", "median"),
        p95_max_increase_min=("p95_increase_max_pct", "min"),
        p95_max_increase_max=("p95_increase_max_pct", "max"),
        recall_min=("recall_min", "min"),
    )
    doc.add_paragraph(
        "Frozen Recall@10 remains between 0.91 and 0.93 in all three scenarios, but "
        "the maximum checkpoint p95 increases by roughly 31--50% under S3 and S5. "
        "The degradation is therefore a tail-latency and structural-imbalance "
        "problem, not a recall collapse. A trigger that only watches recall would "
        "miss it."
    )
    add_table(
        doc,
        frozen_h1,
        [
            "scenario",
            "p95_max_increase_median",
            "p95_max_increase_min",
            "p95_max_increase_max",
            "recall_min",
        ],
    )
    for scenario in ("S3", "S5"):
        fig = REPORT / "figures" / f"{scenario}_p95.png"
        if fig.exists():
            doc.add_picture(str(fig), width=Inches(6.4))
            doc.add_paragraph(
                f"Figure. {scenario} p95 trajectories. Maintenance holds the tail "
                "latency below the Frozen trajectory."
            ).alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("3.2 Periodic maintenance is a strong baseline", level=2)
    table_cols = [
        "scenario",
        "method",
        "recall_median",
        "p95_median",
        "calls_median",
        "overhead_median_s",
    ]
    add_table(doc, aggregate[table_cols].round(4), table_cols)
    doc.add_paragraph(
        "A period-2 Clock recovers the S3 and S5 tail from the Frozen trajectory "
        "with six calls. The period-4 Clock uses three calls and spends slightly "
        "less maintenance CPU, but under-maintains S3. This reproduces the caution "
        "from the 2026 matched-budget graph study: a tuned clock is a hard baseline "
        "for trigger research."
    )
    if not rebuild.empty:
        rebuild_agg = (
            rebuild.groupby("scenario", as_index=False)
            .agg(
                live_size=("live_size", "median"),
                recall_median=("recall", "median"),
                p95_median_ms=("p95_ms", "median"),
                build_cpu_median_s=("build_cpu_s", "median"),
            )
            .round(4)
        )
        doc.add_paragraph(
            "A final-checkpoint full rebuild is the high-quality reference, not a "
            "matched online baseline. It uses a blocking global build and a new "
            "memory image. Its quality is slightly higher than the maintained index, "
            "especially on churn, while a rebuild at window 12 costs about "
            "2.25--2.55 CPU-seconds on this machine."
        )
        add_table(doc, rebuild_agg, list(rebuild_agg.columns))

    doc.add_heading("3.3 Where adaptivity pays", level=2)
    pair_cols = [
        "scenario",
        "method",
        "recall_delta_pp_median",
        "p95_delta_pct_median",
        "overhead_delta_s_median",
        "calls_delta_median",
    ]
    add_table(doc, paired[pair_cols].round(4), pair_cols)
    doc.add_paragraph(
        "UpdateGate matches Clock's six calls in write-heavy S3 and S5, with p95 "
        "and recall within measurement noise and slightly lower or equal total CPU. "
        "SHIFT-Maint sometimes skips one churn call, but its monitor erases the "
        "saving. The important difference appears in S2: with queries moving but no "
        "writes, both gates skip maintenance, preserving recall and median p95 "
        "while saving roughly 1.1 s of scheduler CPU. Fixed-region query "
        "monitoring adds about 0.1--0.3 s over the same run and does not improve "
        "the decision. The monitor therefore does not pay for itself at this scale."
    )
    if not predict.empty:
        predictive_table = predict[
            ["scenario", "feature", "target", "seeds", "median_rho"]
        ].round(4)
        doc.add_paragraph(
            "The monitor is not uninformative. Per-seed Spearman correlations show "
            "that fixed-region risk predicts the next-window p95 change (median "
            "rho 0.60 on S3, 0.67 on S5) but not the next-window recall drop. Query "
            "shift alone is not a leading indicator. The monitor is therefore a "
            "useful diagnostic, but its cost is not repaid by a better maintenance "
            "decision than a write counter."
        )
        add_table(doc, predictive_table, list(predictive_table.columns))
    fig = REPORT / "figures" / "S2_p95.png"
    if fig.exists():
        doc.add_picture(str(fig), width=Inches(6.2))
        doc.add_paragraph(
            "Figure. Query-only drift: maintenance is not needed to protect the SLO."
        ).alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("3.4 Why not simply scan more", level=2)
    doc.add_paragraph(
        "In the pilot seed, ScanOnly doubles nprobe. It raises recall by 5--7 "
        "percentage points, but "
        "the evaluation p95 grows by roughly 80--90% because the extra partitions "
        "are scanned on every request. Under a fixed SLO, buying recall above the "
        "target with a large latency penalty is not a competitive use of CPU. "
        "Maintenance and scanning address different failure modes: maintenance "
        "repairs structure and tail latency, scanning buys recall at a persistent "
        "serving cost."
    )

    doc.add_heading("3.5 How strong is the tuned clock?", level=2)
    budget = clock_budget_table()
    text = (
        "Period 2 gives six repair calls in 12 windows, period 4 gives three and "
        "period 8 gives one. On S3 the three-call Clock is not the strongest "
        "matched-cost baseline: six calls improve median p95 at a small increase "
        "in maintenance CPU. On S5 the improvement is monotone but with clear "
        "diminishing returns. On S2 every cadence spends CPU without a quality "
        "gain. The final write gate uses period 2 and a one-window write "
        "threshold, so it matches the six-call Clock under writes and makes zero "
        "calls under query-only drift."
    )
    doc.add_paragraph(text)
    if not budget.empty:
        budget = budget[
            [
                "scenario",
                "period",
                "calls",
                "recall_median",
                "p95_median_ms",
                "maintenance_cpu_median_s",
            ]
        ].round(4)
        add_table(doc, budget, list(budget.columns))

    doc.add_heading("3.6 Cross-dataset boundary", level=2)
    if not glove.empty:
        glove_table = glove[
            ["scenario", "method", "recall_mean", "p95_median_ms", "calls", "overhead_cpu_s"]
        ].round(4)
        add_table(doc, glove_table, list(glove_table.columns))
    doc.add_paragraph(
        "On normalized GloVe-1.2M, the chosen 512-partition/64-probe operating point "
        "does not reach the SIFT recall level. The S3 hotspot shift lowers recall, "
        "and maintenance produces only a small p95 change; S5 shows no clear "
        "maintenance gain. This is a genuine boundary: local split/merge can repair "
        "partition imbalance, but it does not repair a representation or content "
        "shift. The SIFT result must not be generalized to arbitrary embedding drift."
    )

    doc.add_heading("4. Threats to Validity and Honest Limits", level=1)
    doc.add_paragraph(
        "The workloads are controlled reweightings of public SIFT and GloVe data, "
        "not production traces. The live set is at the 0.65--0.77M scale, not "
        "billions. Quake split/merge has nondeterministic structural outcomes in "
        "some matched calls, so p95 differences below about 5% are treated as noise. "
        "The study uses one machine and single-thread serving, and does not evaluate "
        "a hard per-window budget or a full multi-budget frontier. The internal "
        "maintenance policy is size-based because the pinned default cost-model "
        "path fails on this data; the external trigger is still the treatment. Local "
        "region-selective maintenance remains future work."
    )

    doc.add_heading("5. Conclusion", level=1)
    doc.add_paragraph(
        "The answer is not that adaptivity always wins or always loses. Under "
        "query-only movement, maintenance is wasted CPU; under writes that create "
        "partition pressure, a periodic repair is worth its cost and a write gate "
        "captures the gain without a monitor. The fixed-lattice query-aware monitor "
        "is more expensive and no more decisive in these experiments. Adaptive "
        "maintenance therefore has a measurable but narrow value: spend the repair "
        "only when the stream is actually changing the index, and use tail latency, "
        "not recall alone, as the degradation signal."
    )

    doc.add_heading("6. Reproducibility", level=1)
    doc.add_paragraph(
        "The code, configs, raw window records, exact-run summaries, figures and "
        "SHA-256 manifests are included in the evidence archive. The key commands "
        "are: python -m shiftann prepare; python -m shiftann run --config "
        "configs/final-test.yaml; python -m shiftann report --runs results/final-test "
        "--out results/report-final-test; python -m pytest -q. Quake is built from "
        "commit 0651c88c5c71343191ef06ee4ed292cb4a01e1aa with the documented "
        "batch-delete patch. The exact ground truth is recomputed for the current "
        "live set at every checkpoint, never reused from the static SIFT labels."
    )

    doc.add_heading("Appendix A. Held-out seed-level outcomes", level=1)
    doc.add_paragraph(
        "The table reports every held-out seed rather than only the median. "
        "Quake maintenance has a small structural nondeterminism, so differences "
        "below about 5% in p95 are treated as timing noise. The test queries are "
        "disjoint from the validation queries used for nprobe selection."
    )
    seed_cols = [
        "scenario",
        "seed",
        "method",
        "recall_mean",
        "p95_median_ms",
        "calls",
        "maintenance_cpu_s",
        "monitor_cpu_s",
        "overhead_cpu_s",
    ]
    seed_table = seeds[seed_cols].copy().sort_values(["scenario", "seed", "method"])
    add_table(doc, seed_table.round(4), seed_cols)

    doc.add_heading("References", level=1)
    refs = [
        "J. Mohoney et al. Quake: Adaptive Indexing for Vector Search. OSDI 2025.",
        "J. Mohoney et al. Incremental IVF Index Maintenance for Streaming Vector Search. arXiv:2411.00970, 2024.",
        "Y. Xu et al. SPFresh: Incremental In-Place Update for Billion-Scale Vector Search. SOSP 2023.",
        "D. Baranchuk et al. DeDrift: Robust Similarity Search under Content Drift. ICCV 2023.",
        "V. Mageirakos, B. Wu, G. Alonso. Cracking Vector Search Indexes. PVLDB 18(11), 2025.",
        "M. Wang et al. CANDOR-Bench: Benchmarking In-Memory Continuous ANNS under Dynamic Open-World Streams. PACMMOD 4(1), 2026.",
        "K. Shastakova, L. Liang, A. Ailamaki. When Data and Queries Misalign. DEEM 2026.",
        "M. Mandarapu, S. Kunkunuru. When to Repair a Graph ANN Index: A Matched-Budget Negative Result. arXiv:2607.00728v2, 2026.",
        "N. Koudas et al. REWEAVE: Online Learning for Workload-Adaptive HNSW Indexes. arXiv:2611.16060, 2026.",
        "CIPBench. Which Code Changes Need Re-embedding? arXiv:2610.25108, 2026.",
        "S. Jayaram Subramanya et al. DiskANN. NeurIPS 2019.",
        "Q. Chen et al. SPANN. NeurIPS 2021.",
        "J. Leskovec, A. Rajaraman, J. Ullman. Mining of Massive Datasets, 3rd ed., 2020.",
    ]
    for ref in refs:
        paragraph = doc.add_paragraph(ref)
        paragraph.paragraph_format.left_indent = Inches(0.25)
        paragraph.paragraph_format.first_line_indent = Inches(-0.25)
        paragraph.runs[0].font.size = Pt(9)

    docx_path = OUT / "SHIFT-ANN_Final_Report.docx"
    doc.save(docx_path)
    return docx_path


def add_textbox(slide, left, top, width, height, text, size=20, bold=False, color=(30, 40, 55)):
    box = slide.shapes.add_textbox(PInches(left), PInches(top), PInches(width), PInches(height))
    frame = box.text_frame
    frame.word_wrap = True
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.font.size = PPt(size)
    paragraph.font.bold = bold
    paragraph.font.color.rgb = RGBColor(*color)
    return box


def build_pptx(aggregate, seeds, paired):
    prs = Presentation()
    prs.slide_width = PInches(13.333)
    prs.slide_height = PInches(7.5)
    blank = prs.slide_layouts[6]
    teal = (23, 131, 109)
    gold = (194, 138, 57)
    navy = (30, 45, 65)
    muted = (95, 108, 122)

    def base(title, subtitle=None):
        slide = prs.slides.add_slide(blank)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(250, 250, 247)
        add_textbox(slide, 0.7, 0.35, 12, 0.7, title, size=28, bold=True, color=navy)
        if subtitle:
            add_textbox(slide, 0.7, 1.05, 12, 0.4, subtitle, size=13, color=muted)
        return slide

    slide = base(
        "When Is Adaptive Index Maintenance Worth Its Cost?",
        "SHIFT-ANN · Streaming IVF vector search · DS4083",
    )
    add_textbox(
        slide,
        0.7,
        2.0,
        11.8,
        2.4,
        "Full SIFT1M · exact live-set top-10 · three held-out seeds\n"
        "Maintenance is worth it when writes create structural pressure,\n"
        "not when only queries move.",
        size=23,
        bold=True,
        color=teal,
    )
    add_textbox(
        slide,
        0.7,
        5.5,
        11.8,
        0.8,
        "Audit → full-scale pilot → test evaluation → boundary",
        size=15,
        color=muted,
    )

    slide = base("The question, and why the old pilot could not answer it")
    add_textbox(slide, 0.7, 1.6, 5.7, 4.8,
                "Old evidence\n\n"
                "• SIFT50K, 20k→35k live vectors\n"
                "• Recall already ≈0.90\n"
                "• No matched budget protocol\n"
                "• S3 1/3 seeds, S5 0/3\n",
                size=18)
    add_textbox(slide, 6.8, 1.6, 5.7, 4.8,
                "New design\n\n"
                "• SIFT1M, 650k initial, 770k max\n"
                "• Exact live-set top-10 at every window\n"
                "• Same maintenance opportunities\n"
                "• Test queries + seeds 45–47\n",
                size=18, color=teal)

    slide = base("Protocol: fixed primitive, charged monitor, held-out test")
    add_textbox(slide, 0.7, 1.5, 11.8, 4.8,
                "12 windows · 10k updates/window · 1,200 online queries/window\n"
                "S2 query-only shift · S3 aligned hotspot growth · S5 fixed-size churn\n"
                "Frozen · Clock(2) · UpdateGate(10k) · SHIFT-Maint · ScanOnly\n"
                "CPU ledger: maintenance + monitor + probe + extra online scan\n"
                "Quake pinned at 0651c88…, one search thread, 512 partitions",
                size=21)

    slide = base("What actually degrades: tail latency, not recall")
    fig = REPORT / "figures" / "S3_p95.png"
    if fig.exists():
        slide.shapes.add_picture(str(fig), PInches(0.8), PInches(1.5), width=PInches(7.4))
    add_textbox(
        slide, 8.5, 1.7, 4.2, 4.8,
        "Frozen recall stays 0.91–0.93.\n\n"
        "Maximum p95 rises ≈31–50% under S3/S5.\n\n"
        "Recall-only triggers miss the failure.",
        size=20, color=teal,
    )

    slide = base("Clock is a strong baseline")
    fig = REPORT / "figures" / "S5_p95.png"
    if fig.exists():
        slide.shapes.add_picture(str(fig), PInches(0.8), PInches(1.5), width=PInches(7.4))
    add_textbox(
        slide, 8.5, 1.7, 4.2, 4.8,
        "Six calls over 12 windows recover the tail.\n\n"
        "No monitor. No tuning per query.\n\n"
        "Any adaptive scheduler must beat this.",
        size=20, color=gold,
    )

    slide = base("Where adaptivity pays: skip no-op maintenance")
    add_textbox(
        slide, 0.7, 1.5, 11.8, 1.2,
        "Query-only S2: no writes → no maintenance needed",
        size=24, bold=True, color=teal,
    )
    add_textbox(
        slide, 0.9, 2.9, 11.6, 3.8,
        "Clock: 6 calls, ≈1.1 s scheduler CPU, no quality gain\n"
        "UpdateGate / SHIFT-Maint: 0 calls, quality unchanged\n"
        "Region monitor: 0.1–0.3 s extra, no decision advantage\n\n"
        "The write signal already contains the decision.",
        size=21,
    )

    slide = base("A fixed-region monitor does not pay for itself")
    add_textbox(
        slide, 0.7, 1.5, 11.8, 4.8,
        "S3: six calls like Clock; S5: four calls, still no win after monitor\n"
        "Monitor adds 0.14–0.30 s\n"
        "S2: monitor adds cost and still skips maintenance\n"
        "Monitor overhead ≈1–3% of online CPU\n\n"
        "Result: write-gated maintenance is the simpler and stronger policy.",
        size=21, color=navy,
    )

    slide = base("Scanning more is not a free substitute")
    add_textbox(
        slide, 0.7, 1.5, 11.8, 4.8,
        "ScanOnly doubles nprobe.\n"
        "Recall: +5–7 points.\n"
        "p95: +80–90%.\n\n"
        "Under the SLO, the extra recall is above target while the tail penalty "
        "is always paid.",
        size=22, color=gold,
    )

    slide = base("Cross-dataset boundary: GloVe")
    glove_text = (
        "GloVe-1.2M, 512 partitions, nprobe=64\n"
        "• S3 hotspot shift lowers recall\n"
        "• Maintenance gives only a small p95 change\n"
        "• S5 shows no clear gain\n\n"
        "Split/merge repairs partition imbalance; it does not repair a "
        "representation or content shift."
    )
    add_textbox(slide, 0.7, 1.5, 11.8, 4.8, glove_text, size=21)

    slide = base("Conclusion: a narrow, measured answer")
    add_textbox(
        slide, 0.7, 1.5, 11.8, 5.2,
        "Worth its cost\n"
        "• sustained writes / structural growth\n"
        "• tail latency is the degradation signal\n\n"
        "Not worth its cost\n"
        "• query-only drift\n"
        "• recall already above SLO\n"
        "• a monitor that does not change the decision\n\n"
        "Clock is hard to beat; write gating captures most of the available gain.",
        size=21, color=teal,
    )

    path = OUT / "SHIFT-ANN_Final_Talk.pptx"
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
    OUT.mkdir(exist_ok=True)
    aggregate, seeds, paired, glove, rebuild, predict = load_tables()
    docx_path = build_docx(aggregate, seeds, paired, glove, rebuild, predict)
    pptx_path = build_pptx(aggregate, seeds, paired)
    convert_pdf(docx_path)
    convert_pdf(pptx_path)
    print(docx_path)
    print(pptx_path)


if __name__ == "__main__":
    main()

