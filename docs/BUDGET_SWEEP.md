# Clock Budget Sweep

**Correction (2026-11-30):** The S5 table below predates the corrected
insert-then-delete event order. Do not cite its S5 absolute values. The S2 and
S3 rows are unaffected by the ordering bug. Corrected S5 results are in
`reports/data/bench-v3/` and `docs/BENCHMARK_EXTENSION.md`.

The final test uses the test query pool and workload seeds 45–47. All rows use
the same maintenance primitive and nprobe=10. "Calls" is the number of
maintenance calls per 12-window stream.

| Scenario | Period | Calls | Median Recall@10 | Median p95 (ms) | Median maintenance CPU (s) |
|---|---:|---:|---:|---:|---:|
| S2 | 2 | 6 | 0.9069 | 0.7700 | 0.7970 |
| S2 | 4 | 3 | 0.9068 | 0.7823 | 0.8112 |
| S2 | 8 | 1 | 0.9065 | 0.7783 | 0.7938 |
| S3 | 2 | 6 | 0.9292 | 0.8518 | 2.6825 |
| S3 | 4 | 3 | 0.9292 | 0.9245 | 2.5731 |
| S3 | 8 | 1 | 0.9309 | 0.9017 | 1.6206 |
| S5 | 2 | 6 | 0.9250 | 0.8193 | 2.1404 |
| S5 | 4 | 3 | 0.9255 | 0.8702 | 1.8865 |
| S5 | 8 | 1 | 0.9254 | 0.8764 | 1.1119 |

## Reading

- S2 does not need maintenance at any cadence. Clock spends 0.79–0.81 s and
  does not improve recall or median p95.
- On S3 the 6-call cadence gives the best median p95 at only a small extra
  maintenance cost relative to the 3-call cadence. The 3-call Clock is therefore
  not the strongest matched-cost baseline.
- On S5 more frequent maintenance improves p95 monotonically, with a cost
  increase from 1.11 s to 2.14 s.
- This is a diminishing-return frontier, not a free lunch. Any adaptive policy
  must be compared against the period-2 Clock, not only the period-4 Clock.

The final write-gate comparison uses period 2 with a one-window write
threshold. Under S3/S5 it makes the same calls as the period-2 Clock. Under
S2 it makes zero calls.

