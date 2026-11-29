# Final SIFT1M result data

This directory is a Git-tracked copy of the final result tables. The working
copies under `results/` are ignored because they include caches and logs.

## Main run

- `final-writegate2/window_records.csv`: 468 rows, 9 streams, 4 methods,
  13 windows per stream.
- `final-writegate2/summary.csv`: per-scenario/method aggregate.
- `final-writegate2/streams.json`: stream hashes and event metadata.
- `final-writegate2/probe_calibration_*.json`: selected nprobe per stream.

## Derived tables

- `report-writegate2/seed_summary.csv`: per-seed results.
- `report-writegate2/aggregate_summary.csv`: median across seeds.
- `report-writegate2/paired_vs_clock.csv`: paired per-seed differences.
- `report-writegate2/figures/`: p95 and Recall trajectories.

## Additional comparisons

- `clock-sweep-2/`: period-2 Clock.
- `clock-sweep-8/`: period-8 Clock.
- `final-test-rebuild/`: final-checkpoint full rebuild reference.
- `final-writegate2-predictive/`: risk-to-next-window correlations and pairs.

The raw SIFT vectors are not stored in Git. They come from the public
ANN-Benchmarks SIFT1M HDF5 file and are reproducible with
`python -m shiftann prepare --dataset sift`.

