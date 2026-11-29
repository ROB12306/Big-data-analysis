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

