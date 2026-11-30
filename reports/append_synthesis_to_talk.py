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
    run.text = "What the Official Quake Runs Change"
    run.font.size = Pt(27)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.5), Inches(11.4), Inches(5.4))
    frame = body.text_frame
    frame.word_wrap = True
    bullets = [
        "APS is a 90%-class controller, not a 99% guard",
        "SIFT/CANDOR APS 0.99: 0.991/0.987 and 0.988/0.980; fixed 48 meets",
        "GloVe APS 0.99: 0.826/0.744; fixed 256: 0.986/0.980",
        "Maintenance: 83-471% total CPU for at most +0.43 pp recall",
        "SIFT/GloVe 99% minimum is not repaired",
        "CANDOR fixed 48 tail 0.990 -> 0.994, but 4.3x total CPU",
        "At 1M and 99% SLO: execution + probe width beat maintenance",
        "Quake's 12M/100M regime is the scale boundary",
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
