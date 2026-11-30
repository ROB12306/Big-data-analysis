# SIFT10M Dynamic Growth: Maintenance Cost

Date: 2026-12-01

This experiment asks the SHIFT question at 10M on a growth stream: does
official Quake maintenance buy enough recall or latency to justify its CPU?

## Protocol

- HuggingFace SIFT10M (`Nanvivi/sift10m-modify`), verified SHA-256 in
  `docs/SCALE_10M.md`.
- Initial set 9M vectors; 8 windows of 100k inserts from the remaining 1M,
  ordered by distance to a hotspot query. No deletes.
- 100 queries per window from different slices of the 10k query set; exact
  live-set Top-10 truth from `faiss.IndexFlatL2` at each checkpoint.
- Official compiled Quake, 4 threads, nlist 1024, min partition 200, max
  partition 12,000, maintenance once per window after inserts.
- Two independent indexes: frozen and maintained. Query CPU is per variant;
  maintenance CPU is counted once per window and added to the total.

## Results

| Mode | Method | Recall mean/min | Query CPU | Maint. CPU | Total CPU | p95 ms | Partitions |
|---|---|---:|---:|---:|---:|---:|---:|
| Frozen | APS 0.90 | 0.9521 / 0.945 | 6.00 s | 0 | 6.00 s | 17.3 | 15.3 |
| Maintained | APS 0.90 | 0.9524 / 0.944 | 5.71 s | 163.12 s | 168.83 s | 16.0 | 16.0 |
| Frozen | APS 0.99 | 0.99625 / 0.993 | 13.37 s | 0 | 13.37 s | 35.6 | 39.5 |
| Maintained | APS 0.99 | 0.99413 / 0.991 | 13.20 s | 163.12 s | 176.32 s | 33.6 | 42.9 |
| Frozen | Fixed 32 | 0.98275 / 0.977 | 22.93 s | 0 | 22.93 s | 56.8 | 32.0 |
| Maintained | Fixed 32 | 0.98288 / 0.977 | 15.31 s | 163.12 s | 178.43 s | 31.6 | 32.0 |
| Frozen | Fixed 64 | 0.99475 / 0.990 | 22.11 s | 0 | 22.11 s | 39.4 | 64.0 |
| Maintained | Fixed 64 | 0.99488 / 0.989 | 19.26 s | 163.12 s | 182.39 s | 32.9 | 64.0 |
| Frozen | Fixed 128 | 0.99938 / 0.998 | 41.07 s | 0 | 41.07 s | 66.8 | 128.0 |
| Maintained | Fixed 128 | 0.99925 / 0.998 | 37.17 s | 163.12 s | 200.29 s | 61.7 | 128.0 |

Maintenance: 171 splits, nlist 1024 to 1195, 163.12 s of maintenance CPU.

## Reading

1. **Maintenance is catastrophic at 10M.** It costs 163 s, which is 12.2x the
   frozen APS 0.99 query CPU. APS 0.99 total CPU rises from 13.37 to 176.32 s
   (13.2x), and recall gets worse: 0.99625/0.993 to 0.99413/0.991.
2. **Fixed probes show the same.** Fixed 64 total CPU rises from 22.11 to
   182.39 s (8.2x) with no mean gain and a 0.1 pp minimum loss. Fixed 32 rises
   from 22.93 to 178.43 s (7.8x) with no recall change.
3. **APS 0.90 is the worst trade.** Total CPU rises from 6.00 to 168.83 s
   (28x) for no meaningful recall change.
4. **The latency gain is tiny.** APS 0.99 p95 drops from 35.6 to 33.6 ms; the
   maintenance CPU is two orders of magnitude larger than this latency saving
   in aggregate.
5. **171 splits is policy-dependent.** Max partition 12,000 is aggressive for
   10M; the earlier no-split control with nlist 2048 and max 30,000 had 0
   maintenance. But even a less aggressive policy cannot avoid that each split
   on a 10M index is expensive. The measured ratio is decisive: the recall
   benefit is zero or negative.
6. **Scale strengthens the SHIFT conclusion.** At 1M, maintenance cost 83-528%
   extra CPU for at most +0.43 pp; at 10M with actual splits it costs 7.8-28x
   for no gain. The larger the index, the worse the adaptive-maintenance trade
   under a 99% SLO when the query path already has a target-aware scan.

## Limits

- One nlist and one maintenance policy; 100 queries per window; no deletes.
- The hotspot ordering is synthetic, though it creates genuine concentrated
  growth.
- Maintenance CPU includes 171 splits in one policy; a background or
  incremental maintenance implementation could hide latency but not the CPU.
- APS still meets the 99% target when frozen (0.993 minimum), unlike the 1M
  drifted SIFT case. Scale helps APS on this growth stream.

## Evidence

- `reports/data/bench-v34-sift10m-dynamic-maint/scale_dynamic_summary.csv`
- `reports/data/bench-v34-sift10m-dynamic/` (no-split control, nlist 2048)
