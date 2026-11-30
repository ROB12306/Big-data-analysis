# Robust Batch Deployment After the Execution and Granularity Fixes

Date: 2026-11-30

This experiment reruns the batch comparison with the vectorised grouped merge
and the robust worst-window probe widths. It charges update plus search CPU and
keeps maintenance in the same ledger.

## Protocol

- Held-out seed 48, SIFT1M/GloVe-1.2M S3/S5 and the CANDOR-compatible SIFT
  stream; 12 windows, 300 online and 100 evaluation queries per checkpoint.
- `PQ-base`: per-query scan at the calibrated base nprobe.
- `GQ-target512`: grouped scan at nlist 512, nprobe 64 for SIFT/CANDOR and 384
  for GloVe.
- `GQ-target`: grouped scan at nlist 1024, nprobe 80 for SIFT/CANDOR and nlist
  512, nprobe 384 for GloVe.
- `GQ-target-Router`: same as `GQ-target` plus SHIFT-Router maintenance.
- Total CPU is update plus online/eval search. Maintenance CPU is reported
  separately. Grouped runs have no valid per-query P95.

SIFT S5 is run at 1024/80 for a single consistent policy. The multi-seed
total-CPU table prefers 512/48 on S5 (104.98 vs 107.60 s), so the batch S5 row
is a wider-policy comparison, not the final S5 deployment choice. CANDOR is
the reverse: 1024/80 is measured to show the update-cost penalty, while the
deployment choice is 512/64.

## Results

| Workload | PQ-base recall / CPU / QPS | GQ-target512 recall / CPU / QPS | GQ-target recall / CPU / QPS | Maint. calls / CPU |
|---|---:|---:|---:|---:|
| SIFT S3 | 0.9074 / 56.84 s / 388 | 0.9975 / 41.38 s / 595 | 0.9968 / 36.25 s / 733 | 5 / 0.015 s |
| SIFT S5 | 0.9056 / 54.74 s / 414 | 0.9978 / 40.68 s / 637 | 0.9973 / 36.32 s / 777 | 7 / 0.040 s |
| CANDOR | 0.9512 / 64.99 s / 417 | 0.9970 / 44.50 s / 866 | 0.9941 / 47.90 s / 932 | 0 / 0 s |
| GloVe S3 | 0.8618 / 239.00 s / 83 | same nlist as target | 0.9995 / 180.46 s / 114 | 7 / 0.012 s |
| GloVe S5 | 0.8640 / 228.65 s / 87 | same nlist as target | 0.9993 / 170.81 s / 122 | 7 / 0.022 s |

## Reading

- SIFT S3: `GQ-target` is 12.4% lower total CPU and 23% higher QPS than
  `GQ-target512`, at 0.9968 vs 0.9975 recall. SIFT S5: 10.7% lower CPU and 22%
  higher QPS at 0.9973 vs 0.9978. The small mean-recall loss stays above the
  0.99 worst-window floor in the multi-seed check.
- CANDOR: `GQ-target` saves search CPU (21.36 vs 23.67 s) but pays more insert
  assignment CPU because nlist doubles. Total CPU is 47.90 vs 44.50 s, so
  `GQ-target512` is the correct deployment. This is why the granularity choice
  must use the total ledger.
- GloVe: grouped target reaches 0.9995/0.9993 recall at 180.46/170.81 s total,
  versus 239.00/228.65 s for the per-query base. Maintenance is a no-op:
  0.012-0.022 s, no recall change.
- Maintenance is not the binding action in any batch configuration. SIFT and
  GloVe trigger 5-7 small repairs; CANDOR triggers none because writes are
  diffuse. The recall and CPU differences are produced by execution and probe
  width, not by repair.

## Limits

- The detailed table is seed 48; the multi-seed check below covers SIFT
  seeds 45-47 and CANDOR seeds 45-46. GloVe remains single-seed.
- CANDOR uses the compatible protocol, not the official PyCANDY harness.
- Grouped runs report recall, total CPU and QPS; per-query P95 is not defined.

## Multi-seed batch check

The same comparison was repeated on SIFT seeds 45-47 and CANDOR seeds 45-46
with `PQ-base`, `GQ-target` and `GQ-target-Router`. CPU is summed over seeds;
recall and QPS are means.

| Workload | PQ-base recall / CPU / QPS | GQ-target | GQ-target-Router | Maint. calls / CPU |
|---|---:|---:|---:|---:|
| SIFT S3 | 0.9006 / 185.65 s / 352 | 0.9967 / 113.88 s / 698 | 0.9967 / 112.59 s / 706 | 14 / 0.044 s |
| SIFT S5 | 0.8987 / 163.33 s / 415 | 0.9966 / 109.92 s / 761 | 0.9966 / 110.40 s / 758 | 17 / 0.092 s |
| CANDOR | 0.9522 / 145.47 s / 367 | 0.9960 / 98.73 s / 899 | 0.9960 / 97.75 s / 914 | 0 / 0 s |

The direction holds on every seed. `GQ-target` cuts total CPU by 32-39% and
roughly doubles QPS; minimum-window recall stays at 0.991-0.994. Maintenance
costs at most 0.092 s across three seeds and never changes recall. In the
multi-seed batch, repair is a no-op relative to execution and probe width.

## Evidence

- `reports/data/bench-v28/` for SIFT/CANDOR.
- `reports/data/bench-v28-glove/` for GloVe.
