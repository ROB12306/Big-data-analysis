# Periodic Exact Recall Monitoring

Held-out seed 48 comparison of online exact recall monitoring:

- every window, target 0.90/0.88;
- every third window, target 0.90/0.88.

Every-3 monitoring cuts monitor CPU by about 3x, but serving CPU and p95 are
still higher than the open-loop Router. It is a fallback for strict recall SLO
with latency slack, not the main method.

Key pairs:

- SIFT S3 Router 0.9098 / 4.468 ms / 112.95 s; every-3 target 0.88 0.9209 /
  5.997 ms / 135.63 s.
- GloVe S3 Router 0.8434 / 13.141 ms / 333.87 s; every-3 target 0.88 0.8782 /
  17.752 ms / 475.37 s.
