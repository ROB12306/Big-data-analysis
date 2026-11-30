# Dynamic Batch-Mode Stream Experiment

Date: 2026-11-30

This experiment asks whether the maintenance conclusion changes when the
serving path is batch-oriented. It uses the held-out seed 48 workloads and the
same event streams as the per-query study.

## Protocol

- SIFT1M and GloVe-1.2M, S3 growth and S5 churn.
- 12 windows; 300 online queries and 100 held-out evaluation queries per
  checkpoint.
- Exact live-set Top-10 truth from the existing held-out cache.
- Four variants:
  - `PQ-base`: per-query scan at calibrated base nprobe (SIFT 10, GloVe 48).
  - `GQ-base`: grouped scan at base nprobe.
  - `GQ-high`: grouped scan at high nprobe (SIFT 48, GloVe 128).
  - `GQ-high-Router`: grouped high scan plus SHIFT-Router maintenance.

Grouped scans are compared on total CPU, QPS and recall. P95 is blank for
grouped runs because all queries in a batch finish at the batch boundary; it is
not valid to compare that number with per-query P95.

## Results

All values are means over the streaming windows.

| Dataset | Scenario | Method | Recall | Total CPU s | QPS | Maint. CPU s |
|---|---|---|---:|---:|---:|---:|
| SIFT | S3 | PQ-base | 0.9074 | 56.20 | 391 | 0 |
| SIFT | S3 | GQ-base | 0.9073 | 18.55 | 1680 | 0 |
| SIFT | S3 | GQ-high | **0.9959** | **41.79** | **571** | 0 |
| SIFT | S3 | GQ-high-Router | 0.9959 | 41.81 | 570 | 0.008 |
| SIFT | S5 | PQ-base | 0.9056 | 54.32 | 416 | 0 |
| SIFT | S5 | GQ-high | **0.9963** | **41.42** | **601** | 0 |
| GloVe | S3 | PQ-base | 0.8618 | 235.55 | 84 | 0 |
| GloVe | S3 | GQ-base | 0.8618 | 47.69 | 498 | 0 |
| GloVe | S3 | GQ-high | **0.9537** | **96.48** | **222** | 0 |
| GloVe | S3 | GQ-high-Router | 0.9537 | 96.50 | 222 | 0.012 |
| GloVe | S5 | PQ-base | 0.8640 | 224.97 | 88 | 0 |
| GloVe | S5 | GQ-high | **0.9535** | **93.67** | **233** | 0 |

Key comparisons:

- SIFT S3: grouped high raises recall by **8.85 pp**, lowers total CPU by
  **25.6%**, and raises QPS by **46%** relative to per-query base.
- SIFT S5: **+9.07 pp**, **-23.7% CPU**, **+45% QPS**.
- GloVe S3: **+9.18 pp**, **-59.0% CPU**, **+2.65x QPS**.
- GloVe S5: **+8.95 pp**, **-58.4% CPU**, **+2.64x QPS**.

At matched high grouped execution, Router maintenance costs only 0.008-0.022 s
and changes no recall. Under this batch workload, maintenance is not the
binding action.

## Interpretation

This is a stronger and more surprising boundary result than the per-query
study:

> In a batch-serving deployment, execution optimization and scan width dominate
> small maintenance gains. Grouped high-nprobe can beat per-query base on
> recall, total CPU and throughput simultaneously, while maintenance becomes
> nearly irrelevant.

The result does not invalidate the per-query SHIFT-Router findings. It changes
the deployment condition:

- per-query strict-P95 service: maintenance and scan-width control matter;
- batch/throughput service: grouped execution plus wider probing is the first
  lever; maintenance is secondary.

It also explains why comparing a single maintenance primitive or a single
per-query latency metric can misrepresent Quake: the execution model changes
which subsystem is on the critical path.

## Limitations

- Only held-out seed 48; no seed range for batch mode yet.
- Grouped runs have no valid per-query P95; QPS/batch CPU are the metrics.
- Maintenance under GQ-high is applied after each window but was not tuned for
  batch mode.
- CANDOR batch mode is included at seed 45 only.

## Seed robustness and CANDOR

The SIFT/GloVe batch comparison was repeated on seeds 45, 46 and 47, using
`PQ-base` versus `GQ-high`:

| Dataset | Scenario | PQ recall / CPU / QPS | GQ-high recall / CPU / QPS |
|---|---|---:|---:|
| SIFT | S3 | 0.9006 / 179.76 s / 363 | **0.9968 / 128.65 s / 558** |
| SIFT | S5 | 0.8987 / 166.91 s / 404 | **0.9969 / 126.55 s / 592** |
| GloVe | S3 | 0.8610 / 681.01 s / 87 | **0.9529 / 285.95 s / 225** |
| GloVe | S5 | 0.8601 / 687.21 s / 87 | **0.9528 / 282.64 s / 232** |

The direction is identical on every seed and scenario: grouped high dominates
per-query base in recall, total CPU and QPS.

CANDOR batch mode (seed 45):

| Method | Recall | Total CPU s | QPS |
|---|---:|---:|---:|
| PQ-base (nprobe 16) | 0.9572 | 65.41 | 423 |
| GQ-high (nprobe 48) | **0.9957** | **45.01** | **711** |

Thus the batch conclusion now covers SIFT1M, GloVe-1.2M and CANDOR-compatible
SIFT, with the SIFT/GloVe result replicated over three additional seeds.

### S1/S2 and CANDOR seed 48

The same comparison on the remaining stream shapes:

| Dataset | Scenario | PQ base | GQ-high |
|---|---|---:|---:|
| SIFT | S1 uniform insert | 0.9236 / 159.62 s / 408 QPS | **0.9974 / 132.17 s / 554 QPS** |
| SIFT | S2 query-only drift | 0.8966 / 136.16 s / 423 QPS | **0.9952 / 104.70 s / 596 QPS** |
| GloVe | S1 uniform insert | 0.9307 / 715.04 s / 83 QPS | **0.9791 / 295.01 s / 218 QPS** |
| GloVe | S2 query-only drift | 0.9111 / 651.81 s / 88 QPS | **0.9715 / 262.09 s / 231 QPS** |
| CANDOR | seed 48 | 0.9512 / 64.90 s / 408 QPS | **0.9947 / 45.56 s / 701 QPS** |

The direction holds for insert-only growth, query-only drift, hot growth,
churn and sequential CANDOR. This is now a workload-shape-wide result, not an
S3/S5 artifact.

### Minimum nprobe for a 0.99 target

A separate grouped-stream sweep separates the mean and worst-window criteria:

- Mean target: SIFT S3/S5 nprobe 48 (0.9959/0.9963); CANDOR 48 (0.9957);
  GloVe S3/S5 nprobe 256 (0.9911/0.9909).
- Worst-window target: SIFT and CANDOR unchanged; GloVe needs nprobe 384
  (0.9995/0.9993), because nprobe 256 dips to 0.982/0.983 after drift.

GloVe nprobe 128 is only 0.9537 and 160 is 0.9705; those rows are stronger
baselines than per-query, but they are not 0.99-target solutions. Even the
worst-window GloVe configuration uses 242.1 s search CPU versus 664.3 s for the
per-query base in the same sweep.

## Reproduction

```bash
python -m shiftann.benchmarks.batch_stream_bench \
  --datasets sift glove --scenarios S3 S5 --threads 4

python -m shiftann.benchmarks.batch_stream_bench \
  --datasets sift glove --scenarios S3 S5 --seeds 45 46 47 \
  --variants PQ-base GQ-high --out reports/data/bench-v21

python -m shiftann.benchmarks.batch_stream_bench \
  --datasets candor --candor-seeds 45 --out reports/data/bench-v20
```

Output: `reports/data/bench-v19/`.
