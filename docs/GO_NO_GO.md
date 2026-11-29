# SHIFT-ANN Go / No-Go Record

Final held-out evidence: `results/final-test`  
Queries: test pool  
Seeds: 45, 46, 47  
Date: 2026-11-29

## G1: Is there recoverable degradation?

**PASS.** Frozen maximum p95 increases by 47.9%, 48.0%, and 53.3% on S3 and
28.6%, 33.3%, and 35.8% on S5. Recall remains 0.896–0.907 in those seeds.
The degradation is a tail-latency and partition-pressure problem, not a recall
collapse.

## G2: Does maintenance recover it?

**PASS.** Clock's median p95 is 0.9245 ms on S3 versus Frozen's 0.9404 ms and
0.8702 ms on S5 versus 0.8976 ms. The three-call cadence reduces the worst-case
checkpoint tail by roughly 17–23% in the tested streams.

## G3: Does the query-aware monitor add decision value?

**NO-GO.** On S3, SHIFT-Maint changes p95 by -0.66% versus Clock but adds 0.146 s
of monitor CPU. On S5, it changes p95 by +0.85% and adds 0.136 s. On S2 it adds
0.125 s and changes p95 by +1.74% versus Clock. The monitor does not improve the
decision enough to justify its cost.

## G4: Does write-gated maintenance dominate the clock?

**PASS on the measured frontier.** UpdateGate makes the same three calls as
Clock in S3/S5 and saves 0.025 s / 0.022 s of total overhead with p95 changes of
+0.21% / -0.56%. In S2 it makes zero calls and saves 0.814 s while preserving
recall and median p95. This is the strongest simple policy.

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

