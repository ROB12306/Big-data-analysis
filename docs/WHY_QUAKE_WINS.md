# Why Quake Wins, and Which Part Transfers to SHIFT-ANN

Date: 2026-11-30

This note separates Quake's mechanisms using the OSDI 2025 paper, the pinned
official implementation in `third_party/quake`, and experiments on the common
IVF-Flat backend. The question is not whether Quake is a strong system. It is
whether the mechanism that makes Quake strong is present in our 0.65M-1.2M
dynamic workloads.

## Mechanism map

| Quake mechanism | What the paper claims | What we can reproduce | Result on our backend |
|---|---|---|---|
| Adaptive hierarchical partitioning plus cost-model split/merge/refine | Restructuring hot or imbalanced partitions keeps scan cost and latency stable under skew | Flat IVF with `Quake-Cost` and `Quake-Refine` | Split/refine alone does not beat the frozen index on SIFT; it helps some GloVe/CANDOR points |
| Adaptive Partition Scanning (APS) | A geometric cap-volume model sets nprobe per query to a recall target | Exact hyperspherical-cap model with incomplete beta | At a 90% target it under-scans (85.7% observed); at 99% it scans almost the full fixed width |
| Multi-query execution and NUMA-aware scheduling | Group queries per partition and saturate memory bandwidth | Grouped scan per partition, no NUMA binding | 5.18x SIFT and 6.78x GloVe CPU/QPS at the same nprobe |
| Target-aware scan width | nprobe must follow the index and query distribution | Grouped fixed and target-aware nprobe sweeps | Execution plus target-aware nprobe dominates maintenance in batch mode |
| Scale | Main dynamic evaluation is Wikipedia-12M and MSTuring100M | 0.65M-1.2M streams | The maintenance and multi-level advantages are scale-dependent |

## 1. Maintenance alone is not Quake

The controlled per-query run (`bench-v8`, three seeds) keeps the index and
workload fixed and changes only the maintenance method:

| Benchmark | Frozen recall / p95 / serving CPU | Quake-Cost | Quake-Refine |
|---|---:|---:|---:|
| SIFT S3 | 0.9026 / 3.77 ms / 106.0 s | 0.8908 / 3.12 ms / 79.6 s | 0.8961 / 4.44 ms / 117.8 s |
| SIFT S5 | 0.9009 / 3.70 ms / 100.3 s | 0.8846 / 3.04 ms / 80.2 s | 0.8942 / 2.88 ms / 78.2 s |
| GloVe S3 | 0.8618 / 16.53 ms / 440.5 s | 0.8665 / 15.23 ms / 405.9 s | n/a in this run |
| GloVe S5 | 0.8634 / 14.45 ms / 377.8 s | 0.8659 / 12.45 ms / 333.4 s | 0.8710 / 15.51 ms / 412.0 s |

Quake-Cost is latency-oriented: it buys 20-25% lower SIFT latency and 8-12%
lower GloVe latency, but loses 1.2 pp SIFT recall because no component restores
the scan width. Quake-Refine recovers some GloVe/CANDOR quality but is not a
free win on SIFT. This matches the paper's ablation: removing refinement hurts
recall, but refinement is coupled to APS and the hierarchy; it is not a
standalone maintenance primitive.

The paper's own Table 5 attributes much of the latency stability to maintenance
under a heavily skewed 12M workload, where partitions become imbalanced if
nothing is done. Our S3/S5 streams create only moderate imbalance
(`size_cv` around 0.25-0.38 at base nprobe), and a grouped scan at target width
does not put the maintenance term on the critical path.

The same is true when Quake's own compiled maintenance is enabled at 1M. On
S3 it performs 23 splits, grows nlist 512 to 535, and adds 5.17 s of maintenance
CPU. APS 0.99 recall changes by +0.03 pp mean and -0.07 pp minimum; total CPU
rises from 4.70 to 9.73 s (+107%) and p95 from 5.83 to 6.06 ms. At the paper's
0.90 target, recall improves +0.34 pp but total CPU rises from 3.03 to 8.28 s
(+173%) and p95 from 3.85 to 4.23 ms. On S5 it
performs 19 splits and adds 3.61 s; recall improves by +0.20 pp mean and
+0.10 pp minimum, but the minimum is still 0.985 and total CPU rises from
4.46 to 8.14 s (+83%). At 1M, even Quake's own maintenance is not worth its
CPU under a 99% SLO. The paper's 12M regime has larger imbalance and leaves;
that is the scale boundary, not a contradiction of the paper. Across seeds
45/46/48, the mean change is within about +-0.25 pp and total CPU rises
83-225%; the SIFT minimum remains 0.976-0.986. No seed gives a consistent 99%
tail fix.

Write-heavy CANDOR is the one nuance: 43 splits and 6.39 s of maintenance.
APS 0.99 changes +0.02 pp mean / -0.20 pp minimum at +471% CPU; fixed 48
improves the minimum from 0.990 to 0.994 and p95 from 5.32 to 4.61 ms, but
total CPU rises 333%. On seed 45 the fixed-48 minimum does not improve
(0.994 to 0.994) and mean drops 0.05 pp at +343% CPU. Seed 46 changes
+0.09 pp mean / -0.20 pp minimum at +414% CPU. Across seeds 45/46/48, only
seed 48 improves the fixed-probe minimum; maintenance can sometimes help a
write-heavy tail, but not reliably and not at a cost a 99% SLO justifies.

GloVe is the final negative case. Maintenance performs 48/38 splits and adds
7.38/5.36 s. APS 0.99 mean recall improves by only 1.3-1.6 pp and the minimum
is still 0.752-0.754; fixed 256 does not improve and its minimum drops by
0.6-1.0 pp. Total CPU rises 1.3-4.2x. Maintenance cannot recover the candidates
that APS never scans.

## 2. APS is a 90% target mechanism, not a 99% target mechanism

The compiled official Quake library was run on the same SIFT S3 stream
(`bench-v31`, 100 evaluation queries per window, frozen index, Python binding):

| Method | Recall mean/min | Partitions scanned | p95 ms | CPU s |
|---|---:|---:|---:|---:|
| APS 0.90 | 0.9318 / 0.921 | 12.49 | 3.85 | 3.03 |
| APS 0.95 | 0.9634 / 0.956 | 17.35 | 5.12 | 3.75 |
| APS 0.99 | 0.9911 / 0.987 | 28.68 | 5.83 | 4.70 |
| Fixed 48 | 0.9947 / 0.989 | 48.00 | 5.93 | 6.40 |
| Fixed 64 | 0.9983 / 0.992 | 64.00 | 7.88 | 8.06 |

Official APS at 0.90 over-shoots to 0.9318; at 0.99 it reaches 0.9911 mean but
still dips to 0.9867 in the worst window. Against fixed 48 it saves 27% CPU and
0.1 ms p95, but loses 0.36 pp mean and 0.23 pp minimum recall. The target is
therefore a soft average, not a worst-window guarantee. S5 replicates the
ranking: APS 0.99 is 0.9903/0.984 at 28.8 partitions, fixed 48 is 0.9942/0.989
at 48 partitions.

On GloVe the model is not just soft, it breaks. Official Quake APS at 0.99
scans 48.2 partitions and reaches only 0.826 mean / 0.744 minimum; fixed 256
reaches 0.986 / 0.980 at 256 partitions. The geometric cap model under-scans
high-dimensional GloVe by roughly 5x. This is outside Quake's validated
SIFT1M/12M regime and is a direct reason not to use APS as a general 99%
controller. GloVe S5 replicates: 0.827 / 0.750 at 48.2 partitions versus
fixed 256 at 0.987 / 0.980.

CANDOR is SIFT-like: APS 0.99 is 0.9876 / 0.980 at 26.6 partitions; fixed 48
is 0.9962 / 0.990. It is a tail miss, not a catastrophic under-scan.

Our Python transfer of the same geometric model on flat IVF gives the same
direction more starkly:

We implemented Quake's geometric model: the query hypersphere has radius equal
to the current k-th distance, partitions are Voronoi cells, and the intersection
volume is estimated with the regularized incomplete beta function. On SIFT S3:

| Internal APS target | Observed recall | Lists scanned |
|---:|---:|---:|
| 0.90 | 0.857 | 6.35 |
| 0.97 | 0.884 | 7.31 |
| 0.99 | 0.894 | 7.81 |
| 0.995 | 0.897 | 8.02 |
| 1.00 | 0.903 | 9.08 |
| Fixed nprobe 10 | 0.903 | 9.15 |

The model is over-confident on real single-level IVF data: even a nominal 99%
target leaves about 0.9 pp recall on the table, and a 100% target has no
pruning benefit. The geometric assumption (uniform mass inside cells) does not
hold for SIFT/GloVe at this granularity. Quake evaluates APS mainly at a 90%
target on Sift1M and in its 12M system workload; at that operating point the
model has room to be conservative. At a 99% SLO, probe width is binding and APS
cannot safely substitute for it. The official run above confirms that this is a
property of the controller, not only of our flat-IVF transfer.

## 3. Execution is the reproducible advantage

Grouped execution is the component that transfers cleanly. At the same nprobe
and the same index, scanning each inverted list once for all queries in a batch
reduces process CPU and raises throughput:

| Dataset | Per-query CPU / QPS | Grouped CPU / QPS | Ratio |
|---|---:|---:|---:|
| SIFT | 1.000 / 100 | 0.193 / 518 | 5.18x |
| GloVe | 1.000 / 100 | 0.148 / 678 | 6.78x |

The paper reports a 6x latency increase when NUMA parallelism is disabled
(Table 5). We do not bind threads to NUMA nodes, so our absolute speedup is
smaller than a full Quake deployment, but the direction is the same. This is
also why a maintenance-only comparison can mislead: it holds the execution
model fixed while Quake's published system result changes both.

The grouped path had a software bottleneck of its own. The original
implementation merged the top-k one query at a time for every list-query pair.
On a 2048-list CANDOR index that merge was about 80% of scan time. Vectorising
the merge across the queries that share a list cut search CPU by 16-29% at
unchanged recall:

| Workload | nlist / nprobe | Before CPU | After CPU | Change |
|---|---:|---:|---:|---:|
| SIFT S3 | 512 / 48 | 36.56 s | 29.79 s | -18.5% |
| SIFT S5 | 512 / 48 | 33.99 s | 27.81 s | -18.2% |
| SIFT S3 | 1024 / 64 | 34.30 s | 26.08 s | -24.0% |
| CANDOR | 512 / 48 | 24.49 s | 20.51 s | -16.3% |
| CANDOR | 2048 / 96 | 29.55 s | 22.81 s | -22.8% |
| GloVe S3 | 512 / 384 | 242.08 s | 174.06 s | -28.1% |
| GloVe S5 | 512 / 384 | 230.36 s | 163.15 s | -29.2% |

This is an execution result, not a recall result. It matters for SHIFT because
the saved CPU is exactly the budget that can be spent on wider probing or on
maintenance in a matched-CPU comparison.

### Absolute latency: the C++ execution layer is a large constant factor

The official Quake backend was already exercised by the earlier SHIFT runner
on the SIFT streams (single thread, target 0.90, nlist 512). It reaches
0.79-0.88 ms p95 on S3/S5 with 0.92-0.93 recall and 25-29 s online CPU
(`results/final-writegate2/`). The Python IVF-Flat backend in this repository
at 4 threads and a comparable probe width reaches 3.5-4.2 ms p95, 0.89-0.90
recall and about 100 s online CPU.

This is not a controlled system comparison: the query counts and maintenance
configurations differ, and the Python harness records process CPU differently.
It is still useful as a magnitude check. A large part of Quake's published
latency advantage is the compiled partition storage, batched query execution
and NUMA-aware scheduling, not a different split rule. Any Python-only
maintenance comparison will underestimate that gap.

## 4. Target-aware probe width dominates maintenance in batch mode

The batch study (`bench-v19` to `bench-v23`) compares a per-query base, a
grouped base, a grouped high-nprobe baseline and a grouped target-0.99
configuration:

| Workload | Per-query base recall / search CPU / QPS | Grouped robust config | Grouped recall / search CPU / QPS |
|---|---:|---:|---:|
| SIFT S3 | 0.907 / 51.4 s / 361 | 1024 / 80 | 0.9968 / 29.9 s / 733 |
| SIFT S5 | 0.906 / 48.1 s / 384 | 1024 / 80 | 0.9973 / 28.3 s / 777 |
| CANDOR | 0.951 / 44.5 s / 417 | 512 / 64 | 0.9970 / 23.7 s / 866 |
| GloVe S3 | 0.862 / 234.6 s / 77 | 512 / 384 | 0.9995 / 174.8 s / 114 |
| GloVe S5 | 0.864 / 222.3 s / 82 | 512 / 384 | 0.9993 / 163.4 s / 122 |

All grouped rows use the vectorised merge; the per-query base is unaffected by
that change. The earlier GloVe 256-probe row was a mean-0.99 solution; the
worst-window requirement is 384. Maintenance under the grouped high/low
configurations tested in `bench-v19`/`bench-v26`/`bench-v28` costs 0.008-0.040 s
and changes
no recall. The low-probe plus maintenance test is even clearer: SIFT S3/S5 stay
at 0.9878/0.9876 and GloVe S3/S5 stay at 0.9537/0.9535 with or without Router
maintenance. Missing probes cannot be repaired by moving vectors.

## 5. Scale changes which mechanism is on the critical path

Quake's dynamic system results are on Wikipedia-12M and MSTuring100M. Sift1M is
used for static APS and microbenchmarks. Our dynamic streams are 0.65M-1.2M,
roughly one order of magnitude smaller than Quake's main workload and two orders
smaller than MSTuring100M.

We tested whether finer flat partitions recover Quake's multi-level advantage
at our scale. With a frozen index and grouped scans, `nlist` 1024 and 2048 do
not reduce the absolute number of partitions needed for a 0.99 worst-window
recall as fast as they reduce list size. The required nprobe grows with nlist,
so the scanned fraction stays near 50-75% on GloVe and 6-16% on SIFT/CANDOR
while centroid and per-list overheads grow. The full sweep below uses the
original row-wise
merge so all cells are measured with one implementation:

| Dataset / scenario | nlist 512 best 0.99 config | nlist 1024 best 0.99 config | nlist 2048 best 0.99 config |
|---|---:|---:|---:|
| SIFT S3 | 48: 0.9959 / 36.56 s | 64: 0.9946 / 34.30 s | 128: 0.9969 / 48.09 s |
| SIFT S5 | 48: 0.9963 / 33.99 s | 64: 0.9943 / 32.43 s | 128: 0.9963 / 46.94 s |
| CANDOR | 48: 0.9947 / 24.49 s | 96: 0.9969 / 33.30 s | 96: 0.9946 / 29.55 s |
| GloVe S3 | 384: 0.9995 / 242.08 s | 768: 0.9994 / 323.88 s | 1024: 0.9970 / 331.65 s |
| GloVe S5 | 384: 0.9993 / 230.36 s | 768: 0.9992 / 311.80 s | 1024: 0.9978 / 322.05 s |

Seed 48 alone made SIFT 1024/64 and CANDOR 512/48 look best. The multi-seed
check falsifies both strict-0.99 choices: SIFT 1024/64 falls to 0.989 on seeds
45-47 and CANDOR 512/48 falls to 0.986 on seeds 45-46. The robust operating
point is 1024/80 for SIFT S3, 512/48 for SIFT S5, and 512/64 for CANDOR:

| Dataset | Robust config | Robust 512/64 baseline | Change |
|---|---:|---:|---:|
| SIFT S3 | 1024/80: 0.9967 / 0.993, 109.63 s total, 723 QPS | 123.99 s total, 596 QPS | -11.6% CPU, +21% QPS |
| SIFT S5 | 512/48: 0.9968 / 0.992, 104.98 s total, 775 QPS | 1024/80 is 107.60 s, a 2.5% tie | no change |
| CANDOR | 512/64: 0.9963 / 0.992, 88.59 s total, 851 QPS | 1024/80 is 94.49 s, +6.7% | no change |

The update side must be charged. Doubling nlist raises CANDOR's insert
assignment cost from 41.96 s to 52.25 s, which reverses the 9.4% search-CPU
gain. Only SIFT S3 keeps a clear total-CPU win. SIFT values are summed over
seeds 45-47 and CANDOR over seeds 45-46. GloVe is the
clearest negative result. For the mean-0.99 target, 512 and 1024 lists both
need a 50% scan (256 and 512 probes). For the worst-window-0.99 target, 512 and
1024 lists both need a 75% scan (384 and 768 probes), while 2048 lists need
1024 probes (50%) at a much higher absolute cost. Finer partitioning changes
the absolute width but not the scanned fraction enough to pay for the extra
centroid and per-list overhead.

Integer SIFT/CANDOR vectors produce exact distance ties. The scan paths break
them arbitrarily, so recall carries about 0.05-0.1 pp noise; rows within 0.1 pp
of a threshold are borderline. The relative comparisons still hold because all
configurations use the same tie rule.

`nlist` 2048 always loses at our scale because the absolute nprobe doubles and
the 400-500-vector lists make each matrix multiply small.

This is the cleanest explanation of why Quake's multi-level design does not
transfer as a free win to a 1M benchmark: at 100M vectors, a 2048-list flat
index still has about 50K vectors per list, so centroid scanning is expensive
and leaf scans are large. A hierarchy can keep centroid selection cheap while
partitioning finely. At 1M vectors, a flat 1024-list index already has roughly
600-800 vectors per list; a hierarchy adds metadata and maintenance without
reducing the candidate fraction enough to pay for itself.

The 10M static pilot flips that trade. With the HuggingFace SIFT10M base and
200 exact-ground-truth queries, nlist 1024/64 gives 0.9965 at 39.4 ms and
5.60 s query CPU, versus nlist 512/32 at 0.9910, 39.5 ms and 5.73 s. nlist
2048/128 gives 0.9975 at 37.6 ms and 5.55 s. At matched ~0.997 recall, nlist
2048 APS 0.99 is the cheapest: 3.11 s and 33.9 ms, versus 4.07 s and 38.0 ms
at nlist 512. Finer partitions now pay for their extra centroids. The pilot is
static, so it does not test maintenance; the 1M dynamic result remains the
maintenance evidence. See `docs/SCALE_10M.md`.

The 10M dynamic growth run closes that gap. Initial 9M, eight windows of 100k
hotspot inserts, nlist 1024, max partition 12,000, official Quake maintenance:
171 splits, nlist 1024 to 1195, 163.12 s maintenance CPU. APS 0.99 total CPU
rises from 13.37 to 176.32 s (13.2x), and recall falls from 0.99625/0.993 to
0.99413/0.991. Fixed 64 rises from 22.11 to 182.39 s (8.2x) with no gain.
At 10M, maintenance is not a close call: it is 8-28x total CPU for zero or
negative recall benefit. See `docs/SCALE_10M_DYNAMIC.md`.

## Implications for SHIFT-ANN

1. Do not claim that maintenance is universally the lever. In batch mode, the
   measured lever is execution plus target-aware probe width.
2. Keep the vectorised grouped merge. It is a verified 16-29% CPU reduction at
   identical recall and makes the matched-budget comparison fairer.
3. Use `nlist` 1024 / nprobe 80 only for SIFT S3, where it saves 11.6% total
   CPU at a strict 0.99 worst-window target. SIFT S5 stays at 512/48, CANDOR
   at 512/64, and GloVe at 512/384. Do not use 2048 at this scale. Do not
   select on one seed, and charge insert-side assignment when changing nlist.
4. Treat APS as a 90% target component. At 99% the safe action is a calibrated
   fixed or target-aware probe width, not geometric early stopping.
5. Report the scale boundary explicitly. A 10M-100M replication is the next
   experiment that could change the maintenance conclusion; the current 1M
   result cannot speak for Quake's operating regime.

## Evidence

- Paper: Quake, OSDI 2025, pp. 153-169, arXiv:2506.03437. Sections 3-6,
  Table 5, Figures 4-6.
- Official code: `third_party/quake`, including
  `src/cpp/src/query_coordinator.cpp` (APS loop),
  `src/cpp/include/geometry.h` (cap-volume model), and
  `src/cpp/src/maintenance_policies.cpp` (split/merge/refine).
- Data: `reports/data/bench-v8/` (controlled maintenance), `bench-v12/`
  (held-out Router), `bench-v17/` (same-nprobe grouped scan), `bench-v19/` to
  `bench-v26/` (batch and target sweeps), `bench-v27*/` (granularity and
  vectorised merge), `bench-v28*/` (robust batch deployment with update cost),
  `bench-v31*/` (official Quake APS at 0.90/0.95/0.99, SIFT/GloVe),
  `bench-v32*/` (official Quake maintenance versus frozen, S3/S5),
  `bench-v33-sift10m*` (SIFT10M static scale pilot).
