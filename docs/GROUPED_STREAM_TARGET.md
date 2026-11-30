# Minimum Grouped nprobe for a 0.99 Recall Target

Date: 2026-11-30

The batch study used fixed high nprobe. This sweep asks for the smallest grouped
nprobe that keeps the worst-window exact Recall@10 at or above 0.99.

## Results

| Dataset | Scenario | nprobe | Recall mean | Recall min | Search CPU s | QPS |
|---|---|---:|---:|---:|---:|---:|
| SIFT | S3 | 48 | 0.9959 | 0.993 | 36.43 | 568 |
| SIFT | S5 | 48 | 0.9963 | 0.992 | 34.72 | 594 |
| GloVe | S3 | 256 | 0.9911 | 0.982 | 166.60 | 119 |
| GloVe | S5 | 256 | 0.9909 | 0.983 | 159.87 | 124 |
| CANDOR | CANDOR | 48 | 0.9957 | 0.993 | 24.12 | 724 |

GloVe intermediate points:

| nprobe | S3 recall | S5 recall |
|---:|---:|---:|
| 64 | 0.8885 | 0.8897 |
| 96 | 0.9253 | 0.9270 |
| 128 | 0.9537 | 0.9535 |
| 160 | 0.9705 | 0.9703 |
| 192 | 0.9820 | 0.9818 |
| 256 | 0.9911 | 0.9909 |

## Reading

- The fixed `GQ-high` GloVe setting (nprobe=128) improves recall substantially
  but does not meet a 0.99 target.
- The 0.99 target needs nprobe=256 on GloVe, yet its search CPU is still far
  below the per-query base: 166.6 s versus 664.3 s in the same sweep.
- SIFT and CANDOR need nprobe=48 for the 0.99 target.
- The correct batch baseline should be stated with its target: GQ-high is a
  stronger fixed baseline, while GQ-target-99 is the minimum-probe solution.

## Complete minimum-nprobe map

S1/S2 were swept separately:

| Dataset | Scenario | nprobe | Recall mean/min | Search CPU s |
|---|---|---:|---:|---:|
| SIFT | S1 | 40 | 0.9961 / 0.994 | 33.69 |
| SIFT | S2 | 40 | 0.9939 / 0.991 | 29.65 |
| SIFT | S3/S5 | 48 | 0.9959/0.9963 | 36.43/34.72 |
| GloVe | S1 | 192 | 0.9921 / 0.990 | 133.01 |
| GloVe | S2 | 256 | 0.9943 / 0.992 | 156.88 |
| GloVe | S3/S5 | 256 | 0.9911/0.9909 | 166.60/159.87 |
| CANDOR | CANDOR | 48 | 0.9957 / 0.993 | 24.12 |

The minimum probe is workload-dependent. SIFT S1/S2 can use 40; S3/S5 need 48.
GloVe S1 can use 192; S2/S3/S5 need 256.

This is a held-out seed 48 sweep.

## Can maintenance replace missing probes?

No. We compared grouped low-nprobe with and without Router maintenance:

| Dataset | Scenario | GQ-low | GQ-low + Router |
|---|---|---:|---:|
| SIFT | S3 | 0.9878 / 32.98 s | 0.9878 / 32.88 s |
| SIFT | S5 | 0.9876 / 33.01 s | 0.9876 / 33.01 s |
| GloVe | S3 | 0.9537 / 96.96 s | 0.9537 / 97.06 s |
| GloVe | S5 | 0.9535 / 94.63 s | 0.9535 / 94.82 s |

The maintenance actions trigger but cost only 0.008-0.023 s and produce no
recall change. In batch mode, the dominant action is probing enough partitions,
not repairing the index.
