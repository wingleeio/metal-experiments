# Choose the four-pixel update for the compact banks

Before running the timed trials, use the grouped Q16 kernel for R and D. Keep S as the original scalar comparison. On this static paint, grouping neighboring pairs was faster even after charging for copying the newly exposed rows. Per-iteration times for this back-to-back kernel test are unrelated to interframe deadlines. The single full-page vector version V is an additional speed control here. It still needs the large backing and is excluded from the four-way timed comparison.

Median milliseconds across four ordered rotations, 1,215 positions each, including no-ops.

| Mac | Full scalar S | Full grouped V | One ring R | Two rings D |
|---|---:|---:|---:|---:|
| [M4 Pro](m4-kernel.csv) | 15.74 | 7.16 | 8.89 | 10.90 |
| [M5 Max](m5-kernel.csv) | 17.98 | 8.02 | 11.35 | 12.78 |
| [M5 Max with concurrent analysis](m5-concurrent.csv) | 35.03 | 13.41 | 12.80 | 20.95 |

The first M5 Max pass overlapped the holdout sweep and evidence verification. It includes interruptions of more than 10 ms. Retain it and repeat with both jobs finished. Verify all four methods against identical channel values on each host separately. Before comparing the actual Metal buffers, leave all four cold starts, all wraps and both presentation directions in the audit. Reproduce the development check with `./engine/ring/kernel.sh /path/to/kit` after an [edges](../edges) build. This kernel check uses the edges client to obtain the prepared page. It does not require compiling the ring client first.
