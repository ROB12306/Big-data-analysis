# Multi-Seed Batch-Mode Validation

Seeds 45-47, SIFT1M and GloVe S3/S5:

- SIFT S3: 0.9006 / 179.76 s / 363 QPS -> 0.9968 / 128.65 s / 558 QPS.
- SIFT S5: 0.8987 / 166.91 s / 404 QPS -> 0.9969 / 126.55 s / 592 QPS.
- GloVe S3: 0.8610 / 681.01 s / 87 QPS -> 0.9529 / 285.95 s / 225 QPS.
- GloVe S5: 0.8601 / 687.21 s / 87 QPS -> 0.9528 / 282.64 s / 232 QPS.

PQ-base is per-query scan; GQ-high is grouped high-nprobe.
