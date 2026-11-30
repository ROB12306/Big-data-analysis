# S1/S2 Target-0.99 nprobe Sweep

Held-out seed 48. Minimum grouped nprobe for worst-window Recall@10 >= 0.99.

| Dataset | Scenario | nprobe | Recall mean/min | Search CPU s |
|---|---|---:|---:|---:|
| SIFT | S1 | 40 | 0.9961 / 0.994 | 33.69 |
| SIFT | S2 | 40 | 0.9939 / 0.991 | 29.65 |
| GloVe | S1 | 192 | 0.9921 / 0.990 | 133.01 |
| GloVe | S2 | 256 | 0.9943 / 0.992 | 156.88 |

Together with the S3/S5 sweep: SIFT needs 48 for S3/S5; GloVe needs 256 for
S2/S3/S5; CANDOR needs 48.
