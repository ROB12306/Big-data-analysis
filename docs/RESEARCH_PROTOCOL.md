# SHIFT-ANN Research Protocol

Frozen: 2026-11-29, before the multi-seed final runs.

## Question

When is adaptive maintenance worth its cost in streaming vector search?

The treatment is the maintenance trigger. The maintenance primitive is fixed
inside a run. The policy pays for monitoring and extra query scanning from the
same CPU ledger as maintenance.

## Hypotheses

- **H1 (recoverable degradation).** Under aligned hotspot growth or churn,
  Frozen loses at least 2 recall points or increases p95 latency by at least
  15% relative to the initial checkpoint in at least 2 of 3 workload seeds.
- **H2 (maintenance leverage).** At least one scheduled maintenance point
  recovers 1 recall point or 10% p95 latency in at least 2 of 3 seeds.
- **H3 (decision value).** A causal fixed-region monitor plus observable
  latency/risk signals chooses fewer no-op maintenance calls and preserves
  quality relative to Clock. Correlation alone does not count.
- **H4 (budget).** At matched realized scheduler CPU, SHIFT has no higher
  recall shortfall or SLO violation rate than the best actually-run Clock and
  ScanOnly baseline across S3/S5 seeds. In S0/S2 it spends less CPU without
  losing quality.

## Data

- SIFT1M, 50k calibration, 650k initial live vectors, 120k future inserts,
  validation/test query pools kept separate. Final evaluation uses the test
  query pool and workload seeds 45-47.
- GloVe-1.2M is the cross-dataset check. Vectors are normalized and evaluated
  by inner product.
- S0: uniform inserts and queries.
- S2: query hotspot shift only, no inserts.
- S3: 50k cold writes before drift, then 70k hotspot inserts aligned with the
  query shift; the hotspot may contribute at most a small initial foothold.
- S5: fixed-size churn; inserts and deletes are equal each window.

## Workload Parameters

- 12 windows, 10k inserts per window, 1,200 online queries per window.
- Drift starts at window 6.
- 64 fixed monitoring regions.
- 512 IVF partitions; base `nprobe` selected on validation to the smallest
  value reaching Recall@10 >= 0.90 (observed SIFT value: 10).
- Search is single-threaded and pinned; exact live-set Top-10 is recomputed
  from the current live set at every checkpoint.

## Policies

- Frozen: no maintenance.
- Clock: maintenance every two windows.
- ScanOnly: double `nprobe`, no maintenance.
- UpdateGate: at the same two-window opportunities, maintains only when at
  least 10k updates arrived since the last call. It has no monitor cost.
- SHIFT-Maint: fixed-region weighted growth and residual risk at the same
  opportunities. This is the monitor ablation.
- SHIFT-Arbitrate: exploratory probe-based policy from the pilot. It is not part
  of the final-test claim.

## Metrics

- Recall@10 on a point-in-time held-out query panel.
- Mean and p95 query latency.
- Recall shortfall: sum of `max(0, 0.90 - recall)` in percentage points.
- SLO violation: recall below 0.90 or p95 above 1.2x the initial checkpoint.
- Maintenance CPU, monitoring CPU, probe CPU, extra online CPU, total CPU.
- Maintenance calls, structural actions, recovery windows, false triggers.

## Decision Gates

- **G1:** H1 passes on 2/3 seeds. If not, stress the data shift only within the
  pre-declared nprobe/insert range and record the boundary.
- **G2:** H2 passes on 2/3 seeds. If not, maintenance is not a viable action.
- **G3:** SHIFT must choose fewer no-op calls than Clock on S0/S2 without a
  material quality loss.
- **G4:** SHIFT must match or beat both Clock and ScanOnly at comparable
  scheduler CPU on S3/S5. A loss is reported as a negative boundary.

No result is removed because it is negative. The held-out query and seed
results are not used to retune thresholds.

## Statistical Plan

- Report every seed and every window.
- Pair by workload, seed, and window.
- Use median and seed range in the pilot; final claims use paired bootstrap
  95% intervals and Wilcoxon signed-rank tests where the sample size permits.
- Do not treat windows as independent samples when the claim is about
  workloads.

## Extension Protocol (2026-11-30)

The external-baseline extension is pre-declared here before final reporting.
It adds SIFT1M, GloVe-1.2M, and a CANDOR-compatible SIFT run under one common
IVF-Flat backend. Exact live-set Top-10 is recomputed at every checkpoint.

### Baselines

- DeDrift-Split (paper-reproduced): k largest + k2-k smallest lists, k2 local
  clusters, K held constant.
- SPFresh/LIRE (paper-reproduced): split oversized lists, merge undersized
  lists, reassign boundary vectors.
- Ada-IVF (paper-reproduced): per-list imbalance, centroid drift, read
  temperature, local reindex, global fallback.
- Quake cost-model split (paper-reproduced): per-list access-weighted scan cost.
- PeriodicFull: full k-means rebuild every two windows.
- PeriodicLocal: local reindex of the largest lists every two windows.
- GrowthScan: no maintenance; nprobe scaled by live-size growth.
- Frozen: no maintenance, fixed scan fraction.
- SHIFT: local repair gated by writes, structural risk, and write
  concentration.
- SHIFT-Budget: SHIFT with a carried CPU-token budget.
- SHIFT-Arbitrate: growth-scaled scanning plus budgeted local repair.

### Fairness rules

- `nprobe` is calibrated once per workload on validation queries and then
  scaled by `active_nlist / initial_nlist` for every method.
- All methods receive the same inserts/deletes in insert-then-delete order.
- Monitoring CPU is charged to every method that exposes a monitor; Frozen
  reports diagnostic-statistics CPU separately and pays zero for monitoring.
- Serving CPU includes update + online query + monitor + maintenance. Evaluation
  CPU is reported separately and excluded from serving.
- A method is never labelled official unless its official implementation was
  executed.

### Decision rule added

The earlier fixed-region monitor is not the final signal. The extension tests a
causal list-level write histogram. Local repair is admitted only when

```
top8_share >= max(0.10, 8 / nlist_active)
```

and the write/churn gate is open. This threshold is relative to the uniform
coverage `8 / nlist_active`; it is not tuned on held-out test labels.

### Analysis

- Pair by workload, seed, and window against Frozen.
- Report medians and seed ranges; do not rank p95 differences below the
  measurement noise across separate process pools.
- Report Spearman correlations between current causal signals and next-window
  p95/recall changes, but do not promote correlation to a decision advantage.
- Analyse immediate maintenance effects separately from cumulative workload
  effects.

