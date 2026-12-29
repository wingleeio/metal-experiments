# Cost to prepare one visible bank

In the [single ring](../ring/README.md), end footprint fell to about 26 MiB on M5 Max but the process still peaked around 165 MiB. Separate setup memory from the handoff and the final GPU reader. Use a fresh process for every observation. Capture process physical footprint, lifetime peak, graphics ledger, Metal allocations, CPU time, wall time and GPU time, with the same 1,531 × 961 viewport and original Dream page.

Use one implementation of the row cache. Factor two changes that might reduce peak or CPU preparation cost. First, cap the temporary worker queue at one command buffer instead of eight. Only one paint is needed. Second, paint 3,072 rows into a temporary shared buffer texture without the repeated 960-row guard or 3,072 extra bindings. The existing mirrored ring already handles wrapping and only needs the 3,072 independent rows. Never sample the paint before completion.

| Preparation | Worker queue limit | Full guard and intermediate views |
|---|---:|---|
| A | 8 | Yes |
| B | 1 | Yes |
| C | 8 | No |
| D | 1 | No |

Validate the two independent paint layouts against the full set of 1,215 reference images via real GPU readback. Compare the original, queue only, direct and combined variants in eight balanced blocks. Measure both before and after releasing the paint, then check one complete traversal on the real shared storage. Preserve all costs and peaks. These setup processes have no deadline or power claim. A measurement of preparation on M5 Max does not change the previously timed frame claims or qualify a different code path for other chips.
