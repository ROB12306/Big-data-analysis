# Multi-Query Grouped Scan: The Quake Execution Advantage

Date: 2026-11-30

Quake's performance is not only a maintenance result. Its multi-query
execution groups queries by partition and scans each partition once per batch.
We implemented the same execution idea on the common IVF-Flat backend and
measured it with identical index state and nprobe.

## Implementation

`DynamicIVF.query_grouped`:

1. computes query-centroid distances for the whole query batch;
2. selects the same top-nprobe lists per query;
3. builds a partition-to-query mapping;
4. scans each partition once and computes one query-block distance matrix;
5. merges each query's local top-k into its global top-k.

The returned neighbor sets and distances are compared against the per-query
path.

## Results

Hardware/software: four BLAS/FAISS threads, 104 logical cores, Faiss 1.14.
Best of three runs after warmup.

| Dataset | Live | nprobe | Queries | Per-query CPU | Grouped CPU | Speedup | Per-query QPS | Grouped QPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SIFT1M | 650K | 10 | 900 | 7.784 s | 1.503 s | **5.18x** | 462 | 2395 |
| GloVe | 850K | 48 | 900 | 39.113 s | 5.771 s | **6.78x** | 92 | 624 |

Wall-clock speedups are identical to CPU speedups because the measurements
are compute-bound and run on the same host.

Result fidelity:

- SIFT: candidate count identical (`13,827.10` per query), distance mismatches
  `0/900`, ID-set mismatches `5/900`. The five differences are equal-distance
  tie choices, not recall differences.
- GloVe: candidate count identical (`83,036.69`), ID and distance mismatches
  `0/900`.

## Interpretation

This is the missing part of the earlier "Quake is good" diagnosis:

- Quake's cost-model maintenance and refinement explain part of its robustness;
- APS explains how it meets recall without offline nprobe tuning;
- grouped multi-query execution explains a large part of its throughput and
  latency advantage;
- the earlier single-query comparison understates Quake because it does not
  exercise this execution mode.

For SHIFT, the implication is that a batch-serving deployment can reduce
serving CPU by 5-7x without changing the index or recall. That CPU can then be
spent on more probes or maintenance under the same budget.

## Measurement Caveat

Grouped execution destroys the meaning of an individual query's tail latency:
all queries in a batch complete at the batch boundary. We therefore report
total CPU, wall time and QPS for this experiment, not P95. The main benchmark's
P95 numbers remain per-query and are not replaced by these results.

## Reproduction

```bash
python -m shiftann.benchmarks.grouped_scan_bench \
  --dataset sift --nprobe 10 --queries 900 --repeats 3 --threads 4

python -m shiftann.benchmarks.grouped_scan_bench \
  --dataset glove --nprobe 48 --queries 900 --repeats 3 --threads 4
```

Results: `reports/data/bench-v17/grouped_scan.csv`.
