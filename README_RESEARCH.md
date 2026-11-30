# SHIFT-ANN Research Pipeline

This repository now keeps the original DS4083 submission alongside a new,
reproducible full-scale evaluation. The original Notebook and PDFs are evidence
of the midterm state; they are not overwritten.

## Environment

```bash
python3 -m venv .venv  # or use the micromamba environment in this workspace
.venv/bin/pip install -e . --no-deps
# Quake is built from the pinned commit and patched for safe batch deletion.
```

The local environment used for the current runs is Python 3.11, NumPy 1.26,
Faiss 1.14, PyTorch CPU, and Quake commit
`0651c88c5c71343191ef06ee4ed292cb4a01e1aa`.

## Data

```bash
python -m shiftann prepare --dataset sift --root data
python -m shiftann prepare --dataset glove --root data
```

Raw HDF5 files are downloaded from ANN-Benchmarks and are intentionally ignored
by Git. Prepared splits, monitor centroids, and SHA-256 provenance are written
under `data/processed/`.

## Runs

```bash
python -m shiftann run --config configs/pilot-s3.yaml
python -m shiftann analyze --run results/pilot-s3s5-s42-v3
python -m pytest -q
```

The pilot configs use full SIFT1M, a 650k initial live set, 64 fixed monitoring
regions, one-thread search, and exact live-set Top-10 at every checkpoint.
S3/S5 hold out the hotspot region from the initial index and introduce it after
the drift boundary.

## Current Documentation

- `docs/PROJECT_AUDIT.md`: what the old evidence proves and does not prove.
- `docs/LITERATURE_MATRIX.md`: verified prior work and the decision-level gap.
- `docs/RESEARCH_PROTOCOL.md`: pre-declared workload, policies and gates.
- `docs/GO_NO_GO.md`: final held-out decision.
- `docs/CORRECTIONS.md`: how the full-scale evidence changes the midterm claims.
- `docs/BENCHMARK_EXTENSION.md`: three-benchmark external-baseline study,
  corrected S5 stream, baseline contracts, error analysis and SHIFT insights.
- `docs/SHIFT_ROUTER_V8.md`: Quake source-level diagnosis, APS negative result,
  and the three-way SHIFT-Router results.
- `docs/GROUPED_SCAN.md`: multi-query grouped-scan throughput experiment,
  the execution-side source of Quake's speed advantage.
- `docs/BATCH_STREAM.md`: dynamic batch-mode stream experiment showing that
  execution/scan width can dominate maintenance in batch deployments.
- `docs/GROUPED_STREAM_TARGET.md`: minimum grouped nprobe for a 0.99 recall
  target.
- `patches/quake-delete-map.patch`: correctness fix for the pinned Quake tree.

## Final Evidence

The held-out run is `results/final-test` (test query pool, seeds 45–47). The
final report and talk are:

- `reports/SHIFT-ANN_Final_Report.pdf` and `.docx`
- `reports/SHIFT-ANN_Final_Talk.pdf` and `.pptx`
- `reports/SHIFT-ANN_Evidence.zip` (window records, summaries, figures, docs,
  patch and SHA-256 manifest)

The measured answer is conditional: write-gated maintenance matches the
period-2 Clock in write-heavy S3/S5 and skips all maintenance in query-only S2,
saving about 1.1 s of scheduler CPU without quality loss. The fixed-region query monitor
adds 0.1–0.3 s and does not improve the decision, so it is reported as a
negative/boundary result rather than the final method.

## External Baselines and Three-Benchmark Extension (2026-11-30)

The extension is documented in `docs/BENCHMARK_EXTENSION.md` and tracked under
`reports/data/bench-v3/`.

```bash
python -m shiftann.benchmarks.run --config configs/benchmarks/final_sift.yaml
python -m shiftann.benchmarks.run --config configs/benchmarks/final_sift_s5.yaml
python -m shiftann.benchmarks.run --config configs/benchmarks/final_sift_baselines.yaml
python -m shiftann.benchmarks.run --config configs/benchmarks/final_glove.yaml
python -m shiftann.benchmarks.run --config configs/benchmarks/final_glove_s5.yaml
python -m shiftann.benchmarks.run --config configs/benchmarks/final_glove_baselines.yaml
python -m shiftann.benchmarks.run --config configs/benchmarks/final_candor_stable.yaml
python -m shiftann.benchmarks.run --config configs/benchmarks/candor_baselines_stable.yaml
python -m shiftann.benchmarks.combine --root results/bench-v3 --out reports/data/bench-v3
```

The extension includes DeDrift-Split, SPFresh/LIRE, Ada-IVF, Quake-Cost,
PeriodicLocal, PeriodicFull, GrowthScan, SHIFT, SHIFT-Budget, and
SHIFT-Arbitrate on SIFT1M, GloVe-1.2M, and a CANDOR-compatible SIFT stream.
Official-contract limitations are stated explicitly: only the earlier Quake
library runs are official; the four dynamic-maintenance baselines are
paper-reproduced; CANDOR is a compatible protocol rather than the official
PyCANDY harness.

The corrected S5 event order is insert-then-delete. Old S5 absolute results in
`results/final-writegate2` are superseded; see `docs/CORRECTIONS.md`.

