# Grouped Scan Frontier

300 test queries, exact Recall@10 against the initial live set.

SIFT1M:

- per-query nprobe 10: 0.9107 recall / 2.587 s CPU / 464 QPS.
- grouped nprobe 48: 0.9980 recall / 2.000 s CPU / 600 QPS.

GloVe:

- per-query nprobe 48: 0.9303 / 13.158 s / 91 QPS.
- grouped nprobe 128: 0.9763 / 5.083 s / 236 QPS.

This is a batch throughput/quality frontier, not a per-query P95 result.
