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
    run.text = "Robust Batch: SIFT Wins, CANDOR Does Not"
    run.font.size = Pt(27)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.5), Inches(11.4), Inches(5.4))
    frame = body.text_frame
    frame.word_wrap = True
    bullets = [
        "SIFT S3 total CPU: 36.25 s vs 41.38 s (-12.4%), 733 vs 595 QPS",
        "SIFT S5: 36.32 s vs 40.68 s (-10.7%), 777 vs 637 QPS",
        "CANDOR: 47.90 s vs 44.50 s (+7.6%); search saves, insert assignment loses",
        "GloVe 512/384: 180.46/170.81 s total vs 239.00/228.65 s per-query",
        "Maintenance: 5-7 repairs, 0.012-0.040 s, no recall change",
        "The deployment decision must use the total CPU ledger",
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
