# SIFT10M Scale Pilot: APS and Granularity

Date: 2026-11-30

This is the first real 10M-vector run. It tests the scale boundary that the
1M study could not answer. It is a static pilot: it exercises APS and partition
granularity, not maintenance under a dynamic stream.

## Data

- HuggingFace dataset `Nanvivi/sift10m-modify`.
- `base.bin`: 10,000,000 x 128 uint8 (1.28 GB), SHA-256
  `3f92342f582ebe3aa50751be105791e11894c4caac5b9d3321999457c56b054d`.
- `query.bin`: 10,000 x 128 uint8, SHA-256
  `eca755831fc9a8004e14886df48b81109a8ed3bfc6b632509c93c0460a30d552`.
- `gt_10m.bin`: 10,000 x 100 int32, SHA-256
  `8b50dfc9d61ebecfa8880c6b60e1aa346fb5312993c8eab444e9ca6a39fe13a6`.
- Raw files are in `data/raw/sift10m/` and are git-ignored. The CSV records are
  committed under `reports/data/bench-v33-sift10m*`.

## Protocol

- Official compiled Quake, 4 threads, nlist in {512, 1024, 2048}.
- 200 queries from the 10k query set, top-10 exact ground truth.
- Fixed nprobe and APS targets 0.90/0.95/0.99 with initial nprobe 8.
- Static base; no updates and no maintenance call.
- Build CPU is reported separately; query CPU is the 200-query total.

## Results

| nlist | Build CPU | Method | Recall | Partitions | p95 ms | Query CPU |
|---:|---:|---|---:|---:|---:|---:|
| 512 | 22.4 s | Fixed 32 | 0.9910 | 32.0 | 39.5 | 5.73 s |
| 512 | 22.4 s | Fixed 64 | 0.9980 | 64.0 | 69.7 | 10.83 s |
| 512 | 22.4 s | APS 0.90 | 0.9560 | 10.2 | 21.2 | 1.88 s |
| 512 | 22.4 s | APS 0.95 | 0.9775 | 14.0 | 27.2 | 2.58 s |
| 512 | 22.4 s | APS 0.99 | 0.9970 | 22.6 | 38.0 | 4.07 s |
| 1024 | 33.6 s | Fixed 32 | 0.9830 | 32.0 | 22.8 | 3.31 s |
| 1024 | 33.6 s | Fixed 64 | 0.9965 | 64.0 | 39.4 | 5.60 s |
| 1024 | 33.6 s | APS 0.99 | 0.9970 | 38.0 | 35.3 | 3.38 s |
| 2048 | 57.7 s | Fixed 64 | 0.9895 | 64.0 | 23.7 | 3.25 s |
| 2048 | 57.7 s | Fixed 128 | 0.9975 | 128.0 | 37.6 | 5.55 s |
| 2048 | 57.7 s | APS 0.99 | 0.9965 | 67.2 | 33.9 | 3.11 s |

## Reading

1. **APS 0.99 works much better at 10M static than at 1M drift.** It reaches
   0.9970 at nlist 512/1024 and 0.9965 at 2048, with p95 38/35/34 ms. At 1M on
   the drifted S3/S5 streams, APS 0.99 was 0.991/0.987 and 0.990/0.984. The
   difference is the operating regime: static query set versus post-drift
   queries, plus much larger cells. This is a scale/regime boundary, not a
   contradiction.
2. **Finer partitions win at 10M.** nlist 1024/64 gives 0.9965 at 39.4 ms and
   5.60 s, versus nlist 512/32 at 0.9910, 39.5 ms and 5.73 s. nlist 2048/128
   gives 0.9975 at 37.6 ms and 5.55 s. At matched ~0.997 recall, nlist 2048
   APS 0.99 is the cheapest: 3.11 s and 33.9 ms, versus 4.07 s and 38.0 ms at
   nlist 512.
3. **Build cost grows but stays modest.** 22.4/33.6/57.7 s for nlist
   512/1024/2048 on 10M with 4 threads. The 10M base is 5.12 GB as float32;
   the index cache is about 5 GB per nlist.
4. **This supports Quake's multi-level/fine-partition claim at 10M.** At 1M,
   nlist 1024 was only a conditional win and 2048 lost. At 10M, finer
   partitions reduce the probe fraction enough to pay for the extra centroids.
   The 1M result was a small-scale artifact, not a universal rule.
5. **It does not test maintenance.** The static pilot has no updates and no
   drift. The 1M dynamic result remains the maintenance evidence. A 10M
   dynamic stream would need new live-set ground truth per checkpoint.

## Evidence

- `reports/data/bench-v33-sift10m/scale_static.csv`
- `reports/data/bench-v33-sift10m-nlist1024/scale_static.csv`
- `reports/data/bench-v33-sift10m-nlist2048/scale_static.csv`
- Code: `shiftann/benchmarks/quake_scale_static.py`
