# S1/S2 Batch Validation

Seeds 45-47, SIFT1M and GloVe:

- SIFT S1: 0.9236 / 159.62 s / 408 QPS -> 0.9974 / 132.17 s / 554 QPS.
- SIFT S2: 0.8966 / 136.16 s / 423 QPS -> 0.9952 / 104.70 s / 596 QPS.
- GloVe S1: 0.9307 / 715.04 s / 83 QPS -> 0.9791 / 295.01 s / 218 QPS.
- GloVe S2: 0.9111 / 651.81 s / 88 QPS -> 0.9715 / 262.09 s / 231 QPS.

PQ-base is per-query scan; GQ-high is grouped high-nprobe.
