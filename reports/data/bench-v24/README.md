# Grouped Stream nprobe Sweep

Held-out seed 48 dynamic streams. Target: minimum grouped nprobe that keeps
the worst-window Recall@10 >= 0.99.

| Dataset | Scenario | Selected nprobe | Recall mean/min | Search CPU s |
|---|---|---:|---:|---:|
| SIFT | S3 | 48 | 0.9959 / 0.993 | 36.43 |
| SIFT | S5 | 48 | 0.9963 / 0.992 | 34.72 |
| GloVe | S3 | 256 | 0.9911 / 0.982 | 166.60 |
| GloVe | S5 | 256 | 0.9909 / 0.983 | 159.87 |
| CANDOR | CANDOR | 48 | 0.9957 / 0.993 | 24.12 |

GloVe nprobe 128 gives only 0.9537 and nprobe 160 gives 0.9705. The earlier
`GQ-high` GloVe row is a stronger baseline, not a 0.99-target solution.

## Correction (2026-11-30)

The GloVe row above is a mean-0.99 solution, not a worst-window-0.99 solution:
nprobe 256 dips to 0.982 (S3) and 0.983 (S5) after drift begins. The smallest
GloVe nprobe that keeps every window at or above 0.99 is 384, with recall
0.9995/0.9993 and search CPU 242.1/230.4 s in the same protocol. SIFT and
CANDOR are unchanged because their minima are already above 0.99. See
`bench-v27-full` and `docs/GROUPED_STREAM_TARGET.md`.
