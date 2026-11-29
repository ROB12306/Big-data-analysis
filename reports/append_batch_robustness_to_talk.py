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
    run.text = "Batch Result Replicates Across Seeds and CANDOR"
    run.font.size = Pt(27)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.55), Inches(11.4), Inches(5.3))
    frame = body.text_frame
    frame.word_wrap = True
    bullets = [
        "SIFT S3 seed 45-47: 0.9006 -> 0.9968; 179.8 -> 128.6 s",
        "SIFT S5 seed 45-47: 0.8987 -> 0.9969; 166.9 -> 126.5 s",
        "GloVe S3: 0.8610 -> 0.9529; 681 -> 286 s",
        "GloVe S5: 0.8601 -> 0.9528; 687 -> 283 s",
        "CANDOR: 0.9572 -> 0.9957; 65.4 -> 45.0 s",
        "Direction is consistent: execution + wider probing dominates maintenance",
    ]
    for index, text in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = f"• {text}"
        run.font.size = Pt(18)
        run.font.color.rgb = INK
        paragraph.space_after = Pt(7)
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
