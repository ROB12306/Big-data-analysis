# SHIFT-ANN Final Deliverables

| File | Purpose |
|---|---|
| `SHIFT-ANN_Final_Report.pdf` | 7-page English final report |
| `SHIFT-ANN_Final_Report.docx` | Editable report source |
| `SHIFT-ANN_Final_Talk.pdf` | 10-slide presentation |
| `SHIFT-ANN_Final_Talk.pptx` | Editable presentation source |
| `SHIFT-ANN_Evidence.zip` | Raw window records, summaries, figures, docs, patch and SHA-256 manifest |
| `data/` | Git-tracked CSV/JSON copies of the final result tables and figures |

Final held-out run: `results/final-writegate2`  
Test query pool, workload seeds 45–47, SIFT1M, exact live-set Top-10.

The main measured result is conditional. Period-2 write-gated maintenance
matches the period-2 Clock in write-heavy S3/S5 and skips all maintenance in
query-only S2. The fixed-region query monitor predicts next-window p95 but does
not improve the maintenance decision enough to pay for itself.

