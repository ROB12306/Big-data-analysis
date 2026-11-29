from __future__ import annotations

import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
TALK = ROOT / "reports" / "SHIFT-ANN_Final_Talk.pptx"
INK = RGBColor(0x22, 0x2A, 0x35)


def add_slide(prs, title, bullets):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(0.7), Inches(0.4), Inches(11.9), Inches(1.0))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = title
    run.font.size = Pt(28)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.55), Inches(11.4), Inches(5.3))
    frame = body.text_frame
    frame.word_wrap = True
    for index, text in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = f"• {text}"
        run.font.size = Pt(19)
        run.font.color.rgb = INK
        paragraph.space_after = Pt(8)


def main():
    prs = Presentation(TALK)
    add_slide(
        prs,
        "Batch Serving Changes the Answer",
        [
            "Group queries by partition; scan each list once per batch",
            "SIFT S3: 0.9074 / 56.20 s / 391 QPS -> 0.9959 / 41.79 s / 571 QPS",
            "GloVe S3: 0.8618 / 235.55 s / 84 QPS -> 0.9537 / 96.48 s / 222 QPS",
            "Grouped high beats per-query base on recall, CPU and QPS simultaneously",
        ],
    )
    add_slide(
        prs,
        "Deployment-Conditional Conclusion",
        [
            "Per-query strict P95: maintenance and scan control matter",
            "Batch throughput: execution and scan width dominate maintenance",
            "Maintenance under grouped-high costs <0.022 s and changes no recall",
            "Final claim must state the deployment mode, not assume one",
        ],
    )
    prs.save(TALK)
    subprocess.run(
        [
            "libreoffice",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(TALK.parent),
            str(TALK),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    print(TALK)


if __name__ == "__main__":
    main()
