from __future__ import annotations

import subprocess
from pathlib import Path

from pptx import Presentation


ROOT = Path(__file__).resolve().parents[1]
TALK = ROOT / "reports" / "SHIFT-ANN_Final_Talk.pptx"


def main():
    prs = Presentation(TALK)
    bullets = [
        "Seed 48: SIFT 1024/64 and CANDOR 512/48 looked best",
        "Seeds 45-47: SIFT 1024/64 falls to 0.989; CANDOR 512/48 to 0.986",
        "Charge update+search: only SIFT S3 keeps a win (1024/80, -11.6% total CPU)",
        "SIFT S5 512/48; CANDOR 512/64 (1024/80 +6.7% total); GloVe 512/384",
        "nlist 1024 doubles CANDOR insert assignment: 41.96 -> 52.25 s",
        "Quake's hierarchy pays at 12M-100M; at 1M flat 1024 is enough",
    ]
    for slide in prs.slides:
        texts = [
            shape for shape in slide.shapes if shape.has_text_frame
        ]
        if not any("Granularity" in shape.text_frame.text for shape in texts):
            continue
        body = texts[-1]
        for paragraph, text in zip(body.text_frame.paragraphs, bullets):
            if paragraph.runs:
                paragraph.runs[0].text = f"• {text}"
                for run in paragraph.runs[1:]:
                    run.text = ""
        prs.save(TALK)
        break
    else:
        raise RuntimeError("granularity slide not found")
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
