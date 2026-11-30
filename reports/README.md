# SHIFT-ANN Final Deliverables

| File | Purpose |
|---|---|
| `SHIFT-ANN_Final_Report.pdf` | 17-page English final report |
| `SHIFT-ANN_Final_Report.docx` | Editable report source |
| `SHIFT-ANN_Final_Talk.pdf` | 23-slide presentation |
| `SHIFT-ANN_Final_Talk.pptx` | Editable presentation source |
| `SHIFT-ANN_Benchmark_Extension_Report.pdf` | 3-page English extension report with external baselines and three benchmarks |
| `SHIFT-ANN_Benchmark_Extension_Report.docx` | Editable extension report source |
| `SHIFT-ANN_Benchmark_Extension_Talk.pdf` | 6-slide extension presentation |
| `SHIFT-ANN_Benchmark_Extension_Talk.pptx` | Editable extension presentation source |
| `SHIFT-ANN_Router_Update_Report.pdf` | 4-page SHIFT-Router, Quake-diagnosis and recall-monitoring update |
| `SHIFT-ANN_Router_Update_Talk.pdf` | 6-slide Router update |
| `SHIFT-ANN_Evidence.zip` | Raw window records, summaries, figures, docs, patch and SHA-256 manifest |

Version note: the Final Report/Talk include Appendix C/D with the vectorised
grouped merge, the multi-seed granularity correction and total-CPU budget
accounting. The Router Update report predates that execution change; its
grouped CPU values use the row-wise merge and must not be mixed with
`bench-v27`/`bench-v28` totals.
| `data/` | Git-tracked CSV/JSON copies of the final result tables and figures |
| `data/bench-v3/` | Three-benchmark external-baseline extension: combined windows, summaries, prediction analysis, maintenance effects and figures |
| `data/bench-v3/figures/` | SIFT1M, GloVe and CANDOR recall/p95 curves and cost-quality plot |
| `data/bench-v8/` | SHIFT-Router update, Quake-refinement ablation and corrected CANDOR calibration |
| `data/bench-v12/` | Held-out seed 48 validation for SHIFT-Router |
| `data/bench-v15/` | Closed-loop exact recall monitoring tradeoff |
| `data/bench-v16/` | Periodic exact recall monitoring tradeoff |
| `data/bench-v17/` | Multi-query grouped-scan throughput result |
| `data/bench-v18/` | Grouped-scan recall/CPU frontier under matched budgets |
| `data/bench-v19/` | Dynamic batch-mode stream comparison |
| `data/bench-v20/` | CANDOR batch-mode result |
| `data/bench-v21/` | Multi-seed SIFT/GloVe batch validation |
| `data/bench-v22/` | S1/S2 batch boundary validation |
| `data/bench-v23/` | CANDOR batch seed 48 |
| `data/bench-v24/` | Minimum grouped nprobe for mean-0.99 (GloVe worst-window needs 384) |
| `data/bench-v25/` | S1/S2 target-0.99 nprobe sweep |
| `data/bench-v26/` | Batch low-probe + maintenance test |
| `data/bench-v27-full/` | Full partition-granularity sweep (row-wise merge) |
| `data/bench-v27-optimized/` | Vectorised-merge Pareto points and target selection |
| `data/bench-v27-multiseed/` | SIFT/CANDOR multi-seed robust selection |
| `data/bench-v28/` | Robust batch deployment, SIFT/CANDOR |
| `data/bench-v28-glove/` | Robust batch deployment, GloVe |
| `data/bench-v30-sift/` | Multi-seed robust batch, SIFT |
| `data/bench-v30-candor/` | Multi-seed robust batch, CANDOR |
| `data/bench-v31/` | Official Quake APS at 0.90/0.95/0.99 targets |
| `data/bench-v31-s5/` | Official Quake APS on the S5 churn stream |
| `data/bench-v31-glove/` | Official Quake APS on GloVe |
| `data/bench-v31-glove-s5/` | Official Quake APS on GloVe S5 |
| `data/bench-v32-s3/` | Official Quake maintenance vs frozen, S3 |
| `data/bench-v32-s5/` | Official Quake maintenance vs frozen, S5 |
| `data/bench-v32-seed45-*` | Official Quake maintenance seed 45 replication |
| `data/bench-v31-candor/` | Official Quake APS on CANDOR |
| `data/bench-v32-candor/` | Official Quake maintenance on CANDOR |
| `data/bench-v32-glove-s3/` | Official Quake maintenance on GloVe S3 |
| `data/bench-v32-glove-s5/` | Official Quake maintenance on GloVe S5 |
| `data/bench-v31-candor-seed45/` | Official Quake APS on CANDOR seed 45 |
| `data/bench-v32-candor-seed45/` | Official Quake maintenance on CANDOR seed 45 |
| `data/bench-v32-seed46-*` | Official Quake maintenance seed 46 replication |
| `data/bench-v31-candor-seed46/` | Official Quake APS on CANDOR seed 46 |
| `data/bench-v32-candor-seed46/` | Official Quake maintenance on CANDOR seed 46 |
| `data/bench-v33-sift10m/` | SIFT10M static pilot, nlist 512 |
| `data/bench-v33-sift10m-nlist1024/` | SIFT10M static pilot, nlist 1024 |
| `data/bench-v33-sift10m-nlist2048/` | SIFT10M static pilot, nlist 2048 |
| `data/bench-v34-sift10m-dynamic/` | SIFT10M dynamic growth, no-split control |
| `data/bench-v34-sift10m-dynamic-maint/` | SIFT10M dynamic growth with 171 maintenance splits |

Final held-out run: `results/final-writegate2`  
Test query pool, workload seeds 45–47, SIFT1M, exact live-set Top-10.

The main measured result is conditional. Period-2 write-gated maintenance
matches the period-2 Clock in write-heavy S3/S5 and skips all maintenance in
query-only S2. The fixed-region query monitor predicts next-window p95 but does
not improve the maintenance decision enough to pay for itself.

The 2026-11-30 extension changes the conclusion from a universal write-gate
claim to a boundary claim. See `docs/BENCHMARK_EXTENSION.md`. The key numbers:

- SIFT1M S5: SHIFT-Budget 0.9057 Recall@10 / 3.90 ms p95 / 101.5 s serving CPU,
  versus Frozen 0.9008 / 4.16 ms / 102.2 s and PeriodicFull 0.9131 / 3.40 ms /
  210.5 s.
- SIFT1M S3: GrowthScan 0.9156 / 4.25 ms / 115.8 s; SHIFT-Arbitrate 0.9168 /
  4.34 ms / 125.8 s; Frozen 0.9026 / 3.94 ms / 106.7 s.
- GloVe S5: SHIFT-Budget 0.8714 / 14.37 ms / 372.5 s; Frozen 0.8634 / 16.13 ms
  / 411.0 s; PeriodicFull 0.8853 / 15.31 ms / 555.3 s.
- CANDOR protocol: SHIFT-Budget matches Frozen (0.9806 / 6.12 ms / 119.6 s) with
  zero maintenance calls; GrowthScan reaches 0.9948 but costs 196.9 s and
  10.27 ms p95. Diffuse writes make local repair untargetable.

