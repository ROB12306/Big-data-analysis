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
- `patches/quake-delete-map.patch`: correctness fix for the pinned Quake tree.

