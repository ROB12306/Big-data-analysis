# Final SIFT1M result data

This directory is a Git-tracked copy of the final result tables. The working
copies under `results/` are ignored because they include caches and logs.

## Main run

- `final-writegate2/window_records.csv`: 468 rows, 9 streams, 4 methods,
  13 windows per stream.
- `final-writegate2/summary.csv`: per-scenario/method aggregate.
- `final-writegate2/streams.json`: stream hashes and event metadata.
- `final-writegate2/probe_calibration_*.json`: selected nprobe per stream.

## Derived tables

- `report-writegate2/seed_summary.csv`: per-seed results.
- `report-writegate2/aggregate_summary.csv`: median across seeds.
- `report-writegate2/paired_vs_clock.csv`: paired per-seed differences.
- `report-writegate2/figures/`: p95 and Recall trajectories.

## Additional comparisons

- `clock-sweep-2/`: period-2 Clock.
- `clock-sweep-8/`: period-8 Clock.
- `final-test-rebuild/`: final-checkpoint full rebuild reference.
- `final-writegate2-predictive/`: risk-to-next-window correlations and pairs.

The raw SIFT vectors are not stored in Git. They come from the public
ANN-Benchmarks SIFT1M HDF5 file and are reproducible with
`python -m shiftann prepare --dataset sift`.

## Three-benchmark extension (`bench-v3/`)

- `combined_windows.csv`: canonical SIFT1M, GloVe-1.2M and CANDOR-protocol
  window records.
- `aggregate_summary.csv`: medians over 3 seeds for SIFT/GloVe and the single
  CANDOR-protocol run.
- `paired_summary.csv`: paired differences against Frozen.
- `prediction_analysis.csv`: Spearman correlations between causal signals and
  the next-window p95/recall change.
- `maintenance_effect_summary.csv`: immediate next-window effect of every
  maintenance call.
- `figures/`: recall and p95 curves plus a cost-quality scatter.

Sources are listed in `combined_windows.csv` under `source_run`. The runbooks
and exact commands are in `docs/BENCHMARK_EXTENSION.md`.

Important labels:

- SIFT1M/GloVe S5 use the corrected insert-then-delete stream.
- DeDrift, SPFresh/LIRE, Ada-IVF and Quake-Cost are paper-reproduced on the
  common IVF-Flat backend.
- CANDOR is a CANDOR-compatible protocol, not the official PyCANDY/C++ harness.

## Router update (`bench-v8/`)

- Adds `SHIFT-Router`, which chooses scan-only, local repair, or refined split
  from write concentration, live-set growth, query shift and partition
  imbalance.
- Includes the Quake-refinement baseline and a corrected CANDOR calibration
  (nprobe=16, smallest value reaching the target).
- Records the negative radius-pruning experiment. The p95 differences in that
  ablation are noise because scanned list counts and candidate counts did not
  change.

## Held-out Router validation (`bench-v12/`)

Seed 48 was run once with frozen Router thresholds. Recall deltas remain
positive on all four SIFT/GloVe scenarios; SIFT S5 and GloVe S5 also improve
p95. CANDOR seed 48 was not run.

## Closed-loop monitoring (`bench-v15/`)

Fixed validation monitoring was not representative of drifted queries. Online
query monitoring is representative, but exact live-set recall costs 1.2-2.6x
the open-loop serving CPU. This is a negative efficiency result, not a promoted
method.

## Periodic monitoring (`bench-v16/`)

Monitoring every third window reduces monitor CPU about 3x, but remains more
expensive than the open-loop Router. It is only suitable for strict recall SLO
with latency slack.

## Grouped multi-query scan (`bench-v17/`)

Grouping queries by partition yields 5.18x CPU speedup on SIFT1M and 6.78x on
GloVe with identical nprobe, candidate counts and distances. This quantifies
the execution-side advantage of Quake. It does not supply per-query P95.

## Grouped scan frontier (`bench-v18/`)

The grouped path can spend saved CPU on wider probing. On SIFT1M, grouped
nprobe 48 beats per-query nprobe 10 in recall and CPU. On GloVe, grouped
nprobe 128 beats per-query nprobe 48 in recall and CPU. This is batch
throughput/quality, not P95.

## Dynamic batch mode (`bench-v19/`)

On held-out seed 48 dynamic streams, grouped high-nprobe beats per-query base on
recall, total CPU and QPS simultaneously. Maintenance under grouped high changes
no recall and costs 0.008-0.022 s. This is the strongest deployment-boundary
result in the project.

## Batch seed robustness (`bench-v20/`, `bench-v21/`)

- SIFT/GloVe seeds 45-47 reproduce the batch result in every seed/scenario.
- CANDOR batch (seed 45): per-query base 0.9572 / 65.41 s / 423 QPS; grouped
  high 0.9957 / 45.01 s / 711 QPS.

### S1/S2 and CANDOR seed 48 (`bench-v22/`, `bench-v23/`)

- SIFT S1/S2 and GloVe S1/S2 all favor grouped high on recall, CPU and QPS.
- CANDOR seed 48: 0.9512 / 64.90 s / 408 QPS -> 0.9947 / 45.56 s / 701 QPS.

### Target-0.99 sweep (`bench-v24/`)

Minimum grouped nprobe for worst-window Recall@10 >= 0.99: SIFT 48, CANDOR 48,
GloVe 384. GloVe 256 is only a mean-0.99 solution; it dips to 0.982/0.983 after
drift. GloVe 128/160 is 0.9537/0.9705, not a 0.99-target solution.

### S1/S2 target sweep (`bench-v25/`)

SIFT S1/S2 need 40; GloVe S1 needs 192; GloVe S2 needs 256. The minimum probe is
workload-dependent.

### Batch low-probe + maintenance (`bench-v26/`)

Maintenance cannot replace probes. GQ-low SIFT is 0.9878/0.9876 and GloVe is
0.9537/0.9535; adding Router maintenance changes no recall.

### Partition granularity and vectorised grouped merge (`bench-v27-full/`, `bench-v27-optimized/`)

Vectorising the per-list top-k merge cuts grouped search CPU by 16-29% at
unchanged recall. Seed 48 alone suggested SIFT 1024/64 and CANDOR 512/48, but
those choices fail a strict 0.99 worst-window target on seeds 45-47/45-46.
The robust operating point is nlist 1024 / nprobe 80 for SIFT S3 and CANDOR:
91.3 s and 42.2 s versus 107.4 s and 46.6 s for 512/64 (15%/9% lower CPU).
SIFT S5 is already met at 512/48 (83.5 s), and 1024/80 is a 1.3% tie. GloVe
keeps 512/384 (174.1/163.2 s); nlist 1024 and 2048 do not reduce the required
probe fraction.

