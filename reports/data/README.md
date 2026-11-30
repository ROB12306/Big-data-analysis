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
Charging update plus search, only SIFT S3 has a clear granularity win: nlist
1024 / nprobe 80 is 109.6 s total versus 124.0 s for 512/64 (-11.6%). SIFT S5
stays at 512/48 (105.0 s; 1024/80 is a 2.5% tie). CANDOR stays at 512/64
(88.6 s): 1024/80 saves search CPU but raises insert-assignment cost enough to
be 6.7% worse in total. GloVe keeps 512/384 (179.7/170.6 s total); nlist 1024
and 2048 do not reduce the required probe fraction.

### Robust batch deployment (`bench-v28/`, `bench-v28-glove/`)

With the vectorised merge and robust probe widths, SIFT S3 total CPU is 36.25 s
vs 41.38 s for 512/64 (-12.4%), and SIFT S5 is 36.32 s vs 40.68 s (-10.7%).
CANDOR 1024/80 is 47.90 s vs 44.50 s for 512/64 (+7.6%) because insert
assignment grows, so CANDOR stays at 512/64. GloVe 512/384 is 180.46/170.81 s
total vs 239.00/228.65 s for the per-query base. Maintenance triggers 5-7
small repairs on SIFT/GloVe and none on CANDOR, with no recall change.

### Multi-seed robust batch (`bench-v30-sift/`, `bench-v30-candor/`)

SIFT seeds 45-47 and CANDOR seeds 45-46: GQ-target SIFT S3 is 0.9967 /
113.88 s / 698 QPS versus PQ-base 0.9006 / 185.65 s / 352; S5 is 0.9966 /
109.92 s / 761 versus 0.8987 / 163.33 s / 415; CANDOR is 0.9960 / 98.73 s /
899 versus 0.9522 / 145.47 s / 367. Maintenance is 14/17 repairs of
0.044/0.092 s on SIFT and zero on CANDOR, with no recall change.

### Official Quake APS (`bench-v31/`)

Compiled official Quake, SIFT S3 seed 48, 100 evaluation queries per window.
APS 0.90: 0.9318 recall, 12.5 partitions, p95 3.85 ms. APS 0.99: 0.9911 mean /
0.9867 min, 28.7 partitions, p95 5.83 ms, 4.70 s CPU. Fixed 48: 0.9947 / 0.989,
48 partitions, p95 5.93 ms, 6.40 s CPU. APS 0.99 saves 27% CPU but is not a
worst-window 99% guarantee.

S5 replication (`bench-v31-s5/`): APS 0.99 is 0.9903 / 0.984 at 28.8
partitions; fixed 48 is 0.9942 / 0.989 at 48 partitions. The ranking is
unchanged under churn.

GloVe (`bench-v31-glove/`): APS 0.99 scans 48.2 partitions but reaches only
0.826 / 0.744; fixed 256 reaches 0.986 / 0.980 at 256 partitions. The
geometric model under-scans high-dimensional GloVe by roughly 5x.

GloVe S5 (`bench-v31-glove-s5/`) replicates: APS 0.99 is 0.827 / 0.750 at
48.2 partitions; fixed 256 is 0.987 / 0.980 at 256 partitions.

### Official Quake maintenance (`bench-v32-s3/`, `bench-v32-s5/`)

S3: 23 splits, nlist 512 -> 535, 5.17 s maintenance CPU. APS 0.99 recall
+0.03 pp mean / -0.07 pp min; total CPU 4.70 -> 9.73 s (+107%), p95 5.83 ->
6.06 ms. S5: 19 splits, 3.61 s; recall +0.20 pp mean / +0.10 pp min (min still
0.985), total CPU 4.46 -> 8.14 s (+83%). At 1M, even Quake's own maintenance
does not fix the 99% tail and is not worth its CPU.

Seeds 45/46 replication (`bench-v32-seed45-*`, `bench-v32-seed46-*`): S3 APS
0.99 +0.20/-0.20 pp at +225% and +0.03/+0.20 pp at +214%; S5 -0.02/-0.60 pp
at +144% and -0.23/-0.20 pp at +171%. The minimum does not consistently
improve.

CANDOR (`bench-v31-candor/`, `bench-v32-candor/`): APS 0.99 is 0.9876 / 0.980
at 26.6 partitions; fixed 48 is 0.9962 / 0.990. Maintenance: 43 splits and
6.39 s; APS 0.99 +0.02 pp mean / -0.20 pp min at +471% CPU; fixed 48
+0.09 pp mean / +0.40 pp min at +333% CPU. It can lift the fixed-probe tail,
but seed 45 does not replicate the minimum gain (0.994 to 0.994, mean -0.05 pp
at +343% CPU), and seed 46 changes +0.09 pp mean / -0.20 pp min at +414% CPU.
Only seed 48 improves the fixed-probe minimum; the fix is seed-dependent.

GloVe maintenance (`bench-v32-glove-s3/`, `bench-v32-glove-s5/`): 48/38 splits,
7.38/5.36 s. APS 0.99 mean +1.3-1.6 pp but min still 0.752-0.754; fixed 256
min drops 0.6-1.0 pp. Total CPU rises 1.3-4.2x; maintenance cannot fix the
geometric under-scan.

### SIFT10M static pilot (`bench-v33-sift10m*`)

HuggingFace `Nanvivi/sift10m-modify`, 10M x 128, 200 exact queries, official
Quake. nlist 512/32: 0.9910 / 39.5 ms / 5.73 s. nlist 1024/64: 0.9965 /
39.4 ms / 5.60 s. nlist 2048/128: 0.9975 / 37.6 ms / 5.55 s. nlist 2048 APS
0.99: 0.9965 / 33.9 ms / 3.11 s. Finer partitions win at 10M; the 1M "2048
loses" result is a small-scale artifact. The pilot is static and does not test
maintenance.

10M dynamic growth (`bench-v34-sift10m-dynamic-maint`): initial 9M, 8 x 100k
hotspot inserts, nlist 1024. Maintenance performs 171 splits and costs
163.12 s. APS 0.99 total CPU 13.37 -> 176.32 s (13.2x), recall 0.99625/0.993
-> 0.99413/0.991. Fixed 64 22.11 -> 182.39 s (8.2x), no gain. At 10M,
maintenance is 8-28x total CPU for zero or negative recall benefit. The
no-split control with nlist 2048/max 30000 is `bench-v34-sift10m-dynamic/`.

