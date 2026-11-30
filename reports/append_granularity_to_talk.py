from __future__ import annotations

import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
TALK = ROOT / "reports" / "SHIFT-ANN_Final_Talk.pptx"
INK = RGBColor(0x22, 0x2A, 0x35)


def bullet_slide(prs, title, bullets):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(0.7), Inches(0.4), Inches(11.9), Inches(1.0))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = title
    run.font.size = Pt(27)
    run.font.bold = True
    run.font.color.rgb = INK
    body = slide.shapes.add_textbox(Inches(0.85), Inches(1.5), Inches(11.4), Inches(5.4))
    frame = body.text_frame
    frame.word_wrap = True
    for index, text in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = f"• {text}"
        run.font.size = Pt(18)
        run.font.color.rgb = INK
        paragraph.space_after = Pt(7)


def main():
    prs = Presentation(TALK)
    bullet_slide(
        prs,
        "Fix the Execution Bottleneck Before Tuning the Index",
        [
            "Per-list top-k merge was 80% of scan time on a 2048-list CANDOR index",
            "Vectorised merge: recall unchanged; search CPU -16% to -29%",
            "SIFT 1024/64: 34.30 -> 26.08 s; CANDOR 2048/96: 29.55 -> 22.81 s",
            "GloVe 512/384: 242.08 -> 174.06 s",
            "Saved CPU is the budget for wider probing or maintenance",
        ],
    )
    bullet_slide(
        prs,
        "Granularity: Multi-Seed Beats Seed-48 Tuning",
        [
            "Seed 48: SIFT 1024/64 and CANDOR 512/48 looked best",
            "Seeds 45-47: SIFT 1024/64 falls to 0.989; CANDOR 512/48 to 0.986",
            "Robust: SIFT S3 1024/80, CANDOR 1024/80, GloVe 512/384",
            "SIFT S3: -15.0% CPU, +21% QPS vs 512/64; CANDOR: -9.4% CPU",
            "SIFT S5 stays at 512/48; 1024/80 is a 1.3% tie",
            "Quake's hierarchy pays at 12M-100M; at 1M flat 1024 is enough",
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
