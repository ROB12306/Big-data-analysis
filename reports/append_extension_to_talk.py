from __future__ import annotations

import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
TALK = ROOT / "reports" / "SHIFT-ANN_Final_Talk.pptx"
TEAL = RGBColor(0x17, 0x83, 0x6D)
INK = RGBColor(0x22, 0x2A, 0x35)


def add_slide(prs, title, bullets):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(0.7), Inches(0.4), Inches(11.9), Inches(1.0))
    paragraph = box.text_frame.paragraphs[0]
    run = paragraph.add_run()
    run.text = title
    run.font.size = Pt(28)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(
        Inches(0.85), Inches(1.6), Inches(11.3), Inches(5.2)
    )
    frame = body.text_frame
    frame.word_wrap = True
    for index, text in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = f"• {text}"
        run.font.size = Pt(19)
        run.font.color.rgb = INK
        paragraph.space_after = Pt(9)
    return slide


def main():
    prs = Presentation(TALK)
    add_slide(
        prs,
        "2026-11-30 Correction",
        [
            "S5 stream inserts first, then deletes; the old runner deleted first and Quake ignored same-window IDs",
            "Old S5 absolute numbers are superseded by results/bench-v3/",
            "New evidence: SIFT1M, GloVe-1.2M and CANDOR-compatible SIFT stream",
            "Paper-reproduced baselines: DeDrift-Split, SPFresh/LIRE, Ada-IVF, Quake-Cost",
        ],
    )
    add_slide(
        prs,
        "Boundary Result",
        [
            "SIFT S5: SHIFT-Budget 0.9057 recall / 3.90 ms / 101.5 s versus Frozen 0.9008 / 4.16 ms / 102.2 s",
            "GloVe S5: SHIFT-Budget 0.8714 / 14.37 ms / 372.5 s versus Frozen 0.8634 / 16.13 ms / 411.0 s",
            "CANDOR diffuse writes: SHIFT matches Frozen with zero calls; scan-only recovers recall but costs +64.6% CPU",
            "Repair pays only when writes are concentrated and live-set growth is modest",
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
