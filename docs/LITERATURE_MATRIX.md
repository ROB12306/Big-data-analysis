# Dynamic ANN Maintenance Literature Matrix

This matrix records what each paper actually evaluates. Bibliographic details
are checked against the primary paper, publisher deposit, or arXiv record.
Preprints are labelled as such and are not presented as peer-reviewed results.

| Work | Venue / status | Index | Maintenance decision | Trigger | Cost accounted | Drift / workload | Main limitation for SHIFT-ANN |
|---|---|---|---|---|---|---|---|
| Quake | OSDI 2025, pp. 153-169 | Multi-level IVF | Split, merge, refine, cost-model action selection | User call; fixed query count in evaluation | Maintenance and search separately; not per-partition monitoring | Skewed dynamic workloads | Scheduling and scope are explicitly future work; no decision-level budget comparison |
| Ada-IVF | arXiv:2411.00970, 2024 preprint | IVF | Per-partition re-cluster | Reindex score checked after update batches | Metadata tracking up to 20% of maintenance time | Churn and read temperature | Decides which partition, not a shared temporal budget; no scan-width alternative |
| SPFresh | SOSP 2023 | Cluster/posting + LIRE | In-place split, merge, boundary reassignment | Posting size and background policy | Background CPU, DRAM, tail latency | Streaming updates | Trigger is internal; no charged trigger comparison |
| DeDrift | ICCV 2023 | IVF/quantizer | Quantizer refresh | Drift measurement / rebuild policy | Accuracy vs distance computations | Temporal content drift | Focus is representation/quantizer drift, not maintenance scheduling |
| CrackIVF | PVLDB 18(11):3951-3964, 2025 | IVF | Incremental crack/refinement | Query volume and local search region | Initialization and cumulative query cost | Static setting, no distribution shift | Query-driven construction, not maintenance under drift |
| CANDOR-Bench | PACMMOD 4(1), 2026 | Multiple in-memory ANNS | Benchmark operations | None (protocol) | Ingestion, retrieval, update efficiency | Dynamic open-world streams | Does not make the trigger the treatment |
| When Data and Queries Misalign | DEEM 2026 workshop | Streaming ANNS | Analysis of data-query mismatch | None | Quality degradation | Distribution mismatch | Full text not obtained; cite as related work only |
| When to Repair a Graph ANN Index | arXiv:2607.00728v2, 2026 preprint | Graph | Local edge repair | Navigability signal | Matched repair count/budget | Bursty churn | Graph-specific; does not price monitoring or compare with scan width |
| REWEAVE | arXiv:2611.16060, 2026 preprint | HNSW | Edge rewiring | Query feedback and periodic rewiring | Degree budget, serving and adaptation work | Stationary skew and query drift | Graph edges, not IVF partitions; no shared CPU envelope |
| SIVF | arXiv/HPDC 2026 | GPU IVF | In-place mutation | None (system design) | GPU transfer and mutation latency | Streaming updates | Hardware-specific; no maintenance scheduler |
| CLIP / LSM-IVF | arXiv:2606.29968, 2026 preprint | IVF/LSM | Deferred background compaction | LSM levels | Pruning and throughput | Dynamic workloads | Compaction is not compared with scan-width allocation |
| IVF-TQ | arXiv:2605.17415, 2026 preprint | IVF + quantization | Partition refresh / codebook-free residual | Streaming batch | Bit budget and recall | IID ingestion and drift | Quantization stability, not maintenance scheduling |
| CIPBench | arXiv:2610.25108, 2026 preprint | Re-embedding pipeline | Which changed units need re-embedding | Change-history signals | Pre-embedding information boundary | Code repositories | Directly supports decision-level evaluation, but not ANN partition maintenance |
| FreshDiskANN | arXiv:2105.09613, 2021 | Graph + delta | Insert/delete/merge | Delta size policy | Update CPU, memory | Streaming updates | Structural repair, not temporal trigger |
| DiskANN | NeurIPS 2019 | Vamana graph | Static build | None | Build/query cost | Static | Static baseline |
| SPANN | NeurIPS 2021 | Partition + closure | Build-time placement | Build/merge | Memory and query cost | Read-mostly | Not a streaming trigger |
| Wolverine | PVLDB 18(7):2268-2280, 2025 | Graph | Search-path repair | Deletion event | Repair cost | Graph updates | Graph-specific repair |

## Gap Supported by the Matrix

No verified paper makes all of the following the experimental treatment:

1. a fixed IVF maintenance primitive,
2. a trigger policy compared against an actually-run periodic policy at matched
   realized CPU,
3. monitoring charged to the same budget,
4. query-time scan width as a competing use of the same CPU.

Quake names scheduling as future work. Ada-IVF prices monitoring but does not
treat trigger allocation as the treatment. The matched-budget negative result
covers graph repair only. CIPBench establishes the evaluation principle that a
signal's decision value must be measured directly.

## Verification Status

- Primary full text read previously: Quake, SPFresh, Ada-IVF, DeDrift,
  matched-budget study, CIPBench, CrackIVF abstract and introduction.
- Metadata-level only: CANDOR-Bench, misalignment workshop paper.
- Preprints: Ada-IVF, REWEAVE, SIVF, CLIP/LSM-IVF, IVF-TQ, CIPBench,
  matched-budget study.
- Do not write a specific number attributed to CANDOR-Bench or the DEEM paper
  until its full text is read.

## Baseline Reproduction Status (2026-11-30)

| Work | Primary text read | Official code | This repository's status |
|---|---|---|---|
| Quake (OSDI 2025) | Full arXiv v2 PDF | `marius-team/quake`, pinned and patched | Earlier SHIFT runs use the compiled library. The extension's `Quake-Cost` row is a reproduced cost-model splitter on the common backend. |
| SPFresh (SOSP 2023) | Full arXiv v1 PDF | `SPFresh/SPFresh` (SPDK/SPTAG stack) | LIRE-style split/merge/reassign reproduced on IVF-Flat. Official build not executed. |
| Ada-IVF (2024) | Full arXiv v1 PDF | No official release found | Paper-reproduced local indicator and local reindex. |
| DeDrift (ICCV 2023) | Full arXiv v1 PDF | No official release found; paper uses Faiss | DeDrift-Split reproduced: k largest + k2-k smallest, k2 clusters, K constant. |
| CANDOR-Bench (SIGMOD 2026) | Official repository README/runbooks; paper DOI metadata only | `DataSysResearch/CANDOR-Bench` cloned | Runbook-shaped SIFT protocol and exact dynamic GT in the common harness. Official PyCANDY/C++ harness not executed. |

Specific implementation notes from the primary texts:

- DeDrift-Split collects the `k` largest clusters, chooses `k2 = ceil(|L1|/mu)`
  (mu is the median cluster size), trains `k2` clusters on the union with the
  smallest clusters, and replaces those `k2` lists. The paper reports Split as
  robust to outlier content and Lazy as strong under smooth drift.
- Ada-IVF uses a per-partition indicator over size imbalance and centroid drift,
  weighted by read temperature, plus a global fallback. The paper reports
  update-throughput gains over LIRE, not a matched CPU-budget scheduling win.
- SPFresh/LIRE splits when a posting exceeds the maximum size, merges undersized
  postings, and uses the NPA conditions to reassign only boundary candidates.
  Its system result is for a billion-scale disk-backed index.
- Quake's maintenance action is admitted only when the change in its predicted
  partition cost is below a threshold; refinement is the dominant maintenance
  cost and adaptive partition selection handles changing nprobe.
- CANDOR's public runbook for SIFT starts at 50K and inserts in 2.5K batches;
  search is issued after the insertion phase. Our extension checkpoints every
  100K inserts so maintenance scheduling can be compared.

## Correcting the Gap Claim

The extension does not prove that no prior paper makes the trigger the
treatment. It supports a narrower statement:

> The public dynamic-IVF systems we could execute or faithfully reproduce do not
> jointly evaluate (i) a fixed local mutation primitive, (ii) monitoring and
> maintenance charged to one CPU ledger, (iii) scan-width growth as the competing
> action, and (iv) workloads that separate write concentration from live-set
> growth.

This is a protocol/measurement gap, not a claim that the underlying components
are novel.

## Quake Transfer Notes (2026-11-30)

Quake's primary paper separates four mechanisms that must not be conflated:

- partition maintenance guided by `C = sum A_j * lambda(s_j)`;
- neighborhood refinement after a split;
- APS, which sets nprobe per query from a geometric recall estimate;
- multi-level partitioning and multi-query batch execution.

The paper's maintenance ablation (Table 7, SIFT 1M, 90% target) reports 90.5%
recall and 86.3 s search for full Quake; NoRef reports 88.1% and 101.7 s;
NoCost reports 90.1% and 93.5 s; NoRej collapses to 66.2% recall. Its APS table
reports 91.2% recall at a 90% target with average nprobe 20.2 and 0.48 ms.

Our single-level IVF-Flat transfer disagrees with a naive "split is the win"
reading. Quake-Cost without APS has low p95 but loses 1.1 pp recall on SIFT.
Adding refinement (`Quake-Refine`) helps GloVe S5 and CANDOR but still loses
recall on SIFT. A centroid-radius early-stop, exact or quantile, did not reduce
scanned lists in 128-D SIFT. The correct conclusion is that refinement and
access-aware cost are necessary but insufficient without Quake's APS and
execution design.

The execution and granularity analysis is in `docs/WHY_QUAKE_WINS.md` and
`docs/PARTITION_GRANULARITY.md`. Two results bound the transfer:

- Grouped multi-query execution reproduces (5.18x SIFT, 6.78x GloVe); a
  vectorised merge removes another 16-29% of grouped search CPU.
- Finer flat partitions do not reproduce Quake's hierarchy benefit at 1M. At a
  multi-seed worst-window 0.99 target, SIFT S3 and CANDOR prefer nlist 1024 /
  nprobe 80, SIFT S5 stays at 512/48, and GloVe stays at 512/384. Quake's main
  dynamic results are on 12M-100M, where leaf lists are much larger.
- Official Quake APS (`bench-v31*`) is a 90%-class controller. On SIFT S3/S5,
  target 0.90 gives 0.93 recall at 12.5 partitions; target 0.99 gives 0.991
  mean but 0.984-0.987 min at 28.7 partitions. On GloVe S3, target 0.99 scans
  48.2 partitions and reaches only 0.826/0.744; fixed 256 reaches 0.986/0.980.
  The geometric estimator under-scans high-dimensional GloVe by roughly 5x.
- Official Quake maintenance at 1M (`bench-v32*`) does not rescue the 99%
  tail: S3 does 23 splits and adds 5.17 s for +0.03 pp mean / -0.07 pp min;
  S5 does 19 splits and adds 3.61 s for +0.20/+0.10 pp, but the minimum is
  still 0.985. Total CPU rises 83-107%. The 99% tail is a scan-width problem.
- 10M static pilot (`bench-v33-sift10m*`, HuggingFace SIFT10M): finer
  partitions win. nlist 1024/64 is 0.9965 / 39.4 ms / 5.60 s versus 512/32 at
  0.9910 / 39.5 ms / 5.73 s; nlist 2048/128 is 0.9975 / 37.6 ms / 5.55 s;
  nlist 2048 APS 0.99 is 0.9965 / 33.9 ms / 3.11 s. The 1M "2048 loses"
  result is a small-scale artifact.
- 10M dynamic growth (`bench-v34-sift10m-dynamic-maint`): 171 splits, 163.12 s
  maintenance CPU. APS 0.99 total CPU 13.37 -> 176.32 s (13.2x), recall
  0.99625/0.993 -> 0.99413/0.991. Fixed 64 22.11 -> 182.39 s (8.2x), no gain.
  At 10M maintenance is 8-28x total CPU for zero/negative recall benefit.

