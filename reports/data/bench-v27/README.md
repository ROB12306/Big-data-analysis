# Partition Granularity and Vectorised Grouped Merge

Date: 2026-11-30

This round asks two questions:

1. Is the grouped-scan merge a real bottleneck?
2. Does finer flat IVF partitioning reduce the candidate fraction needed for a
   0.99 worst-window Recall@10 target at 0.65M-1.2M vectors?

## Protocol

- Held-out seed 48, SIFT1M/GloVe-1.2M S3/S5 and the CANDOR-compatible SIFT
  stream; the same events, truth cache and 100 evaluation queries per window as
  `bench-v19`.
- Frozen index, grouped scan, no maintenance. Search CPU covers 300 online and
  100 evaluation queries per window.
- `nlist` in {512, 1024, 2048}; nprobe swept until every window reaches the
  target. The selected row is the cheapest configuration whose minimum window
  recall is at least the target.
- The full sweep (`bench-v27-full`) uses the original row-wise top-k merge.
  The Pareto points (`bench-v27-optimized`) use the vectorised merge and are
  the only rows used for the selection table.

## Vectorised merge

The original `query_grouped` merged the running top-k one query at a time for
every list-query pair. Profiling a 2048-list CANDOR index showed that this merge
was about 80% of scan time; the distance matrix was the smaller term. The merge
now operates on all queries that share a list at once. Recall is unchanged.

| Workload | nlist / nprobe | Row merge | Vectorised merge | Change |
|---|---:|---:|---:|---:|
| SIFT S3 | 512 / 48 | 36.56 s | 29.79 s | -18.5% |
| SIFT S5 | 512 / 48 | 33.99 s | 27.81 s | -18.2% |
| SIFT S3 | 1024 / 64 | 34.30 s | 26.08 s | -24.0% |
| CANDOR | 512 / 48 | 24.49 s | 20.51 s | -16.3% |
| CANDOR | 2048 / 96 | 29.55 s | 22.81 s | -22.8% |
| GloVe S3 | 512 / 384 | 242.08 s | 174.06 s | -28.1% |
| GloVe S5 | 512 / 384 | 230.36 s | 163.15 s | -29.2% |

## Seed-48 worst-window 0.99 selection

| Dataset | Scenario | nlist | nprobe | Recall mean/min | Search CPU s | QPS |
|---|---:|---:|---:|---:|---:|---:|
| SIFT | S3 | 1024 | 64 | 0.9946 / 0.991 | 26.08 | 845 |
| SIFT | S5 | 1024 | 64 | 0.9943 / 0.991 | 24.78 | 891 |
| GloVe | S3 | 512 | 384 | 0.9995 / 0.998 | 174.06 | 114 |
| GloVe | S5 | 512 | 384 | 0.9993 / 0.998 | 163.15 | 122 |
| CANDOR | CANDOR | 512 | 48 | 0.9947 / 0.990 | 20.51 | 978 |

## Multi-seed correction

The seed-48 choices for SIFT and CANDOR fail a strict 0.99 target on other
seeds: SIFT 1024/64 falls to 0.989 on seeds 45-47, and CANDOR 512/48 falls to
0.986 on seeds 45-46. The robust operating point below is charged to total CPU
(update plus search):

| Dataset | Scenario | nlist / nprobe | Recall mean/min | Update CPU | Search CPU | Total CPU | QPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| SIFT | S3 | 1024 / 80 | 0.9967 / 0.993 | 18.30 s | 91.33 s | 109.63 s | 723 |
| SIFT | S5 | 512 / 48 | 0.9968 / 0.992 | 21.49 s | 83.49 s | 104.98 s | 775 |
| CANDOR | CANDOR | 512 / 64 | 0.9963 / 0.992 | 41.96 s | 46.63 s | 88.59 s | 851 |
| GloVe | S3/S5 | 512 / 384 | 0.9995/0.9993, min 0.998 | 5.59/7.47 s | 174.06/163.15 s | 179.65/170.62 s | 114/122 |

SIFT values are summed over seeds 45-47 and CANDOR over seeds 45-46. Only
SIFT S3 keeps a clear granularity win: 1024/80 saves 11.6% total CPU and
raises QPS by 21% relative to 512/64. SIFT S5 stays at 512/48 (1024/80 is
2.5% slower, a tie). CANDOR stays at 512/64: 1024/80 saves 9.4% search CPU
but raises insert-assignment CPU from 41.96 to 52.25 s, so total CPU is 6.7%
worse. GloVe keeps 512/384. `nlist` 2048 loses because the required absolute
nprobe doubles and the per-list matmuls become small.

At a 0.995 worst-window target, SIFT S3 needs 512/64 (35.57 s), SIFT S5 is
cheapest at 2048/128 (32.12 s), CANDOR needs 512/96 (30.22 s), and GloVe needs
512/384 (0.9995/0.9993 already meets 0.995). This is a single-seed boundary and
is reported as such.

## Files

- `bench-v27-full/partition_granularity_summary.csv`: all sweep points, row
  merge.
- `bench-v27-optimized/partition_granularity_summary.csv`: vectorised-merge
  Pareto points.
- `bench-v27-optimized/selection_099.csv`: cheapest worst-window-0.99 rows.
- `bench-v27-optimized/selection_0995.csv`: 0.995 boundary rows.
- `bench-v27-fast*/`: raw A/B runs used to build the optimized summary.
- `bench-v27-multiseed*`: SIFT seeds 45-47 and CANDOR seeds 45-46;
  `bench-v27-multiseed/partition_granularity_total_summary.csv` charges update
  plus search, and `selection_total_099.csv` is the robust selection.

Reproduce:

```bash
python -m shiftann.benchmarks.partition_granularity_bench \
  --datasets sift glove --scenarios S3 S5 --nlists 512 1024 2048 \
  --threads 4 --out reports/data/bench-v27-full

python -m shiftann.benchmarks.select_granularity \
  --summary reports/data/bench-v27-optimized/partition_granularity_summary.csv \
  --target 0.99 --out reports/data/bench-v27-optimized/selection_099.csv
```
