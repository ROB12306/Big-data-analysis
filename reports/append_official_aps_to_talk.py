from __future__ import annotations

import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
TALK = ROOT / "reports" / "SHIFT-ANN_Final_Talk.pptx"
INK = RGBColor(0x22, 0x2A, 0x35)


def main():
    prs = Presentation(TALK)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(0.7), Inches(0.4), Inches(11.9), Inches(1.0))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = "Official Quake APS: 90% Class, Not a 99% Guard"
    run.font.size = Pt(27)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.5), Inches(11.4), Inches(5.4))
    frame = body.text_frame
    frame.word_wrap = True
    bullets = [
        "SIFT S3, 12 windows, 100 eval queries, official compiled Quake",
        "APS 0.90: recall 0.9318, 12.5 partitions, p95 3.85 ms",
        "APS 0.95: 0.9634, 17.4 partitions, p95 5.12 ms",
        "APS 0.99: 0.9911 mean / 0.9867 min, 28.7 partitions, p95 5.83 ms",
        "Fixed 48: 0.9947 / 0.989, 48 partitions, p95 5.93 ms, 6.40 s CPU",
        "APS 0.99 saves 27% CPU but is not a worst-window 99% guarantee",
        "S5 replicates: APS 0.99 0.9903/0.984 vs fixed 48 0.9942/0.989",
        "GloVe S3/S5 APS 0.99: 0.826-0.827 / 0.744-0.750 at 48 partitions; fixed 256: 0.986-0.987 / 0.980",
        "High-dimensional GloVe breaks the geometric model by ~5x",
        "CANDOR: APS 0.99 0.9876/0.980 vs fixed 48 0.9962/0.990",
        "Strict 99% SLO: use target-aware or conservative fixed probe width",
    ]
    for index, text in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = f"• {text}"
        run.font.size = Pt(18)
        run.font.color.rgb = INK
        paragraph.space_after = Pt(6)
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
