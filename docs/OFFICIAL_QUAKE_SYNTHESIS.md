# Official Quake Synthesis: What the 1M Runs Change

Date: 2026-11-30

This note combines the official compiled-Quake APS and maintenance runs. It is
the strongest evidence in the project because it does not rely on a Python
reimplementation of Quake's controller.

## APS across three benchmarks

| Benchmark | APS 0.99 recall mean/min | Partitions | Best fixed probe | Fixed recall mean/min |
|---|---:|---:|---:|---:|
| SIFT S3 | 0.9911 / 0.987 | 28.7 | 48 | 0.9947 / 0.989 |
| SIFT S5 | 0.9903 / 0.984 | 28.8 | 48 | 0.9942 / 0.989 |
| CANDOR | 0.9876 / 0.980 | 26.6 | 48 | 0.9962 / 0.990 |
| GloVe S3 | 0.8263 / 0.744 | 48.2 | 256 | 0.9860 / 0.980 |
| GloVe S5 | 0.8272 / 0.750 | 48.2 | 256 | 0.9873 / 0.980 |

APS at 0.99 is a tail miss on SIFT/CANDOR and a catastrophic under-scan on
GloVe. It is a 90%-class controller. On SIFT/CANDOR it saves about 27% CPU
against a fixed 48-probe search, but it does not meet the worst-window 99%
target. On GloVe it scans only 48 of 512 partitions and loses 16 pp recall.

## Maintenance across three benchmarks

| Benchmark | Maintenance | Recall change | Total CPU | p95 |
|---|---:|---:|---:|---:|
| SIFT S3 APS 0.99 | 23 splits, 5.17 s | +0.03 pp / -0.07 pp min | +107% | 5.83 -> 6.06 ms |
| SIFT S5 APS 0.99 | 19 splits, 3.61 s | +0.20 pp / +0.10 pp min | +83% | 5.30 -> 5.93 ms |
| SIFT S3 APS 0.90 | 23 splits, 5.17 s | +0.34 pp | +173% | 3.85 -> 4.23 ms |
| SIFT S5 APS 0.90 | 19 splits, 3.61 s | +0.43 pp | +130% | 3.98 -> 4.35 ms |
| CANDOR APS 0.99 | 43 splits, 6.39 s | +0.02 pp / -0.20 pp min | +471% | 4.57 -> 5.19 ms |
| CANDOR fixed 48 | 43 splits, 6.39 s | +0.09 pp / +0.40 pp min | +333% | 5.32 -> 4.61 ms |

The recall benefit is at most 0.43 pp even at the 90% target, and the CPU cost
is 83-471%. On SIFT and GloVe the 99% minimum is not repaired. CANDOR fixed 48
is the one case where the minimum improves (0.990 to 0.994), but it costs 4.3x
total CPU. That is not a justified 99% SLO action.

## What this changes

1. The SHIFT thesis is strengthened, not weakened. At 1M, under a 99% SLO, the
   binding action is the execution layer and probe width, not partition repair.
2. Quake's published maintenance result can still hold at 12M/100M, where
   partition imbalance and leaf sizes are larger. The 1M result is a scale
   boundary, not a contradiction.
3. APS should not be presented as a general 99% controller. It is a
   90%-class soft-average controller; GloVe is outside its validated regime.
4. The fair comparison is a matched-total-CPU one: query CPU plus the
   maintenance CPU that enables it. On that ledger, maintenance loses at 1M.

## Evidence

- APS: `reports/data/bench-v31*/`.
- Maintenance: `reports/data/bench-v32*/`.
- Details: `docs/OFFICIAL_QUAKE_APS.md`,
  `docs/OFFICIAL_QUAKE_MAINTENANCE.md`,
  `docs/WHY_QUAKE_WINS.md`.

## 10M static pilot (2026-11-30)

The 10M static pilot is now run on the HuggingFace SIFT10M dataset
(`Nanvivi/sift10m-modify`, verified SHA-256; `docs/SCALE_10M.md`). Official
Quake, 200 exact-ground-truth queries:

- nlist 1024/64: 0.9965 recall, 39.4 ms p95, 5.60 s query CPU.
- nlist 2048/128: 0.9975, 37.6 ms, 5.55 s.
- nlist 2048 APS 0.99: 0.9965, 33.9 ms, 3.11 s.
- nlist 512/32: 0.9910, 39.5 ms, 5.73 s.

Finer partitions win at 10M, and APS 0.99 is competitive on the static set.
This confirms the scale boundary: the 1M "2048 loses" result does not
generalize. The dynamic growth run (initial 9M, eight windows of 100k hotspot
inserts, nlist 1024) adds the maintenance result: 171 splits and 163.12 s of
maintenance CPU. APS 0.99 total CPU rises from 13.37 to 176.32 s (13.2x) and
recall falls from 0.99625/0.993 to 0.99413/0.991; fixed 64 rises from 22.11 to
182.39 s (8.2x) with no gain. At 10M, maintenance is not a close call.
