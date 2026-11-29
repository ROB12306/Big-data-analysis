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

## Frontier: More Probes Under the Same CPU

The same-nprobe speedup understates the practical effect. We varied nprobe and
measured exact Recall@10, CPU and QPS on 300 test queries against the initial
live set.

### SIFT1M, 650K live vectors

| Path | nprobe | Recall@10 | CPU s | QPS |
|---|---:|---:|---:|---:|
| per-query | 10 | 0.9107 | 2.587 | 464 |
| per-query | 20 | 0.9750 | 5.045 | 238 |
| grouped | 10 | 0.9110 | 0.762 | 1575 |
| grouped | 20 | 0.9753 | 1.099 | 1092 |
| grouped | 32 | 0.9903 | 1.487 | 807 |
| grouped | 48 | 0.9980 | 2.000 | 600 |
| grouped | 64 | 0.9993 | 2.500 | 480 |

At the per-query `nprobe=10` CPU budget (2.587 s), grouped `nprobe=48` uses
2.000 s, raises recall from 0.9107 to 0.9980, and raises QPS from 464 to 600.

### GloVe, 850K live vectors

| Path | nprobe | Recall@10 | CPU s | QPS |
|---|---:|---:|---:|---:|
| per-query | 48 | 0.9303 | 13.158 | 91 |
| per-query | 96 | 0.9657 | 26.104 | 46 |
| grouped | 48 | 0.9303 | 2.283 | 526 |
| grouped | 96 | 0.9657 | 3.989 | 301 |
| grouped | 128 | 0.9763 | 5.083 | 236 |
| grouped | 160 | 0.9847 | 6.209 | 193 |

At the per-query `nprobe=48` budget (13.158 s), grouped `nprobe=128` uses
5.083 s, raises recall from 0.9303 to 0.9763, and raises QPS from 91 to 236.

This is the strongest Quake lesson so far:

> In batch-serving deployments, the execution mode changes the cost-quality
> frontier. CPU saved by grouped scanning can buy much wider probing, which
> can dominate small maintenance gains in recall.

It does not prove that maintenance is useless under drift. The frontier above
is measured on the initial live set. The next experiment must run grouped
scanning through the dynamic stream with maintenance disabled/enabled.
