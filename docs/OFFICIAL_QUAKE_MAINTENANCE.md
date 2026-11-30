# Official Quake Maintenance at 1M: Cost Versus Benefit

Date: 2026-11-30

This experiment asks the SHIFT question directly on Quake's own compiled
system: at 1M vectors, what does Quake's maintenance buy under its own APS and
fixed-probe searches, and what does it cost?

## Protocol

- Official Quake, SIFT1M S3/S5, seed 48, 12 windows, nlist 512, 4 threads.
- Maintenance policy: window size 1200, min partition 100, max partition 3000.
- Maintenance is called once per window after inserts/deletes and before
  queries. Query CPU is measured per variant; maintenance CPU is measured once
  and must be added once to the total.
- 100 evaluation queries per window with exact live-set truth.
- Frozen runs are the same index without the maintenance call.

## Results

S3 growth:

| Method | Recall mean/min | Query CPU | Maint. CPU | Total CPU | p95 ms | nlist |
|---|---:|---:|---:|---:|---:|---:|
| APS 0.90 frozen | 0.9318 / 0.921 | 3.03 s | 0 | 3.03 s | 3.85 | 512 |
| APS 0.90 maintained | 0.9352 / 0.924 | 3.11 s | 5.17 s | 8.28 s | 4.23 | 535 |
| APS 0.99 frozen | 0.9911 / 0.9867 | 4.70 s | 0 | 4.70 s | 5.83 | 512 |
| APS 0.99 maintained | 0.9914 / 0.9860 | 4.57 s | 5.17 s | 9.73 s | 6.06 | 535 |
| Fixed 48 frozen | 0.9947 / 0.989 | 6.40 s | 0 | 6.40 s | 5.93 | 512 |
| Fixed 48 maintained | 0.9952 / 0.989 | 6.04 s | 5.17 s | 11.20 s | 5.57 | 535 |

S5 churn:

| Method | Recall mean/min | Query CPU | Maint. CPU | Total CPU | p95 ms | nlist |
|---|---:|---:|---:|---:|---:|---:|
| APS 0.90 frozen | 0.9289 / 0.919 | 2.91 s | 0 | 2.91 s | 3.98 | 512 |
| APS 0.90 maintained | 0.9332 / 0.920 | 3.07 s | 3.61 s | 6.68 s | 4.35 | 531 |
| APS 0.99 frozen | 0.9903 / 0.9840 | 4.46 s | 0 | 4.46 s | 5.30 | 512 |
| APS 0.99 maintained | 0.9923 / 0.9850 | 4.53 s | 3.61 s | 8.14 s | 5.93 | 531 |
| Fixed 48 frozen | 0.9942 / 0.9890 | 5.68 s | 0 | 5.68 s | 5.51 | 512 |
| Fixed 48 maintained | 0.9950 / 0.9890 | 5.86 s | 3.61 s | 9.47 s | 5.41 | 531 |

CANDOR-compatible protocol (50K initial, then 900K inserts; 50 evaluation
queries per window):

| Method | Recall mean/min | Query CPU | Maint. CPU | Total CPU | p95 ms | nlist |
|---|---:|---:|---:|---:|---:|---:|
| APS 0.99 frozen | 0.9876 / 0.980 | 1.38 s | 0 | 1.38 s | 4.57 | 512 |
| APS 0.99 maintained | 0.9878 / 0.978 | 1.47 s | 6.39 s | 7.87 s | 5.19 | 538 |
| Fixed 48 frozen | 0.9962 / 0.990 | 1.89 s | 0 | 1.89 s | 5.32 | 512 |
| Fixed 48 maintained | 0.9971 / 0.994 | 1.78 s | 6.39 s | 8.18 s | 4.61 | 538 |

Seed 45 (43 splits, 6.45 s): APS 0.99 changes +0.11 pp mean / -0.20 pp minimum
at +456% total CPU; fixed 48 changes -0.05 pp mean / 0.00 pp minimum at +343%
total CPU, with p95 5.36 to 5.12 ms. The seed-48 fixed-48 tail gain
(0.990 to 0.994) does not replicate on seed 45, where the frozen minimum is
already 0.994. It is seed-dependent, not a reliable 99% fix.

## Reading

1. **S3 maintenance is not worth its cost.** It performs 23 splits, grows nlist
   by 4.5%, and adds 5.17 s of maintenance CPU. APS 0.99 recall changes by
   +0.03 pp mean and -0.07 pp minimum; total CPU rises from 4.70 to 9.73 s
   (+107%), and p95 rises from 5.83 to 6.06 ms.
   At the paper's 0.90 target, recall improves +0.34 pp but total CPU rises
   from 3.03 to 8.28 s (+173%) and p95 from 3.85 to 4.23 ms.
2. **S5 maintenance is slightly better but still not a 99% fix.** It performs
   19 splits and adds 3.61 s. APS 0.99 recall improves by +0.20 pp mean and
   +0.10 pp minimum, but the minimum is still 0.985, total CPU rises from 4.46
   to 8.14 s (+83%), and p95 rises from 5.30 to 5.93 ms.
   At 0.90, recall improves +0.43 pp; total CPU rises from 2.91 to 6.68 s
   (+130%) and p95 from 3.98 to 4.35 ms.
3. **Fixed 48 shows the same trade.** Recall changes by +0.05 pp mean with no
   minimum change; total CPU rises by 75%. Maintenance cannot replace the
   probe width needed for the 99% tail.
4. **The 99% tail is usually a scan-width problem.** On SIFT/GloVe, Quake's own
   maintenance does not lift the worst window to 0.99. On CANDOR fixed 48 it
   does (0.990 to 0.994), but at 333% total CPU. The binding action is still the
   APS estimate or the fixed probe width in the cost-effective regime.
5. **Write-heavy CANDOR has a seed-dependent nuance, not a reversal.** Maintenance performs
   43 splits and 17 deletes and adds 6.39 s. Under APS 0.99 it changes recall
   by +0.02 pp mean / -0.20 pp minimum and total CPU rises 471%. Under fixed
   48 it improves the minimum from 0.990 to 0.994 and p95 from 5.32 to 4.61 ms,
   but total CPU rises 333%. On seed 45 the fixed-48 minimum does not improve
   (0.994 to 0.994) and mean drops 0.05 pp. Maintenance can sometimes help a
   fixed-probe tail on a write-heavy stream, but not reliably and not at a cost
   that a 99% SLO justifies.

This is the direct empirical answer to the SHIFT-ANN question at 1M: adaptive
maintenance is not worth its cost under a 99% SLO when the query path is
already using a target-aware scan. The paper's 12M workload may differ because
partition imbalance and leaf sizes are larger; that is the scale boundary.

## Seed 45 replication

Seed 45 uses 50 evaluation queries per window, so absolute CPU is not
comparable with seed 48 (100 queries); recall and the maintenance ratio are.

| Run | Recall mean/min | Maint. CPU | Total CPU | Change vs frozen |
|---|---:|---:|---:|---:|
| S3 APS 0.99 frozen | 0.9905 / 0.984 | 0 | 2.23 s | - |
| S3 APS 0.99 maintained | 0.9925 / 0.982 | 5.04 s | 7.25 s | +0.20 pp mean, -0.20 pp min, +225% CPU |
| S5 APS 0.99 frozen | 0.9895 / 0.984 | 0 | 2.28 s | - |
| S5 APS 0.99 maintained | 0.9893 / 0.978 | 3.30 s | 5.55 s | -0.02 pp mean, -0.60 pp min, +144% CPU |

S3 maintenance performs 24 splits; S5 performs 17. The recall effect is within
about 0.2-0.6 pp and is not consistently positive on the minimum window. CPU
rises 144-225%. Seed 45 therefore confirms the seed-48 conclusion: at 1M,
maintenance is not a 99% tail fix and is not worth its CPU.

Seed 46 confirms it again: S3 changes +0.03 pp mean / +0.20 pp minimum at
+214% CPU; S5 changes -0.23 pp mean / -0.20 pp minimum at +171% CPU. The SIFT
minimum remains 0.976-0.978, below 0.99.

## GloVe: maintenance cannot fix the geometric under-scan

| Run | Recall mean/min | Query CPU | Maint. CPU | Total CPU | p95 ms | nlist |
|---|---:|---:|---:|---:|---:|---:|
| S3 APS 0.99 frozen | 0.8263 / 0.744 | 2.45 s | 0 | 2.45 s | 4.95 | 512 |
| S3 APS 0.99 maintained | 0.8425 / 0.754 | 2.83 s | 7.38 s | 10.21 s | 5.28 | 560 |
| S3 fixed 256 frozen | 0.9860 / 0.980 | 11.18 s | 0 | 11.18 s | 20.62 | 512 |
| S3 fixed 256 maintained | 0.9860 / 0.974 | 12.16 s | 7.38 s | 19.54 s | 21.00 | 560 |
| S5 APS 0.99 frozen | 0.8272 / 0.750 | 2.81 s | 0 | 2.81 s | 6.78 | 512 |
| S5 APS 0.99 maintained | 0.8398 / 0.752 | 2.37 s | 5.36 s | 7.73 s | 4.77 | 550 |
| S5 fixed 256 frozen | 0.9873 / 0.980 | 11.92 s | 0 | 11.92 s | 21.80 | 512 |
| S5 fixed 256 maintained | 0.9843 / 0.970 | 10.24 s | 5.36 s | 15.60 s | 21.81 | 550 |

S3 performs 48 splits and S5 38. APS 0.99 mean recall improves by 1.3-1.6 pp,
but the minimum is still 0.752-0.754, far below 0.99. Fixed 256 does not
improve and its minimum drops by 0.6-1.0 pp. Total CPU rises 1.3-4.2x.
Maintenance cannot repair a geometric estimator that scans only 48 of 512
partitions; the missing candidates are not recovered by moving vectors.

## Three-seed summary

Seeds 45, 46 and 48, APS 0.99 unless noted:

| Run | Splits | Maint. CPU | Mean change | Min change | Total CPU |
|---|---:|---:|---:|---:|---:|
| SIFT S3 seed45 | 24 | 5.04 s | +0.20 pp | -0.20 pp | +225% |
| SIFT S3 seed46 | 23 | 5.09 s | +0.03 pp | +0.20 pp | +214% |
| SIFT S3 seed48 | 23 | 5.17 s | +0.03 pp | -0.07 pp | +107% |
| SIFT S5 seed45 | 17 | 3.30 s | -0.02 pp | -0.60 pp | +144% |
| SIFT S5 seed46 | 17 | 3.78 s | -0.23 pp | -0.20 pp | +171% |
| SIFT S5 seed48 | 19 | 3.61 s | +0.20 pp | +0.10 pp | +83% |
| CANDOR seed45 | 43 | 6.45 s | +0.11 pp | -0.20 pp | +456% |
| CANDOR seed46 | 43 | 7.60 s | +0.07 pp | 0.00 pp | +528% |
| CANDOR seed48 | 43 | 6.39 s | +0.02 pp | -0.20 pp | +471% |
| CANDOR fixed48 seed45 | 43 | 6.45 s | -0.05 pp | 0.00 pp | +343% |
| CANDOR fixed48 seed46 | 43 | 7.60 s | +0.09 pp | -0.20 pp | +414% |
| CANDOR fixed48 seed48 | 43 | 6.39 s | +0.09 pp | +0.40 pp | +333% |

No scenario improves the minimum consistently across seeds. The mean change is
within about ±0.25 pp and total CPU rises 83-528%. The CANDOR fixed-48 minimum
gain is seed-dependent: it appears on seed 48 but not on seeds 45/46.
Maintenance is not a reliable 99% fix at 1M.

## Limits

- One seed, one dataset, 1M vectors; default Quake policy, not tuned.
- Maintenance CPU is measured once per window and added once; query variants
  do not each pay it.
- The index is single-level in the SHIFT sense; Quake's internal hierarchy is
  present.
- Latency includes Python binding overhead.

## Evidence

- `reports/data/bench-v32-s3/official_quake_windows.csv`
- `reports/data/bench-v32-s5/official_quake_windows.csv`
