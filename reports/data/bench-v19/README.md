# Dynamic Batch-Mode Stream Results

Held-out seed 48 dynamic S3/S5 streams, 300 online and 100 evaluation queries
per window.

Key results:

- SIFT S3: per-query base 0.9074 / 56.20 s / 391 QPS; grouped high 0.9959 /
  41.79 s / 571 QPS.
- SIFT S5: 0.9056 / 54.32 s / 416 QPS; grouped high 0.9963 / 41.42 s / 601 QPS.
- GloVe S3: 0.8618 / 235.55 s / 84 QPS; grouped high 0.9537 / 96.48 s / 222 QPS.
- GloVe S5: 0.8640 / 224.97 s / 88 QPS; grouped high 0.9535 / 93.67 s / 233 QPS.

Router maintenance under grouped high changes no recall and costs 0.008-0.022 s.
Batch mode changes the maintenance conclusion. Grouped results have no valid
per-query P95.
