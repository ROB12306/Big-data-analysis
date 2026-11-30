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
    run.text = "SIFT10M Dynamic: Maintenance Is 8-28x CPU for No Gain"
    run.font.size = Pt(27)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.5), Inches(11.4), Inches(5.4))
    frame = body.text_frame
    frame.word_wrap = True
    bullets = [
        "Initial 9M, 8 x 100k hotspot inserts, nlist 1024, official Quake",
        "Maintenance: 171 splits, nlist 1024 -> 1195, 163.12 s CPU",
        "APS 0.99 total CPU: 13.37 -> 176.32 s (13.2x)",
        "APS 0.99 recall: 0.99625/0.993 -> 0.99413/0.991 (worse)",
        "Fixed 64: 22.11 -> 182.39 s (8.2x), no mean gain",
        "APS 0.90: 6.00 -> 168.83 s (28x), no recall gain",
        "p95 gain only 2 ms for APS 0.99",
        "At 10M, maintenance is not a close call",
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
