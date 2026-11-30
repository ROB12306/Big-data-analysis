# Partition Granularity After Fixing the Grouped Merge

Date: 2026-11-30

This study asks whether finer flat IVF partitioning reduces the probe budget
needed to meet a strict 0.99 worst-window Recall@10 target at 0.65M-1.2M
vectors. It also records a single-seed selection error that the multi-seed
check caught.

## Why the merge had to be fixed first

`query_grouped` originally merged the running top-k one query at a time for
every list-query pair. On a 2048-list CANDOR index, profiling showed that this
merge was about 80% of scan time; the distance matrix was the smaller term. The
merge now runs across all queries that share a list. Recall is unchanged; a
unit test compares grouped and per-query top-k.

| Workload | nlist / nprobe | Row merge | Vectorised merge | Change |
|---|---:|---:|---:|---:|
| SIFT S3 | 512 / 48 | 36.56 s | 29.79 s | -18.5% |
| SIFT S5 | 512 / 48 | 33.99 s | 27.81 s | -18.2% |
| SIFT S3 | 1024 / 64 | 34.30 s | 26.08 s | -24.0% |
| CANDOR | 512 / 48 | 24.49 s | 20.51 s | -16.3% |
| CANDOR | 2048 / 96 | 29.55 s | 22.81 s | -22.8% |
| GloVe S3 | 512 / 384 | 242.08 s | 174.06 s | -28.1% |
| GloVe S5 | 512 / 384 | 230.36 s | 163.15 s | -29.2% |

Without this fix, fine-grained indexes pay a larger merge tax, so the
granularity comparison is biased against them.

## Single-seed selection is not robust

Seed 48 selected the cheapest configuration whose minimum window recall is at
least 0.99:

| Dataset | Seed-48 choice | Recall mean/min | Search CPU |
|---|---|---:|---:|
| SIFT S3 | nlist 1024 / nprobe 64 | 0.9946 / 0.991 | 26.08 s |
| SIFT S5 | nlist 1024 / nprobe 64 | 0.9943 / 0.991 | 24.78 s |
| CANDOR | nlist 512 / nprobe 48 | 0.9947 / 0.990 | 20.51 s |
| GloVe S3/S5 | nlist 512 / nprobe 384 | 0.9995 / 0.998 and 0.9993 / 0.998 | 174.06 / 163.15 s |

Repeating on seeds 45-47 for SIFT and 45-46 for CANDOR changes two choices:

| Dataset | Seed-48 choice | Multi-seed minimum | Verdict |
|---|---|---:|---|
| SIFT S3 | 1024 / 64 | 0.989 | borderline (within tie noise) |
| SIFT S5 | 1024 / 64 | 0.988 | borderline (within tie noise) |
| CANDOR | 512 / 48 | 0.986 | fails strict 0.99 |

The failure is a single window, not a broad collapse: SIFT 1024/64 falls to
0.989 in one seed/window and CANDOR 512/48 to 0.986. A mean-recall target would
hide it. SIFT's 0.988-0.989 is within the 0.1 pp tie-noise band and is
borderline; CANDOR's 0.986 is a larger gap. This is still the overfitting risk
of choosing a probe width on one held-out seed.

## Robust worst-window 0.99 operating point

The multi-seed sweep adds nprobe 80 and 96. The cheapest configuration whose
minimum over all seeds and windows is at least 0.99, **charged to total CPU
including the insert-side assignment cost**:

| Dataset | Scenario | nlist | nprobe | Recall mean/min | Update CPU | Search CPU | Total CPU | QPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SIFT | S3 | 1024 | 80 | 0.9967 / 0.993 | 18.30 s | 91.33 s | 109.63 s | 723 |
| SIFT | S5 | 512 | 48 | 0.9968 / 0.992 | 21.49 s | 83.49 s | 104.98 s | 775 |
| CANDOR | CANDOR | 512 | 64 | 0.9963 / 0.992 | 41.96 s | 46.63 s | 88.59 s | 851 |
| GloVe | S3 | 512 | 384 | 0.9995 / 0.998 | 5.59 s | 174.06 s | 179.65 s | 114 |
| GloVe | S5 | 512 | 384 | 0.9993 / 0.998 | 7.47 s | 163.15 s | 170.62 s | 122 |

Total CPU is update plus search. SIFT values are summed over seeds 45-47 and
CANDOR over seeds 45-46. GloVe is seed 48 only because a full multi-seed sweep
at nprobe 384 is expensive; its margin (0.998 minimum) is much larger than the
SIFT/CANDOR boundary, so it is less likely to flip, but this is not verified.

At the robust target, only SIFT S3 has a clear granularity win: 1024/80 saves
11.6% total CPU and raises QPS by 21% relative to 512/64 (123.99 s). SIFT S5
is already met by 512/48 (104.98 s); 1024/80 is 2.5% slower (107.60 s), a tie.
CANDOR stays at 512/64 (88.59 s): 1024/80 is 6.7% slower in total (94.49 s)
because doubling nlist raises the insert assignment cost from 41.96 s to
52.25 s. GloVe keeps 512 lists: 1024 lists need a 75% scan (nprobe 768) and
2048 lists need a 50% scan (nprobe 1024), both slower than 512/384.

## Target sensitivity

At a 0.995 worst-window target, the cheapest measured configurations are:

| Dataset | Scenario | nlist / nprobe | Recall mean/min | Search CPU |
|---|---:|---:|---:|---:|
| SIFT | S3 | 512 / 64 | 0.9975 / 0.995 | 35.57 s |
| SIFT | S5 | 2048 / 128 | 0.9963 / 0.995 | 32.12 s |
| CANDOR | CANDOR | 512 / 96 | 0.9979 / 0.995 | 30.22 s |
| GloVe | S3/S5 | 512 / 384 | 0.9995/0.9993, min 0.998 | 174.06/163.15 s |

These are single-seed numbers and should be read as a boundary, not a robust
deployment rule. The SIFT S5 2048/128 row is an example of the tail flipping
the choice: its minimum is 0.995 while 512/64 is 0.994, even though its mean is
lower.

## Interpretation

- The grouped merge was a first-order execution cost. Fixing it is a larger and
  more robust win than any partition-granularity change.
- Finer partitions help only after the probe width is raised enough to restore
  the worst-window recall. On SIFT S3 the candidate fraction falls from 12.5%
  (512/64) to 7.8% (1024/80), giving an 11.6% total-CPU win. SIFT S5 is already
  met at 512/48 (9.4%), so 1024/80 is a tie rather than a win.
- The update side must be charged. CANDOR saves 9.4% search CPU with 1024/80
  but pays 25% more insert-assignment CPU (41.96 to 52.25 s), so total CPU is
  6.7% worse. Search-only selection reverses the deployment choice.
- GloVe does not benefit: the required fraction stays at 50-75% across nlist,
  so finer partitions only add centroid and per-list overhead.
- Do not select nlist or nprobe on one seed. The seed-48 choices for SIFT and
  CANDOR fail a strict 0.99 target on other seeds.

## Tie handling at integer-vector boundaries

SIFT and CANDOR are integer vectors and contain exact distance ties. On the
CANDOR final checkpoint, per-query and grouped scans at the same nprobe return
different IDs in 30-38 of 2000 positions (1.5-1.9%), while the returned
distance rows are identical. The exact ground truth breaks ties by ascending
ID (`np.lexsort((ids, distance))`); neither scan path enforces that rule.

Consequences:

- Recall differences from tie handling are on the order of 0.05-0.1 pp, not a
  distance-computation error.
- A boundary row at 0.989 is within this band and should be called borderline,
  not a hard failure. CANDOR 512/48 at 0.986 is a larger gap and remains a
  real failure.
- The multi-seed conclusions use the same tie rule for every configuration, so
  the relative comparison is still valid; only rows within 0.1 pp of the
  threshold are ambiguous.

## Evidence

- `reports/data/bench-v27-full/`: all sweep points with the row merge.
- `reports/data/bench-v27-optimized/`: vectorised-merge Pareto points and
  seed-48 selection.
- `reports/data/bench-v27-multiseed-sift/`,
  `bench-v27-multiseed-sift80/`, `bench-v27-multiseed-sift96/`:
  SIFT seeds 45-47.
- `reports/data/bench-v27-multiseed-candor/`,
  `bench-v27-multiseed-candor64/`: CANDOR seeds 45-46.
