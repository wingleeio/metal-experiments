# Does the encoder type decide the physical cost?

The [full page](../direct/README.md) had the lowest rate of late local output and used 18.02 MiB for its source. The dictionary used 0.82 MiB. The diagnostic trace on M5 Max showed about 190 MiB added at first render even on a bare dictionary. The earlier [tile timings](../../tile/README.md) used compute. Measure the same **entire event stream** with exactly one draw or one compute dispatch to the app-owned output. Does switching the last command reduce total memory including peaks? What does it cost in GPU time, CPU time, process energy, whole-GPU power and missed requests?

| Source | Render pass | Compute pass |
|---|---|---|
| Shared full page | F, one triangle | T, Dream `scroll_compute` at 32 × 4 |
| Dictionary and R8 atlas | D, one triangle | K, Dream `scroll_lookup` at 32 × 8 |

Keep the same guarded input, first paint, shared BGRA8 destination, direction, dimensions, single command, two-slot policy and submission times as the [direct experiment](../direct/PLAN.md). Switch render-target to shader-write permission for T and K. A framebuffer-only drawable cannot use this route. Any extra conversion to a display surface would have to be priced separately.

Before timing, require every integer origin to match and all 1,215 sample checks, including their hashes, to match each source's render pass on the same GPU. Preserve the [direct study](../direct/PLAN.md) image rules for the two sources across one another. If a render/compute pair fails, report the mismatch and stop that comparison. Use eight reversed-order normal blocks on separate input phases and four additional stress blocks. Report every skip and every late completion on the original 1,215-request denominator. A skip is always a miss. Compare T and K with their original drawings, K and D with F, and K with T. For normal power require lower integrated whole-GPU energy in at least seven of eight pairs, both ordering medians lower and lower pooled power including every interval. Give priority to meeting the normal miss, submit and execution goals on **both** machines before selecting on footprint.

This experiment follows the first diagnostic memory traces. The timed [queue test](../slots/PLAN.md) was in progress at design time. No new window will be opened.
