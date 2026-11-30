# SHIFT-ANN Go / No-Go Record

Final held-out evidence: `results/final-test`  
Queries: test pool  
Seeds: 45, 46, 47  
Date: 2026-11-29

## G1: Is there recoverable degradation?

**PASS.** Frozen maximum p95 increases by 46.4%, 42.9%, and 49.5% on S3 and
30.8%, 30.7%, and 36.1% on S5. Recall remains 0.895–0.907 in those seeds.
The degradation is a tail-latency and partition-pressure problem, not a recall
collapse.

## G2: Does maintenance recover it?

**PASS.** The period-2 Clock reduces median S3 p95 from 0.8963 ms to 0.8237 ms
and S5 p95 from 0.8542 ms to 0.7878 ms. Six calls per 12-window stream give the
strongest simple tail-latency baseline in these tests.

## G3: Does the query-aware monitor add decision value?

**NO-GO.** On S3, SHIFT-Maint changes p95 by -0.65% versus Clock but adds
0.146 s of monitor CPU. On S5, it changes p95 by +1.65% and adds 0.116 s. On S2
it makes zero calls but adds 0.003 s of monitor work and is no better than
write-gated maintenance. The monitor does not improve the decision enough to
justify its cost.

## G4: Does write-gated maintenance dominate the clock?

**PASS on the measured frontier.** UpdateGate (period 2, one-window write
threshold) makes the same six calls as Clock in S3/S5, with p95 changes of
+0.30% / +0.02% and no additional overhead. In S2 it makes zero calls and saves
1.07 s while preserving recall and median p95. This is the strongest simple
policy in the tested regime.

The final-checkpoint full rebuild reference costs 2.25–2.55 CPU-seconds and
recovers recall to 0.91–0.93. It remains slightly better than incremental
maintenance on S5 tail latency, so the correct statement is that the 4-window
write gate captures most of the online scheduling gain at much lower operational
complexity, not that it replaces a full rebuild as an upper bound.

## Decision

The positive result is **write-gated periodic maintenance**, not a fixed-region
query monitor. The final claim is:

> Adaptive maintenance is worth its cost when the stream actually writes into
> the index. Query-only movement does not require maintenance. At this scale,
> a write counter is a stronger and cheaper decision signal than a
> topology-invariant query monitor.

The original SHIFT-Gate is not promoted to the final method. It remains a
negative/boundary result and a useful ablation.

## 2026-11-30 Revision after external baselines and three-benchmark study

This revision does not delete the earlier SIFT1M conclusion. It narrows it.
The new evidence is `docs/BENCHMARK_EXTENSION.md`,
`reports/data/bench-v3/`, and the corrected S5 runs.

### G1: Recoverable degradation

**PASS with a workload qualifier.** SIFT/GloVe S3 and S5 degrade in tail
latency or recall, but the mechanism differs. Under S3/CANDOR growth, the
scanned fraction of the live set shrinks; under S5 churn, the live size is
fixed and partition skew is the relevant pressure.

### G2: Maintenance leverage

**PARTIAL.** Local maintenance recovers about +1.04 pp recall and -6.2% p95 on
SIFT S5 at roughly Frozen CPU. It recovers +0.71 pp recall and -10.9% raw p95
on GloVe S5. It does not recover S3/CANDOR recall; scan width does. Full
rebuilding buys 0.2-2.2 pp additional recall but costs 35-115% more serving CPU.

### G3: Low-cost signal

**PASS only as a gate, not as a predictor.** The top-8 write-list share
separates local from diffuse writes without labels. The benchmark rule
`top8_share >= max(0.10, 8/K)` makes 7 local repairs on SIFT/GloVe and zero on
CANDOR. Correlation between current signals and next-window p95 change is only
0.10-0.36 across SIFT/GloVe and is negative on CANDOR. A learned one-step
predictor is not supported.

### G4: Matched CPU / external baselines

**NO universal win.** GrowthScan is Pareto-competitive on S3, SHIFT-Budget is
the best low-budget method on S5, and scan-only is the only method that recovers
CANDOR recall. Official-contract limitations apply: SPFresh/DeDrift/Ada-IVF are
paper-reproduced, and CANDOR is a compatible protocol rather than the official
harness.

### Revised decision

**GO for a boundary-framed paper; NO-GO for a universal "SHIFT beats periodic"
claim.**

The defensible thesis is:

> Adaptive maintenance is worth its cost only when writes are spatially
> concentrated and the live set is not growing enough to require a scan-fraction
> correction. A write counter is necessary, but a concentration gate is the
> missing decision variable.

The next method step is a two-action controller that chooses between local
repair and scan-width growth using the write-concentration histogram and the
live-set growth rate, under one CPU budget.

## 2026-11-30 Router Update

A three-way controller (`SHIFT-Router`) was implemented and tested. It adds
refined split as a third action and routes using write concentration, live-set
growth, query shift and partition imbalance. It is evaluated in
`docs/SHIFT_ROUTER_V8.md` and `reports/data/bench-v8/`.

- **Positive:** recall gains over Frozen on every tested scenario: +1.49 pp
  SIFT S3, +1.04 pp SIFT S5, +1.40 pp GloVe S3, +0.61 pp GloVe S5, +2.44 pp
  CANDOR (paired medians).
- **Cost:** +10.6% / +12.1% / +6.9% / +0.3% / +59.7% serving CPU respectively.
  p95 rises on S3 and CANDOR; GloVe S5 is the only scenario with lower p95.
- **Quake diagnosis:** cost-model split alone is insufficient. Adding
  neighborhood refinement helps GloVe S5 and CANDOR but still loses recall on
  SIFT. Exact/quantile radius early stopping did not reduce scanned lists.
  A geometric APS reproduction did terminate early (6.35 vs 9.15 lists) but
  was over-confident: a 90% internal target produced 85.7% observed recall;
  97% and 99% targets produced 88.4% and 89.4%. It needs calibration.
  A 99.5% target still lost 0.63 pp recall; a 100% target matched recall but
  scanned almost all lists and added estimator overhead. APS is a negative
  result on this backend.
- **CANDOR scan cap:** capping the router's growth multiplier at 1.5 trades
  0.6 pp recall for a 13% p95 and 11% CPU reduction relative to the 1.8x cap:
  0.9805 recall, 6.409 ms p95, 128.33 s CPU.
- **Decision:** GO for `SHIFT-Router` as a boundary-aware controller, not as a
  universal latency winner. NO-GO for the claim that a Quake-style split alone
  explains Quake's performance.

### Quake multi-query execution

On identical index and nprobe, grouping queries by partition is 5.18x faster
on SIFT1M (650K, nprobe 10) and 6.78x faster on GloVe (850K, nprobe 48).
SIFT has zero distance mismatches and five equal-distance ID ties; GloVe has
zero result mismatches. This is a separate throughput result, not a P95 claim.

The frontier is more important than the raw speedup:

- SIFT: per-query nprobe 10 = 0.9107 recall / 2.587 s; grouped nprobe 48 =
  0.9980 / 2.000 s.
- GloVe: per-query nprobe 48 = 0.9303 / 13.158 s; grouped nprobe 128 =
  0.9763 / 5.083 s.

At an equal or lower batch CPU budget, grouped execution can buy 4.6-8.7 pp
more recall. This changes the maintenance-vs-scan tradeoff and motivates the
next dynamic-stream batch experiment. It is not yet a claim about drift.

### Dynamic batch-mode result

On held-out seed 48 dynamic streams, grouped high-nprobe beats per-query base on
recall, total CPU and QPS simultaneously:

- SIFT S3: 0.9074 -> 0.9959 recall, 56.20 -> 41.79 s total CPU, 391 -> 571 QPS.
- SIFT S5: 0.9056 -> 0.9963, 54.32 -> 41.42 s, 416 -> 601 QPS.
- GloVe S3: 0.8618 -> 0.9537, 235.55 -> 96.48 s, 84 -> 222 QPS.
- GloVe S5: 0.8640 -> 0.9535, 224.97 -> 93.67 s, 88 -> 233 QPS.

Adding Router maintenance to grouped high changes no recall and costs only
0.008-0.022 s. Therefore the original maintenance question is
deployment-conditional: batch throughput mode is dominated by execution and
scan width, while per-query P95 mode is where maintenance/scan control matters.
This is the strongest current research finding.

The batch result replicates on seeds 45-47 and CANDOR. SIFT S3/S5 grouped high
reaches 0.9968/0.9969 recall at 128.6/126.5 s total CPU versus 0.9006/0.8987 at
179.8/166.9 s for per-query base. GloVe S3/S5 reaches 0.9529/0.9528 at 286/283 s
versus 0.8610/0.8601 at 681/687 s. CANDOR reaches 0.9957 at 45.0 s versus
0.9572 at 65.4 s.

S1/S2 boundary checks also pass. SIFT S1: 0.9236 -> 0.9974, CPU 159.62 ->
132.17 s. SIFT S2: 0.8966 -> 0.9952, CPU 136.16 -> 104.70 s. GloVe S1:
0.9307 -> 0.9791, CPU 715.04 -> 295.01 s. GloVe S2: 0.9111 -> 0.9715, CPU
651.81 -> 262.09 s. CANDOR seed 48: 0.9512 -> 0.9947, CPU 64.90 -> 45.56 s.
The batch conclusion now covers S1/S2/S3/S5 and CANDOR.

Targeted sweep: the minimum grouped nprobe for **mean** Recall@10 >= 0.99 is
48 on SIFT, 48 on CANDOR, and 256 on GloVe. For a **worst-window** target,
GloVe needs 384; nprobe 256 dips to 0.982/0.983 after drift. GloVe 128/160 is
0.9537/0.9705 and is not a 0.99-target solution. GloVe 384 uses 242.1 s search
CPU (row merge) versus 664.3 s for per-query base.

S1/S2 target sweep: SIFT S1/S2 need nprobe 40; GloVe S1 needs 192 and GloVe
S2 needs 256. The minimum probe is workload-dependent, so a fixed GQ-high is a
baseline, not a tuned deployment policy.

Maintenance cannot replace missing probes in batch mode. GQ-low SIFT S3/S5 is
0.9878/0.9876 and GloVe S3/S5 is 0.9537/0.9535; adding Router maintenance
changes no recall and costs only 0.008-0.023 s. The target-aware nprobe is
necessary.

Execution and granularity update: vectorising the grouped top-k merge cuts
search CPU by 16-29% at unchanged recall. Charging update plus search, only
SIFT S3 keeps a granularity win: nlist 1024/nprobe 80 is 109.63 s total versus
123.99 s for 512/64 (-11.6%). SIFT S5 stays at 512/48 (104.98 s), CANDOR at
512/64 (88.59 s), and GloVe at 512/384. CANDOR 1024/80 saves 9.4% search CPU
but raises insert-assignment CPU from 41.96 to 52.25 s, so total CPU is 6.7%
worse. This is the current deployment boundary.

Multi-seed batch check: SIFT S3 GQ-target is 113.88 s total versus 185.65 s
for PQ-base (-38.7%); S5 is 109.92 versus 163.33 s (-32.7%); CANDOR is 98.73
versus 145.47 s (-32.1%). Maintenance costs at most 0.092 s across three seeds
and changes no recall. Execution plus probe width remains the binding action.

Official Quake APS (SIFT S3, seed 48, frozen index): target 0.90 gives 0.9318
recall at 12.5 partitions; target 0.99 gives 0.9911 mean / 0.9867 min at 28.7
partitions, 4.70 s CPU. Fixed 48 gives 0.9947 / 0.989 at 48 partitions, 6.40 s.
APS 0.99 saves 27% CPU but does not guarantee the worst-window 99% target.
This confirms on Quake's own code that APS is a 90%-class controller.

Official Quake APS on GloVe S3: target 0.99 scans 48.2 partitions but reaches
only 0.826 mean / 0.744 minimum; fixed 256 reaches 0.986 / 0.980 at 256
partitions. The geometric model under-scans high-dimensional GloVe by roughly
5x. APS is not a general 99% controller; GloVe needs target-aware fixed width.

Official Quake maintenance, S3, APS 0.99: 23 splits, nlist 512 -> 535, 5.17 s
maintenance CPU. Recall changes +0.03 pp mean / -0.07 pp minimum; total CPU
4.70 -> 9.73 s (+107%), p95 5.83 -> 6.06 ms. S5: 19 splits, 3.61 s, recall
+0.20 pp mean / +0.10 pp minimum (minimum still 0.985), total CPU 4.46 ->
8.14 s (+83%). At 1M, even Quake's own maintenance is not worth its CPU under
a 99% SLO.

Official Quake APS on CANDOR: 0.99 target gives 0.9876 / 0.980 at 26.6
partitions; fixed 48 gives 0.9962 / 0.990. It is a tail miss, not a GloVe-style
under-scan. CANDOR maintenance: 43 splits, 6.39 s; APS 0.99 +0.02 pp mean /
-0.20 pp min at +471% CPU; fixed 48 +0.09 pp mean / +0.40 pp min at +333% CPU.
On seed 45 fixed 48 does not improve the minimum (0.994 to 0.994) and mean
drops 0.05 pp at +343% CPU; on seed 46 it changes +0.09 pp mean / -0.20 pp
minimum at +414% CPU. Across seeds 45/46/48 only seed 48 improves the
fixed-probe minimum. The gain is seed-dependent and not a reliable 99% fix.

GloVe maintenance: S3/S5 perform 48/38 splits and add 7.38/5.36 s. APS 0.99
mean recall improves only 1.3-1.6 pp and the minimum stays 0.752-0.754; fixed
256 does not improve and its minimum drops 0.6-1.0 pp. Total CPU rises 1.3-4.2x.
Maintenance cannot recover the candidates APS never scans.

10M static pilot (`bench-v33-sift10m*`, official Quake, 200 queries):
nlist 1024/64 is 0.9965 / 39.4 ms / 5.60 s versus 512/32 at 0.9910 / 39.5 ms /
5.73 s; nlist 2048/128 is 0.9975 / 37.6 ms / 5.55 s; nlist 2048 APS 0.99 is
0.9965 / 33.9 ms / 3.11 s. Finer partitions win at 10M, so the 1M "2048 loses"
result is a small-scale artifact. The pilot is static; it does not test
maintenance under drift.

10M dynamic growth (`bench-v34-sift10m-dynamic-maint`): initial 9M, eight
windows of 100k hotspot inserts, nlist 1024, 171 splits, 163.12 s maintenance
CPU. APS 0.99 total CPU 13.37 -> 176.32 s (13.2x), recall 0.99625/0.993 ->
0.99413/0.991. Fixed 64 total CPU 22.11 -> 182.39 s (8.2x), no gain. At 10M,
maintenance is 8-28x total CPU for zero or negative recall benefit.

### Held-out seed 48

The thresholds were frozen and seed 48 was used once, outside the tuning seeds:

- SIFT S3: +1.45 pp recall, +7.7% p95, +11.3% CPU.
- SIFT S5: +0.84 pp recall, -7.8% p95, +5.9% CPU.
- GloVe S3: +1.45 pp recall, +4.7% p95, +7.5% CPU.
- GloVe S5: +0.87 pp recall, -20.6% p95, -15.3% CPU.

This passes the held-out direction check. CANDOR seed 48 was not run.

### Closed-loop recall monitoring

A fixed validation monitor was not representative: it reported 0.92-0.95
recall while drifted GloVe evaluation recall was 0.77-0.89. Monitoring the
current online query sample is representative, and an exact 0.90 target reached
0.9390 SIFT S3 and 0.9009 GloVe S3. The cost is prohibitive: serving CPU rises
from 98.1 to 199.6 s on SIFT S3 and from 306.5 to 672.4 s on GloVe S3. A 0.88
target lowers the cost but still loses to the open-loop router. Exact label
monitoring is valid but not efficient enough for the main method.

Monitoring every third window cuts monitor CPU by about 3x, but does not change
the conclusion. SIFT S3 every-3 target 0.90 is 0.9315 recall / 6.61 ms /
152.96 s versus Router 0.9098 / 4.47 ms / 112.95 s. GloVe S3 every-3 target
0.88 is 0.8782 / 17.75 ms / 475.37 s versus Router 0.8434 / 13.14 ms /
333.87 s. Use exact monitoring only under a strict recall SLO with latency
slack.

