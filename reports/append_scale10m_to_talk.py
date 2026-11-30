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
    run.text = "SIFT10M: Finer Partitions Win; APS Static Works"
    run.font.size = Pt(27)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.5), Inches(11.4), Inches(5.4))
    frame = body.text_frame
    frame.word_wrap = True
    bullets = [
        "HuggingFace SIFT10M, 10M x 128, 200 exact queries, official Quake",
        "nlist 512/32: 0.9910, 39.5 ms, 5.73 s",
        "nlist 1024/64: 0.9965, 39.4 ms, 5.60 s",
        "nlist 2048/128: 0.9975, 37.6 ms, 5.55 s",
        "nlist 2048 APS 0.99: 0.9965, 33.9 ms, 3.11 s",
        "nlist 512 APS 0.99: 0.9970, 38.0 ms, 4.07 s",
        "10M flips the 1M result: 2048 no longer loses",
        "Caveat: static, no drift or maintenance; 1M dynamic is the maintenance evidence",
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
