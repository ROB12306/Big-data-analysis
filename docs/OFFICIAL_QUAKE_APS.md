# Official Quake APS at 90%, 95% and 99% Targets

Date: 2026-11-30

This is a controlled check of Quake's own Adaptive Partition Scanning on the
same SIFT stream used by SHIFT-ANN. It is not a reimplementation: it calls the
compiled official Quake library from `third_party/quake`.

## Protocol

- SIFT1M, S3 growth, seed 48; 12 windows; 100 evaluation queries per window
  with the exact live-set Top-10 truth cache.
- Official Quake, nlist 512, 4 threads, frozen index (no maintenance call).
- Fixed nprobe in {8, 10, 12, 16, 24, 32, 48, 64}.
- APS initial nprobe 8, recall targets 0.90, 0.95, 0.99.
- Search is issued one query at a time through the Python binding, so the
  absolute latency includes Python/Torch dispatch. Compare rows within this
  run, not against a native C++ benchmark.

## Results

| Method | nprobe | Recall mean | Recall min | Partitions scanned | p95 ms | CPU s |
|---|---:|---:|---:|---:|---:|---:|
| APS 0.90 | 8 | 0.9318 | 0.921 | 12.49 | 3.85 | 3.03 |
| APS 0.95 | 8 | 0.9634 | 0.956 | 17.35 | 5.12 | 3.75 |
| APS 0.99 | 8 | 0.9911 | 0.987 | 28.68 | 5.83 | 4.70 |
| Fixed | 8 | 0.8445 | 0.818 | 8.00 | 2.38 | 2.33 |
| Fixed | 10 | 0.8859 | 0.865 | 10.00 | 2.73 | 2.72 |
| Fixed | 12 | 0.9115 | 0.896 | 12.00 | 2.84 | 2.87 |
| Fixed | 16 | 0.9416 | 0.930 | 16.00 | 3.34 | 3.30 |
| Fixed | 24 | 0.9756 | 0.960 | 24.00 | 4.08 | 4.12 |
| Fixed | 32 | 0.9866 | 0.975 | 32.00 | 4.74 | 4.90 |
| Fixed | 48 | 0.9947 | 0.989 | 48.00 | 5.93 | 6.40 |
| Fixed | 64 | 0.9983 | 0.992 | 64.00 | 7.88 | 8.06 |

## Reading

1. **APS at 0.90 is conservative, not exact.** It spends 12.5 partitions to
   reach 0.9318 mean, while fixed 12 only reaches 0.9115. The geometric model
   over-shoots the requested 90% target on this drifted stream.
2. **APS at 0.99 is not a worst-window guarantee.** It reaches 0.9911 mean but
   the minimum window is 0.9867. A strict 99% SLO still fails in some windows.
3. **APS trades tail recall for CPU.** Against fixed 48, APS 0.99 uses 27%
   less CPU (4.70 vs 6.40 s), has slightly lower p95 (5.83 vs 5.93 ms), but
   loses 0.36 pp mean and 0.23 pp minimum recall.
4. **The official system confirms the mechanism boundary.** APS is a
   90%-class controller. At 99%, target-aware probe width or a conservative
   fixed width is needed. This is the same direction as the Python transfer in
   `docs/WHY_QUAKE_WINS.md`, but now measured on Quake's own code.

## S5 replication

The same experiment on the churn stream (`bench-v31-s5`) gives the same
ranking:

| Method | S3 recall mean/min | S5 recall mean/min | S3/S5 partitions | S3/S5 p95 ms |
|---|---:|---:|---:|---:|
| APS 0.90 | 0.9318 / 0.921 | 0.9289 / 0.919 | 12.49 / 12.52 | 3.85 / 3.98 |
| APS 0.95 | 0.9634 / 0.956 | 0.9618 / 0.950 | 17.35 / 17.40 | 5.12 / 5.13 |
| APS 0.99 | 0.9911 / 0.987 | 0.9903 / 0.984 | 28.68 / 28.79 | 5.83 / 5.30 |
| Fixed 48 | 0.9947 / 0.989 | 0.9942 / 0.989 | 48.00 / 48.00 | 5.93 / 5.51 |
| Fixed 64 | 0.9983 / 0.992 | 0.9979 / 0.991 | 64.00 / 64.00 | 7.88 / 6.06 |

S5 does not change the conclusion: APS 0.99 still dips below 0.99 in the worst
window, and fixed 48 has a higher minimum at higher CPU. The controller's
behavior is stable across growth and churn in this 1M regime.

## GloVe: the geometric model breaks down

The same official Quake index on GloVe S3 (50 evaluation queries per window,
nlist 512) gives a much larger failure:

| Method | Recall mean | Recall min | Partitions scanned | p95 ms | CPU s |
|---|---:|---:|---:|---:|---:|
| APS 0.90 | 0.7973 | 0.700 | 36.34 | 3.98 | 2.11 |
| APS 0.95 | 0.8152 | 0.732 | 42.31 | 4.34 | 2.24 |
| APS 0.99 | 0.8263 | 0.744 | 48.17 | 4.95 | 2.45 |
| Fixed 32 | 0.7613 | 0.656 | 32.00 | 4.74 | 2.20 |
| Fixed 64 | 0.8515 | 0.776 | 64.00 | 6.24 | 3.13 |
| Fixed 128 | 0.9427 | 0.906 | 128.00 | 11.54 | 5.80 |
| Fixed 256 | 0.9860 | 0.980 | 256.00 | 20.62 | 11.18 |

APS at 0.99 scans only 48 partitions and reaches 0.826, a 16.4 pp shortfall.
Fixed 256 reaches 0.986 but needs 256 partitions. The geometric estimator is
not merely miscalibrated by a few points; it under-scans by roughly 5x on
high-dimensional GloVe. The uniform-mass-within-cells assumption is much worse
in GloVe than in SIFT.

GloVe S5 replicates: APS 0.99 scans 48.2 partitions and reaches 0.827 mean /
0.750 minimum; fixed 256 reaches 0.987 / 0.980 at 256 partitions. The failure
is a property of the high-dimensional estimator, not of the S3 growth shape.

## CANDOR-compatible protocol

CANDOR (50K initial, then 900K sequential inserts, 50 evaluation queries per
window) is SIFT-like:

| Method | Recall mean/min | Partitions | p95 ms | CPU s |
|---|---:|---:|---:|---:|
| APS 0.90 | 0.9113 / 0.900 | 11.55 | 3.25 | 0.917 |
| APS 0.99 | 0.9876 / 0.980 | 26.57 | 4.57 | 1.378 |
| Fixed 32 | 0.9840 / 0.978 | 32.00 | 4.24 | 1.429 |
| Fixed 48 | 0.9962 / 0.990 | 48.00 | 5.32 | 1.892 |
| Fixed 64 | 0.9989 / 0.996 | 64.00 | 6.24 | 2.304 |

APS 0.99 again misses the worst window (0.980) while fixed 48 meets it
(0.990). APS saves 27% CPU against fixed 48 but does not replace the probe
width. SIFT/CANDOR are tail misses; GloVe is a catastrophic under-scan.

This is the strongest evidence that APS is not a general 99% controller. Quake's
paper validates APS mainly on SIFT1M and its 12M system workload; GloVe is
outside that validated regime. For GloVe, a target-aware fixed probe width is
the safe action.

## Limits

- One dataset/scenario/seed. The result is a mechanism check, not a new
  multi-workload benchmark.
- Latency includes the Python binding. It should not be compared with Quake's
  native C++ latency in the paper.
- The index is frozen; Quake's maintenance is not exercised in this run.

## Evidence

- `reports/data/bench-v31/official_quake_windows.csv`
- `reports/data/bench-v31/official_quake_summary.csv`
- Code: `shiftann/benchmarks/official_quake_aps.py`,
  `shiftann/backend.py` (optional `recall_target` argument).
