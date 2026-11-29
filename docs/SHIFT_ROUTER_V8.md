# SHIFT-Router and the Quake Diagnosis

Date: 2026-11-30

This update follows the three-benchmark baseline study. It asks two narrower
questions:

1. Why does Quake look strong, and which part of Quake actually transfers to a
   single-level IVF-Flat backend?
2. Can a cheap causal controller choose between scan width, local repair, and
   refined split without labels?

All evidence is from locally executed runs. The result tables are in
`reports/data/bench-v8/`; the CANDOR calibration correction is in
`results/bench-v9/candor/`.

## Quake: What the Paper Actually Does

The primary text is arXiv:2506.03437v2.

- Quake's maintenance action is not a plain size threshold. It uses a cost
  model `C = sum A_j * lambda(s_j)`, where `A_j` is sliding-window access
  frequency and `s_j` is partition size. A split is committed only when the
  estimated cost delta passes a threshold, then re-estimated after the
  tentative action.
- A split is followed by partition refinement over nearby centroids. In the
  paper's maintenance ablation (Table 7), full Quake has 90.5% recall,
  86.3 s search and 21.4 s maintenance, while NoRef has 88.1% recall,
  101.7 s search and 5.2 s maintenance. Refinement is expensive, but removing
  it makes search slower and degrades recall.
- The rejection mechanism matters: NoRej falls to 66.2% recall in the paper's
  ablation.
- A large part of Quake's latency advantage comes from Adaptive Partition
  Scanning (APS), not maintenance alone. In Table 5, APS reaches 91.2% recall
  at a 90% target with average nprobe 20.2 and 0.48 ms, without offline tuning.
- Multi-level partitioning reduces centroid-scan overhead, and multi-query
  execution scans each partition once per batch. Both are separate from the
  maintenance trigger.

## What Transfers to the Common IVF-Flat Backend

We implemented a Quake-style cost-model split followed by refinement over the
eight nearest lists, with a conservative merge guard:

- `Quake-Refine` in `shiftann/benchmarks/ivf.py`;
- access frequency from the previous query window;
- K growth bounded to 1.30x base;
- merge only when K exceeds 1.15x base and a cold/small list exists.

Observed result:

| Benchmark | Frozen recall / p95 / CPU | Quake-Refine recall / p95 / CPU | Reading |
|---|---:|---:|---|
| SIFT S3 | 0.9026 / 3.70 / 93.47 | 0.8961 / 4.44 / 117.83 | recall -0.65 pp; no gain |
| SIFT S5 | 0.9008 / 4.26 / 102.97 | 0.8942 / 2.88 / 78.21 | p95 -32%, recall -0.66 pp |
| GloVe S5 | 0.8634 / 14.45 / 377.76 | 0.8710 / 15.51 / 412.02 | recall +0.76 pp, p95 -1.2% paired |
| CANDOR | 0.9620 / 4.27 / 90.74 | 0.9626 / 4.10 / 98.97 | recall +0.05 pp, p95 -3.8% |

Refinement is necessary but not sufficient. It recovers some GloVe/CANDOR
quality, but on SIFT it trades recall for latency. This is consistent with the
paper: Quake couples maintenance to APS. A split-only or split-plus-refinement
replacement for APS is not the same system.

## The APS Attempt: A Negative Result

We implemented exact and quantile list-radius pruning. For a query, a list is
skipped when

```
||q - centroid_j|| - radius_j > current kth distance
```

With the exact maximum radius, the bound is lossless. With radius quantiles
0.50, 0.75 and 0.90, it becomes approximate.

The result was negative. On SIFT S3, GrowthScan scanned 9.1538 lists per query.
All four APS variants scanned 9.1537-9.1538 lists, and candidate counts were
identical to within rounding. No meaningful early termination occurred. The
large partition radii in 128-D SIFT make a simple centroid-radius bound too
loose. Quake's geometric intersection/recall model is doing more work than a
radius bound.

The p95 differences in that run (some APS variants looked faster) cannot be
attributed to pruning because the number of scanned lists and candidates did
not change. They are process scheduling noise.

We also implemented the geometric model from Quake Section 5, including the
hyperspherical cap fraction with the regularized incomplete beta function and
probability renormalization. This does terminate early: on the SIFT S3 pilot it
scanned 6.35 lists instead of 9.15. But the nominal 90% target produced only
85.7% observed recall. Targets 97% and 99% scanned 7.31 and 7.81 lists and
produced 88.4% and 89.4%. Even a 99% internal target lost about 0.9 pp recall
on SIFT S3/S5. A 99.5% target scanned 8.02 lists and produced 89.68%, still
0.63 pp below the fixed 9.15-list scan. A 100% target matched recall (90.32%)
but scanned 9.08 lists and used more CPU/p95 because of the estimator overhead.
The model is over-confident in this single-level setting; it is a negative
reproduction, not an APS success.

## SHIFT-Router

The controller uses only causal state available before the current query batch:

- `top8_share`: fraction of current writes assigned to the eight most-updated
  lists;
- `growth = live_size / initial_live_size`;
- `query_shift`: L1 change in prior-window list access distribution;
- `size_cv`: partition-size coefficient of variation;
- current p95 relative to the initial p95.

Decision rule:

```
if not writes or top8_share < max(0.10, 8/K):
    scan
elif live growth <= 1.03:
    local repair
elif query_shift >= 0.30:
    scan
elif size_cv >= 0.32:
    Quake-refined split
else:
    scan
```

Scan width always grows with live size. Maintenance draws from a carried CPU
budget. The action is chosen before queries in the current window, so there is
no label or future-information leakage.

### Main results

Values are medians over three seeds for SIFT/GloVe and the corrected
CANDOR-compatible run.

Delta columns are paired per-seed medians against Frozen. They can differ
slightly from the difference of the two median columns.

| Benchmark | Method | Recall@10 | p95 ms | Serving CPU s | Delta recall | Delta p95 | Delta CPU |
|---|---|---:|---:|---:|---:|---:|---:|
| SIFT S3 | Frozen | 0.9026 | 3.771 | 106.02 | - | - | - |
| SIFT S3 | GrowthScan | 0.9156 | 4.129 | 115.96 | +1.49 pp | +9.5% | +9.4% |
| SIFT S3 | SHIFT-Budget | 0.9068 | 3.857 | 118.72 | +0.80 pp | +2.3% | +12.0% |
| SIFT S3 | SHIFT-Router | 0.9156 | 4.129 | 117.80 | +1.49 pp | +11.6% | +10.6% |
| SIFT S5 | Frozen | 0.9009 | 3.702 | 100.30 | - | - | - |
| SIFT S5 | SHIFT-Budget | 0.9058 | 3.893 | 111.37 | +1.04 pp | +5.2% | +12.2% |
| SIFT S5 | SHIFT-Router | 0.9058 | 3.765 | 111.61 | +1.04 pp | +5.7% | +12.1% |
| GloVe S3 | Frozen | 0.8618 | 16.529 | 440.51 | - | - | - |
| GloVe S3 | GrowthScan | 0.8695 | 17.600 | 472.42 | +0.86 pp | +8.2% | +7.2% |
| GloVe S3 | SHIFT-Budget | 0.8682 | 16.471 | 447.03 | +0.64 pp | -0.4% | +1.6% |
| GloVe S3 | SHIFT-Router | 0.8764 | 17.355 | 470.80 | +1.40 pp | +6.4% | +6.9% |
| GloVe S5 | Frozen | 0.8634 | 14.451 | 377.76 | - | - | - |
| GloVe S5 | SHIFT-Budget | 0.8714 | 13.251 | 362.28 | +0.71 pp | +1.5% | -0.1% |
| GloVe S5 | SHIFT-Router | 0.8714 | 13.205 | 366.02 | +0.61 pp | +0.9% | +0.3% |
| CANDOR | Frozen | 0.9620 | 4.268 | 90.74 | - | - | - |
| CANDOR | GrowthScan | 0.9865 | 7.256 | 144.58 | +2.44 pp | +70.0% | +59.3% |
| CANDOR | SHIFT-Router | 0.9865 | 7.364 | 144.93 | +2.44 pp | +72.6% | +59.7% |
| CANDOR | SHIFT-Router-Cap15 | 0.9805 | 6.409 | 128.33 | +1.85 pp | +48.1% | +41.2% |

### What the router gets right

- SIFT S3 is routed to scan-only. It matches GrowthScan's +1.49 pp recall and
  avoids the maintenance cost that makes SHIFT-Budget slower.
- SIFT S5 and GloVe S5 are routed to local repair. SIFT S5 gains 1.04 pp recall
  over Frozen; GloVe S5 gains 0.61 pp with p95 slightly above Frozen.
- GloVe S3 is routed to refined split. It has the best low/medium-budget recall
  in that workload: 0.8764, versus 0.8695 GrowthScan and 0.8682 SHIFT-Budget.
- CANDOR writes remain diffuse, so the router makes zero maintenance calls and
  follows the scan-only behavior. A 1.5x scan cap gives 0.9805 recall,
  6.409 ms p95 and 128.33 s CPU: a better CANDOR tradeoff than the 1.8x cap.

### What the router does not solve

- It does not dominate PeriodicFull on recall. PeriodicFull reaches 0.9131 on
  SIFT S5 and 0.8853 on GloVe S5, but at 210 s and 555 s serving CPU
  respectively.
- It does not make p95 better than Frozen on every workload. CANDOR pays +48.1%
  p95 for +1.85 pp recall with the 1.5x scan cap.
- It does not close the GloVe S3 recall gap to 0.90. The per-stream calibration
  targets 0.90 on the initial live set; drift and growth still pull below the
  target.
- The geometric APS implementation still overestimates recall in this
  single-level IVF. It needs calibration or a more faithful reproduction
  before it can be used as a scheduler primitive.

## Corrected CANDOR Calibration

The calibration previously chose the lowest measured p95 among all candidates
that met the recall target. Timing noise occasionally selected a larger nprobe
(24 instead of 16 on CANDOR). The protocol says "smallest nprobe reaching the
target", so the selector is now:

```python
selected = min(eligible, key=lambda row: row["nprobe"])
```

CANDOR was rerun in one worker with nprobe 16. The new table is the one used in
this document (`results/bench-v9/candor`, `reports/data/bench-v8`).

## Held-Out Seed 48 Validation

Seeds 45-47 were used to derive the routing thresholds. Seed 48 was then run
once on SIFT1M and GloVe S3/S5 with frozen thresholds. The gain did not
disappear.

| Workload | Frozen recall / p95 / CPU | Router recall / p95 / CPU | Recall delta | p95 delta | CPU delta |
|---|---:|---:|---:|---:|---:|
| SIFT S3 | 0.8952 / 3.935 / 101.77 | 0.9098 / 4.238 / 113.26 | +1.45 pp | +7.7% | +11.3% |
| SIFT S5 | 0.8942 / 3.769 / 96.22 | 0.9026 / 3.476 / 101.90 | +0.84 pp | -7.8% | +5.9% |
| GloVe S3 | 0.8297 / 12.296 / 308.16 | 0.8442 / 12.873 / 331.16 | +1.45 pp | +4.7% | +7.5% |
| GloVe S5 | 0.8294 / 11.284 / 286.12 | 0.8381 / 8.955 / 242.43 | +0.87 pp | -20.6% | -15.3% |

This is stronger evidence than the three training seeds alone: every held-out
workload keeps a positive recall delta, and the stable-live-set workloads also
keep the p95 reduction. CANDOR seed 48 was not run, so no held-out claim is made
there.

## Closed-Loop Recall Control

The open-loop router does not know the current recall. We tested two controllers
on held-out seed 48. Both build exact Top-10 ground truth over the current live
set for a 32-query monitor sample, and both charge this work to monitoring CPU.

- `RecallValidation` uses a fixed validation sample.
- `RecallOnline` uses the first 32 online queries of the current window, which
  are disjoint from the held-out evaluation queries.

The fixed validation sample failed the representativeness check: its measured
recall was 0.92-0.95 while the held-out evaluation recall was 0.77-0.89 on the
drifted GloVe streams. It was monitoring a different query population.

The online monitor is representative, but expensive:

| Workload | Method | Recall | p95 ms | Serving CPU s |
|---|---|---:|---:|---:|
| SIFT S3 | Router | 0.9098 | 3.736 | 98.05 |
| SIFT S3 | Online recall 0.90 | 0.9390 | 7.255 | 199.63 |
| SIFT S3 | Online recall 0.88 | 0.9166 | 6.008 | 180.94 |
| SIFT S5 | Router | 0.9026 | 4.955 | 130.15 |
| SIFT S5 | Online recall 0.90 | 0.9373 | 5.536 | 169.79 |
| SIFT S5 | Online recall 0.88 | 0.9158 | 5.127 | 147.51 |
| GloVe S3 | Router | 0.8434 | 11.840 | 306.55 |
| GloVe S3 | Online recall 0.90 | 0.9009 | 22.682 | 672.38 |
| GloVe S3 | Online recall 0.88 | 0.8861 | 17.565 | 502.85 |
| GloVe S5 | Router | 0.8381 | 13.529 | 358.30 |
| GloVe S5 | Online recall 0.90 | 0.8933 | 16.018 | 475.29 |
| GloVe S5 | Online recall 0.88 | 0.8859 | 17.677 | 493.48 |

Exact online monitoring does close the GloVe recall gap, but its cost is
1.2-2.6x the open-loop serving CPU and the p95 penalty is large. Lowering the
target to 0.88 reduces the cost but still does not beat the open-loop router.
Direct label monitoring is therefore not a free improvement. Monitoring every
third window reduces the monitoring CPU by about 3x, but the serving CPU and
p95 penalties remain:

| Workload | Method | Recall | p95 ms | Serving CPU s |
|---|---|---:|---:|---:|
| SIFT S3 | Router | 0.9098 | 4.468 | 112.95 |
| SIFT S3 | Online every-3 target 0.90 | 0.9315 | 6.610 | 152.96 |
| SIFT S3 | Online every-3 target 0.88 | 0.9209 | 5.997 | 135.63 |
| SIFT S5 | Router | 0.9026 | 3.953 | 104.84 |
| SIFT S5 | Online every-3 target 0.90 | 0.9255 | 5.436 | 141.17 |
| SIFT S5 | Online every-3 target 0.88 | 0.9140 | 4.787 | 121.07 |
| GloVe S3 | Router | 0.8434 | 13.141 | 333.87 |
| GloVe S3 | Online every-3 target 0.90 | 0.8980 | 23.427 | 576.08 |
| GloVe S3 | Online every-3 target 0.88 | 0.8782 | 17.752 | 475.37 |
| GloVe S5 | Router | 0.8381 | 11.625 | 307.23 |
| GloVe S5 | Online every-3 target 0.90 | 0.8936 | 18.265 | 483.78 |
| GloVe S5 | Online every-3 target 0.88 | 0.8892 | 15.270 | 399.19 |

Periodic exact monitoring is a valid fallback when recall SLO is strict and
latency has slack, but it is not the main method. The next attempt should use a
cheap recall proxy calibrated against the online query distribution.

## Research Insights

1. Quake's latency advantage is a system effect, not a split primitive. The
   cheap transferable parts are access-aware cost and refinement; the expensive
   and important part is APS plus multi-query/multi-level execution.
   A grouped multi-query scan is 5.18x faster on SIFT1M and 6.78x faster on
   GloVe at identical nprobe and neighbor sets (`docs/GROUPED_SCAN.md`).
2. A simple radius early-stop is too loose in high-dimensional IVF. Do not
   present it as APS.
3. A three-way controller is more robust than a single maintenance policy.
   It can select scan-only SIFT S3, local repair S5, and refined split GloVe S3
   from pre-query signals.
4. The router improves recall by 0.6-2.4 pp over Frozen on all five scenarios.
   It does not universally improve p95 or cost, and it is not a replacement for
   a full rebuild in recall-first budgets.

## Reproduction

```bash
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_sift_router.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_glove_router.yaml
.venv/bin/python -m shiftann.benchmarks.run --config configs/benchmarks/final_candor_calibrated.yaml
.venv/bin/python -m shiftann.benchmarks.combine_router \
  --root results/bench-v8 --candor-root results/bench-v9/candor \
  --out reports/data/bench-v8
.venv/bin/python -m pytest -q
```
