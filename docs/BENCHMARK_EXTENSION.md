# SHIFT-ANN Benchmark Extension

Date: 2026-11-30

This note records the requested external-baseline study. It is an extension of
the earlier SIFT1M write-gate result, not a replacement for it. Every number
below comes from a locally executed run. The result tables are tracked under
`reports/data/bench-v3/`.

## Research Question

When does spending CPU on IVF index maintenance beat spending the same serving
CPU on search width, and when does it beat doing nothing? The experiment treats
the scheduler as the treatment while keeping the mutation primitive common.

Five causal comparisons are separated:

1. `Frozen`: no maintenance.
2. `GrowthScan`: no maintenance; `nprobe` grows with the live set so the
   scanned fraction is approximately constant.
3. `SHIFT`: write-gated local repair with a fixed scan fraction.
4. `SHIFT-Budget`: the same local repair under a carried CPU-token budget.
5. `SHIFT-Arbitrate`: growth-scaled scanning plus budgeted local repair.

`PeriodicFull`, `PeriodicLocal`, DeDrift-Split, SPFresh/LIRE, Ada-IVF, and
Quake's cost-model maintenance are baselines. All methods share the same exact
IVF-Flat backend, event stream, exact live-set Top-10 ground truth, search
configuration, and CPU accounting.

## Baseline Status

| Method | Source | What was executed | Claim boundary |
|---|---|---|---|
| Quake | OSDI 2025, arXiv:2506.03437 | Quake-Cost split/merge on the common backend; the earlier SHIFT runs use the compiled official Quake library | `paper-reproduced scheduler`; official Quake is not compared as a separate row in this extension |
| DeDrift | ICCV 2023, arXiv:2308.02752 | DeDrift-Split: k largest lists + k2-k smallest lists, k2-cluster local reindex, K held constant | paper-reproduced; no official code |
| SPFresh / LIRE | SOSP 2023, arXiv:2410.14452 | split oversized lists, merge undersized lists, boundary reassignment | paper-reproduced in the common IVF backend; the official SPDK/SPTAG build was not used |
| Ada-IVF | arXiv:2411.00970 | per-list imbalance + centroid-drift + read-temperature indicator, local reindex, global fallback | paper-reproduced; no official code |
| CANDOR-Bench | SIGMOD 2026, DOI:10.1145/3786630 | official SIFT runbook shape: 50K initial, 950K sequential inserts, 100K checkpoints; exact dynamic ground truth | CANDOR-compatible protocol, not the official PyCANDY/C++ harness |

No row is labelled "official" unless the official implementation produced it.

## Protocol

### Hardware and software

- 104 logical CPU cores, 125 GiB RAM.
- Python 3.11, Faiss 1.14.3, NumPy 1.26.
- All search and maintenance use one common exact-vector IVF-Flat backend.
- SIFT and GloVe searches are exact vector scans after approximate list
  selection. Ground truth is exact Top-10 over the current live set.

### Workloads

| Benchmark | Initial | Stream | Queries | Seeds |
|---|---:|---|---|---|
| SIFT1M S3 | 650K | 12 x 10K inserts; 95% hotspot after window 6 | 600 online + 300 held-out per window | 45, 46, 47 |
| SIFT1M S5 | 650K | 12 x 10K inserts + 10K deletes per window | 600 online + 300 held-out per window | 45, 46, 47 |
| GloVe-1.2M S3 | 850K | 12 x 10K inserts; 95% hotspot after window 6 | 600 online + 300 held-out per window | 45, 46, 47 |
| GloVe-1.2M S5 | 850K | 12 x 10K inserts + 10K deletes per window | 600 online + 300 held-out per window | 45, 46, 47 |
| CANDOR-Bench SIFT | 50K | 9 x 100K sequential inserts to 1M | 600 online + 300 held-out per window | 45 |

`nprobe` is calibrated on validation queries against the initial live set to
the smallest candidate reaching Recall@10 >= 0.90. It is then scaled by
`nlist_active / nlist_initial` for every method, so a method that splits lists
does not lose recall merely because its scan fraction shrank.

The S5 event order is **insert, then delete**. This matters because a delete may
target a vector inserted in the same window.

## Main Results

All values are medians over seeds for SIFT/GloVe and the single official-shape
CANDOR run. Serving CPU includes update, online query, monitoring, and
maintenance CPU; evaluation CPU is excluded.

### SIFT1M S3: insert growth with a hotspot

| Method | Recall@10 | p95 ms | Serving CPU s | Maint CPU s | Calls |
|---|---:|---:|---:|---:|---:|
| Quake-Cost | 0.8908 | 3.121 | 79.60 | 1.24 | 12 |
| PeriodicLocal | 0.9035 | 4.269 | 101.51 | 2.23 | 6 |
| Frozen | 0.9026 | 3.936 | 106.66 | 0.00 | 0 |
| SPFresh-LIRE | 0.8992 | 4.470 | 109.77 | 4.00 | 12 |
| SHIFT | 0.9068 | 4.261 | 111.28 | 3.69 | 7 |
| SHIFT-Budget | 0.9068 | 4.445 | 112.80 | 3.64 | 7 |
| Ada-IVF | 0.9047 | 4.166 | 115.21 | 1.49 | 12 |
| GrowthScan | 0.9156 | 4.253 | 115.82 | 0.00 | 0 |
| DeDrift | 0.9019 | 4.597 | 125.69 | 9.66 | 12 |
| SHIFT-Arbitrate | 0.9168 | 4.336 | 125.84 | 3.76 | 7 |
| PeriodicFull | 0.9130 | 3.861 | 233.92 | 143.41 | 6 |

The recall gain over Frozen is 1.49 pp for zero-maintenance GrowthScan and
2.16 pp for SHIFT-Arbitrate. Local maintenance alone (`SHIFT-Budget`) gets
0.80 pp. GrowthScan therefore explains most of the recall recovery; the
incremental maintenance adds only 0.12 pp over GrowthScan and costs 8.6% more
serving CPU.

### SIFT1M S5: fixed-size churn

| Method | Recall@10 | p95 ms | Serving CPU s | Maint CPU s | Calls |
|---|---:|---:|---:|---:|---:|
| Quake-Cost | 0.8846 | 3.041 | 80.20 | 1.15 | 12 |
| SPFresh-LIRE | 0.8970 | 3.440 | 90.43 | 2.66 | 12 |
| Ada-IVF | 0.9039 | 3.754 | 92.20 | 1.45 | 12 |
| DeDrift | 0.8967 | 3.302 | 93.71 | 8.55 | 12 |
| PeriodicLocal | 0.9030 | 3.903 | 99.79 | 2.05 | 6 |
| GrowthScan | 0.9008 | 4.421 | 100.05 | 0.00 | 0 |
| SHIFT-Budget | 0.9057 | 3.900 | 101.53 | 3.35 | 7 |
| Frozen | 0.9008 | 4.159 | 102.25 | 0.00 | 0 |
| SHIFT-Arbitrate | 0.9057 | 4.391 | 103.04 | 3.18 | 7 |
| SHIFT | 0.9057 | 4.119 | 106.26 | 3.39 | 7 |
| PeriodicFull | 0.9131 | 3.402 | 210.47 | 128.41 | 6 |

Here GrowthScan has zero benefit because the live size is constant.
`SHIFT-Budget` gains 1.04 pp recall and reduces p95 by 6.2% at essentially the
Frozen CPU cost. Full rebuilding gains another 0.27 pp and 14.6% p95 but costs
2.06x serving CPU.

### GloVe-1.2M S3

| Method | Recall@10 | p95 ms | Serving CPU s | Maint CPU s | Calls |
|---|---:|---:|---:|---:|---:|
| SHIFT | 0.8683 | 14.307 | 388.24 | 3.00 | 7 |
| PeriodicLocal | 0.8631 | 14.343 | 391.93 | 2.52 | 6 |
| Quake-Cost | 0.8665 | 15.227 | 405.88 | 1.33 | 12 |
| Frozen | 0.8618 | 17.067 | 421.98 | 0.00 | 0 |
| Ada-IVF | 0.8648 | 16.106 | 432.74 | 1.25 | 12 |
| SPFresh-LIRE | 0.8617 | 16.321 | 433.52 | 0.89 | 12 |
| DeDrift | 0.8637 | 16.122 | 436.98 | 9.88 | 12 |
| SHIFT-Budget | 0.8683 | 18.310 | 439.07 | 2.97 | 7 |
| SHIFT-Arbitrate | 0.8760 | 19.104 | 465.68 | 2.52 | 6 |
| GrowthScan | 0.8695 | 17.807 | 474.19 | 0.00 | 0 |
| PeriodicFull | 0.8794 | 17.105 | 608.85 | 171.47 | 6 |

On GloVe, local repair is useful for p95: `SHIFT` reduces p95 by 16.2% relative
to Frozen and does not increase median serving CPU in this run. Growth scanning
raises recall by 0.86 pp, but costs 12.4% more CPU and does not improve p95.

### GloVe-1.2M S5

| Method | Recall@10 | p95 ms | Serving CPU s | Maint CPU s | Calls |
|---|---:|---:|---:|---:|---:|
| Quake-Cost | 0.8659 | 12.449 | 333.45 | 1.23 | 12 |
| Ada-IVF | 0.8670 | 12.929 | 344.15 | 1.30 | 12 |
| SHIFT-Budget | 0.8714 | 14.372 | 372.54 | 2.62 | 7 |
| DeDrift | 0.8664 | 13.607 | 375.51 | 9.16 | 12 |
| SPFresh-LIRE | 0.8652 | 14.052 | 375.77 | 0.33 | 12 |
| SHIFT-Arbitrate | 0.8649 | 15.497 | 387.18 | 1.09 | 3 |
| GrowthScan | 0.8634 | 14.999 | 396.07 | 0.00 | 0 |
| PeriodicLocal | 0.8660 | 15.595 | 406.77 | 2.08 | 6 |
| Frozen | 0.8634 | 16.135 | 410.96 | 0.00 | 0 |
| SHIFT | 0.8714 | 15.313 | 411.28 | 2.65 | 7 |
| PeriodicFull | 0.8853 | 15.305 | 555.29 | 154.78 | 6 |

The best low-budget method is `SHIFT-Budget`: +0.71 pp recall and -10.9% raw p95
against Frozen, at a slightly lower measured serving CPU. Full rebuild gains
2.20 pp but uses 35.1% more serving CPU than Frozen.

### CANDOR-Bench SIFT: sequential open-world growth

| Method | Recall@10 | p95 ms | Serving CPU s | Maint CPU s | Calls |
|---|---:|---:|---:|---:|---:|
| Quake-Cost | 0.9619 | 3.736 | 88.86 | 2.11 | 9 |
| Ada-IVF | 0.9615 | 4.136 | 92.29 | 3.01 | 9 |
| DeDrift | 0.9560 | 3.662 | 93.31 | 10.97 | 9 |
| SPFresh-LIRE | 0.9626 | 3.823 | 94.19 | 8.80 | 9 |
| SHIFT-Budget | 0.9806 | 6.121 | 119.57 | 0.00 | 0 |
| Frozen | 0.9806 | 6.162 | 119.62 | 0.00 | 0 |
| PeriodicLocal | 0.9809 | 6.171 | 124.52 | 2.44 | 4 |
| SHIFT-Arbitrate | 0.9948 | 10.267 | 196.88 | 0.00 | 0 |
| GrowthScan | 0.9948 | 10.273 | 196.96 | 0.00 | 0 |
| PeriodicFull | 0.9828 | 5.908 | 231.26 | 117.54 | 4 |

The CANDOR stream is diffuse: the eight most-updated lists cover only about
4-9% of the 100K inserts in a window. The SHIFT concentration gate therefore
correctly makes zero maintenance calls. `SHIFT-Budget` exactly matches Frozen
quality and cost. The only recall recovery comes from growing `nprobe`
(`GrowthScan` and `SHIFT-Arbitrate`), at +64.6% serving CPU. Full rebuild buys
0.22 pp recall for +93.3% CPU and does not reach the scan-only recall.

## Error and Performance Analysis

### 1. Live-set growth and churn require different actions

In S3 and CANDOR, the index is scanned at an approximately fixed fraction of a
growing live set. Local maintenance with a fixed number of lists cannot recover
the recall lost by that shrinking scan fraction. Growing `nprobe` does.

In S5 the live set is fixed. Scan growth has no recall benefit on SIFT and
GloVe. Here, local repair can reduce p95 or recover a small recall margin.

### 2. Write concentration is a usable, cheap gate

The monitor computes an O(K) histogram of list assignments for the current
write batch. The top-8 list share is:

| Workload | Top-8 write share | Interpretation |
|---|---:|---|
| SIFT S3 after drift | 0.265-0.295 | highly local; repair is actionable |
| SIFT S5 after drift | 0.144-0.170 | local enough; repair is actionable |
| GloVe S5 after drift | 0.120-0.140 | marginal; repair is actionable |
| CANDOR | 0.037-0.093 | diffuse; repair is not actionable |

The implemented rule is `top8_share >= max(0.10, 8/K)`. It makes zero calls on
CANDOR and 7 calls on SIFT/GloVe, without using labels or future information.
This is a concrete algorithmic improvement over the earlier fixed-region
monitor.

### 3. Predictive signals are weak and workload-dependent

Median Spearman correlation between the current signal and the next-window p95
change:

| Signal | SIFT S3 | SIFT S5 | GloVe S3 | GloVe S5 | CANDOR |
|---|---:|---:|---:|---:|---:|
| residual ratio | 0.364 | 0.227 | 0.136 | 0.164 | 0.095 |
| centroid drift | 0.291 | 0.255 | 0.127 | 0.209 | -0.964 |
| update top-8 share | 0.345 | 0.218 | 0.164 | 0.100 | -0.381 |
| composite risk | 0.264 | 0.236 | 0.155 | 0.109 | -0.476 |

The signs and magnitudes do not transport across datasets. We therefore do not
claim a learned predictor. The scheduler uses causal structural rules and a
concentration gate; the correlations are diagnostic evidence, not a learned
controller.

### 4. Monitoring and maintenance are small compared with search

For SIFT/GloVe, monitor CPU is roughly 0.05-0.07 s per 13-window stream, while
serving CPU is 100-600 s. Maintenance CPU is 1-10 s for local policies and
128-171 s for six full rebuilds. The dominant cost of a wrong decision is not
the monitor; it is the maintenance primitive and the extra scan width.

### 5. Immediate maintenance effects are mostly delayed

In CANDOR, no maintenance action improved the next-window p95. On GloVe S5,
`SHIFT` improved the next-window p95 in 47.1% of opportunities; on GloVe S3 it
improved 17.6%. On SIFT, the effect is mostly carried by scan width and is
visible only after several windows. This makes a one-step trigger controller
unreliable and argues for budgeted, multi-window decisions.

## Decision

The evidence supports a **conditional** answer:

> Adaptive maintenance is worth its cost only when the live set is not growing
> much and the write burst is spatially concentrated enough for a small set of
> partitions to cover it. Under insert-only growth, correcting the scan
> fraction is the cheaper action; under diffuse writes, neither local repair
> nor full rebuilding recovers quality efficiently.

This is a boundary result, not a universal SHIFT win. The earlier write-gate
conclusion survives: a write counter is necessary, but it is not sufficient.
The new concentration gate is the missing decision variable.

## SHIFT Optimization Ideas

1. **Two-action controller.** Estimate whether recall loss is caused by live
   growth or by partition drift: growth -> increase scan fraction or split
   lists; concentrated drift -> local reindex.
2. **Relative concentration threshold.** Use `top-B share` against `B/K`
   rather than an absolute constant. The present rule is `max(0.10, 8/K)`.
3. **Matched-budget stopping.** Stop local repair when the next predicted
   marginal recall gain per CPU second is below the marginal gain of one extra
   probe.
4. **Mixed granularity.** When writes are semi-diffuse, split the largest lists
   without full re-clustering; when they are diffuse and growth-dominated, do
   not rebuild.
5. **Warm-up control.** Ignore the first write window for local decisions; the
   query-temperature estimate and the concentration estimate are both noisy
   before two query windows have been observed.

## Limitations

- CANDOR-Bench was executed through a CANDOR-compatible protocol, not the
  official PyCANDY/C++ harness. The official CANDOR system's built-in
  algorithm timings are not claimed.
- SPFresh's official SPDK-dependent build was not used. LIRE is reproduced on
  the common IVF-Flat backend.
- DeDrift and Ada-IVF have no official released code found at the time of this
  run; their rows are paper-reproduced.
- CANDOR has one workload seed. Absolute p95 values are still sensitive to
  process scheduling; the stable CANDOR row uses one worker, but this remains a
  single-run measurement.
- The p95 values from SIFT/GloVe are measured in six-worker runs. CPU and recall
  are the primary evidence; p95 differences below about 5% should be treated as
  noise.

## Reproduction

```bash
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_sift.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_sift_s5.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_sift_baselines.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_glove.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_glove_s5.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_glove_baselines.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_candor_stable.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/candor_baselines_stable.yaml
.venv/bin/python -m shiftann.benchmarks.combine --root results/bench-v3 --out reports/data/bench-v3
.venv/bin/python -m pytest -q
```
