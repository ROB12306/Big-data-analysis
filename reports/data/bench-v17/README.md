# Multi-Query Grouped Scan

Same index, same nprobe, same query set, and same neighbors:

- SIFT1M 650K / nprobe 10 / 900 queries: 5.18x CPU speedup, 462 -> 2395 QPS.
- GloVe 850K / nprobe 48 / 900 queries: 6.78x speedup, 92 -> 624 QPS.

SIFT has 0/900 distance mismatches and 5/900 equal-distance ID-set differences;
GloVe has 0 mismatches. This is a batch-throughput result, not a P95 claim.
