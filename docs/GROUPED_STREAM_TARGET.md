# Minimum Grouped nprobe for a 0.99 Recall Target: Mean vs Worst Window

Date: 2026-11-30

The batch study used fixed high nprobe. This sweep asks for the smallest grouped
nprobe that reaches a 0.99 exact Recall@10 target. Mean and worst-window are
different criteria and must not be mixed.

## Mean target

| Dataset | Scenario | nprobe | Recall mean | Recall min | Search CPU s | QPS |
|---|---|---:|---:|---:|---:|---:|
| SIFT | S3 | 48 | 0.9959 | 0.993 | 36.43 | 568 |
| SIFT | S5 | 48 | 0.9963 | 0.992 | 34.72 | 594 |
| GloVe | S3 | 256 | 0.9911 | 0.982 | 166.60 | 119 |
| GloVe | S5 | 256 | 0.9909 | 0.983 | 159.87 | 124 |
| CANDOR | CANDOR | 48 | 0.9957 | 0.993 | 24.12 | 724 |

## Worst-window target

| Dataset | Scenario | nprobe | Recall mean | Recall min | Search CPU s |
|---|---|---:|---:|---:|---:|
| SIFT | S3 | 48 | 0.9959 | 0.993 | 36.43 |
| SIFT | S5 | 48 | 0.9963 | 0.992 | 34.72 |
| GloVe | S3 | 384 | 0.9995 | 0.998 | 242.08 |
| GloVe | S5 | 384 | 0.9993 | 0.998 | 230.36 |
| CANDOR | CANDOR | 48 | 0.9957 | 0.993 | 24.12 |

The original `bench-v24` README described GloVe nprobe 256 as a worst-window
0.99 solution. That was wrong: its minimum window is 0.982 on S3 and 0.983 on
S5 after drift begins. It is a mean-0.99 solution. The worst-window target needs
nprobe 384. The corrected definition is used in `bench-v27` and in the final
deployment table.

GloVe intermediate points:

| nprobe | S3 recall | S5 recall |
|---:|---:|---:|
| 64 | 0.8885 | 0.8897 |
| 96 | 0.9253 | 0.9270 |
| 128 | 0.9537 | 0.9535 |
| 160 | 0.9705 | 0.9703 |
| 192 | 0.9820 | 0.9818 |
| 256 | 0.9911 | 0.9909 |
| 384 | 0.9995 | 0.9993 |

## Reading

- The fixed `GQ-high` GloVe setting (nprobe=128) improves recall substantially
  but does not meet a 0.99 target.
- A mean-0.99 target needs nprobe=256 on GloVe; a worst-window-0.99 target
  needs 384. Even 384 uses 242.1 s versus 664.3 s for the per-query base in
  the same sweep.
- SIFT and CANDOR need nprobe=48 for the 0.99 target.
- The correct batch baseline should be stated with its target: GQ-high is a
  stronger fixed baseline, while GQ-mean99 and GQ-worst99 are different
  minimum-probe solutions.

## Complete minimum-nprobe map

S1/S2 were swept separately:

| Dataset | Scenario | nprobe | Recall mean/min | Search CPU s |
|---|---|---:|---:|---:|
| SIFT | S1 | 40 | 0.9961 / 0.994 | 33.69 |
| SIFT | S2 | 40 | 0.9939 / 0.991 | 29.65 |
| SIFT | S3/S5 | 48 | 0.9959/0.9963 | 36.43/34.72 |
| GloVe | S1 | 192 | 0.9921 / 0.990 | 133.01 |
| GloVe | S2 | 256 | 0.9943 / 0.992 | 156.88 |
| GloVe | S3/S5 | 256 mean / 384 worst | 0.9911/0.9909 mean; 0.9995/0.9993 worst | 166.60/159.87 mean; 242.08/230.36 worst |
| CANDOR | CANDOR | 48 | 0.9957 / 0.993 | 24.12 |

The minimum probe is workload-dependent. SIFT S1/S2 can use 40; S3/S5 need 48.
GloVe S1 can use 192; S2 needs 256 to reach worst-window 0.99; S3/S5 need 256
for the mean target and 384 for the worst-window target.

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
