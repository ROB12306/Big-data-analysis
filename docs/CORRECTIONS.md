# Corrections to the Midterm Artifacts

The midterm survey, deck and notebook are preserved as historical artifacts.
The full-scale study changes four claims:

1. **The 50k PILOT_NO_GO is not a test of adaptive maintenance.** The old
   workload had almost no headroom: Frozen recall stayed near the SLO target.
   The full SIFT1M workload creates a 40–50% tail-latency degradation while
   recall remains 0.91–0.93.
2. **The fixed monitoring lattice is not a demonstrated advantage.** It adds
   1–3% online CPU and does not beat a zero-monitor write gate. The lattice is
   useful as a diagnostic, not as the contribution.
3. **A tuned clock is not a strawman.** A period-2 Clock with six calls per
   12-window stream recovers the S3/S5 tail and is the strongest simple
   baseline. The correct comparison is a cost-quality frontier, not an assumed
   superiority over Clock.
4. **Query drift alone does not justify maintenance.** S2 skips all maintenance
   with no recall or p95 loss. The write activity, not query movement alone,
   determines whether maintenance has work to do.

The old Notebook reports and PDFs remain at their original paths. Do not edit
their measured tables in place; cite this file and the final report for the
reinterpretation.

