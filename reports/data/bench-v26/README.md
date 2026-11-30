# Can Maintenance Replace Probes in Batch Mode?

Held-out seed 48, grouped low-nprobe with and without Router maintenance:

| Dataset | Scenario | GQ-low | GQ-low + Router |
|---|---|---:|---:|
| SIFT | S3 | 0.9878 / 32.98 s | 0.9878 / 32.88 s |
| SIFT | S5 | 0.9876 / 33.01 s | 0.9876 / 33.01 s |
| GloVe | S3 | 0.9537 / 96.96 s | 0.9537 / 97.06 s |
| GloVe | S5 | 0.9535 / 94.63 s | 0.9535 / 94.82 s |

Maintenance actions trigger but do not change recall. They cannot replace the
missing probe budget. To reach 0.99, use the target-aware nprobe map.
