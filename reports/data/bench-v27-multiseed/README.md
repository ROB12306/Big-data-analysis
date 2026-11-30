# Multi-Seed Partition Granularity

Date: 2026-11-30

- SIFT: seeds 45, 46, 47.
- CANDOR: seeds 45, 46.
- `partition_granularity_summary.csv`: search CPU only.
- `partition_granularity_total_summary.csv`: update plus search CPU.
- `selection_099.csv`: search-only selection, kept for audit. It wrongly
  chooses CANDOR 1024/80.
- `selection_total_099.csv`: authoritative deployment selection.

The total-ledger choice is SIFT S3 1024/80 (-11.6% CPU vs 512/64), SIFT S5
512/48, and CANDOR 512/64. CANDOR 1024/80 saves search CPU but loses on total
because insert assignment grows from 41.96 s to 52.25 s.
