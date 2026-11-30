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
    run.text = "Official Quake Maintenance at 1M: Not Worth the CPU"
    run.font.size = Pt(27)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.5), Inches(11.4), Inches(5.4))
    frame = body.text_frame
    frame.word_wrap = True
    bullets = [
        "S3: 23 splits, nlist 512 -> 535, 5.17 s maintenance CPU",
        "S3 APS 0.99: +0.03 pp mean, -0.07 pp min; total CPU +107%",
        "S5: 19 splits, 3.61 s; +0.20 pp mean / +0.10 pp min, min still 0.985",
        "S5 total CPU +83%; p95 5.30 -> 5.93 ms",
        "Even at 0.90: S3 total CPU +173%, +0.34 pp; S5 +130%, +0.43 pp",
        "Seed 45: S3 +0.20/-0.20 pp at +225% CPU; S5 -0.02/-0.60 pp at +144%",
        "Seed 46: S3 +0.03/+0.20 pp at +214%; S5 -0.23/-0.20 pp at +171%; CANDOR +0.09/-0.20 at +414%",
        "CANDOR: seed48 min 0.990 -> 0.994, seed45 0.994 -> 0.994; +333-343% CPU",
        "GloVe: 48/38 splits; APS min still 0.752-0.754; fixed 256 worse; CPU 1.3-4.2x",
        "Fixed 48: +0.05 pp mean, no min gain, +75% total CPU",
        "99% tail is a scan-width problem, not a repair problem at 1M",
        "Quake's 12M regime has larger imbalance; this is the scale boundary",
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
