# SHIFT-ANN Project Audit

Date: 2026-11-29  
Scope: `Group-project.zip`, `shift-ann-dynamic-vector-search.ipynb`, and the
course submission tree extracted locally to `Group-project/` (not tracked).

## Verdict

The midterm artifacts are complete as a proposal and literature survey, but the
experimental evidence does not test the stated research question. The existing
negative result is valid for the workload that was run. It is not a
paper-level test of adaptive IVF maintenance because the workload, search
configuration, and budget protocol remove most of the effect being studied.

## Existing Evidence

| Artifact | What it establishes | What it does not establish |
|---|---|---|
| `pilot_gate.json` | `PILOT_NO_GO`; S3 qualifies in 1/3 seeds, S5 in 0/3 | No general failure of adaptive maintenance |
| Held-out evaluation | Frozen passes the Clock-relative engineering rule in 12/12 workloads, SHIFT-Gate in 4/12 validation and 2/12 native replay | Not a matched-CPU comparison; Frozen is allowed to spend zero maintenance |
| Monitor Lite | 360/360 identical decisions; 6.36% held-out monitor CPU saving; maximum risk difference 0 | The remaining monitor cannot be treated as free |
| Maintenance diagnostic | 29/36 structural actions; 5/36 positive joint quality-cost benefit | The 5 positive pairs were all skipped by the risk rule |
| Break-even analysis | 29/36 finite conditional estimates; 24/36 quality-qualified | Uses a constant per-request saving assumption, not a realized schedule |
| Native variability | 14/24 paired maintenance calls produced different structural outcomes | Paired quality differences are partly backend variability, not only scheduling |

## Load-Bearing Problems

1. **No degradation headroom.** The current index starts with 20,000 vectors,
   grows to at most 35,000, uses 128 partitions, and scans 8 partitions. Frozen
   Recall@10 stays near 0.90. Maintenance can only move a metric that is already
   at its target.
2. **No true data drift.** S3 and S5 resample the same SIFT subset. They change
   the spatial mix of requests and inserts, which is a controlled reweighting,
   not new content. The report must call this a controlled workload.
3. **Trigger opportunities are artificially sparse.** Every policy may maintain
   only in windows 5, 10, and 15. The adaptive policy cannot decide to act in
   the other nine windows, so the treatment is a three-decision filter.
4. **No matched budget.** Clock is not run at the realized maintenance-plus-
   monitoring cost of SHIFT. `matched_budget_verified` is false in the saved
   status, and the report correctly says so.
5. **Monitoring is expensive relative to the repair.** The high-precision
   monitor saves only 6.36% of its own CPU. Maintenance costs tens to hundreds
   of milliseconds while online query CPU is seconds.
6. **No second lever.** Saved maintenance CPU is not reallocated to query-time
   scan width. The current method can only spend less, not spend better.
7. **One backend and one scale.** Quake commit `0651c88...` is pinned, which is
   good, but the evidence is from a 50k SIFT subset on a four-core Kaggle CPU.

## Reusable Assets

- Exact live-set ground truth implementation, including deleted and inserted
  ID checks.
- Deterministic S0/S2/S3/S5 event generator and stream hashing.
- Quake Python wrapper and maintenance timing hooks.
- Verified bibliography and claim ledger in the local archive
  `Group-project/SHIFT-ANN/lit/` (not tracked).
- Course-facing survey and deck, which can be revised after the new evidence.
- Existing negative results, which must be preserved rather than overwritten.

## Corrections Adopted in the New Study

- Use full SIFT1M and GloVe-1.2M splits, not a 50k sample.
- Calibrate `nprobe` to initial Recall@10 around 0.92 while evaluating against
  an SLO target of 0.90, creating measurable headroom.
- Make maintenance possible in every window; compare actual realized CPU.
- Charge monitoring and extra probe work to the same ledger as maintenance.
- Add a query-time scan action so maintenance competes with a second way to buy
  quality.
- Evaluate on held-out query and workload seeds; do not tune on them.

## Experiment Status

The replacement package is under `shiftann/`. It has prepared full SIFT1M and
GloVe splits, built Quake from the pinned commit, passed an exact-ground-truth
smoke test, and is running full-scale pilots. Results are written under
`results/` and are not yet final.

