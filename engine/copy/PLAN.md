# Can we bypass both the CPU patch and the fragment stage?

In the first four M5 Max blocks of the [consumer test](../consume/PLAN.md), a blit from the ring reduced GPU execution time and end memory but the median paired process energy increased. Compare four complete writes without assigning any interaction work to a CPU row cache. All four paths must provide the complete target on every admitted request. Do not reuse an earlier viewport image or change a single position.

* F draws the ordinary page to the destination.
* C paints a private source once, in consumer row order. Use one [Dream](../../src/scroll.dream) compute dispatch for each requested position, including whole pixels.
* H uses that same source and dispatch only for fractions. At integer positions blit one rectangle from the source, or two across a seam. Preserve the physical width and write each pixel once.
* K uses the [dictionary compute kernel](../../surface/arrival/dispatch/write.metal) on the revised motion. It reads a compact source and coverage atlas. It needs no GPU page paint.

Check the same 3,072 integer starts and all 1,215 requested positions. Require C and H to agree byte for byte. Check all four paths against the original interpolation and projection limits. Keep the same eight matched ordinary and four pressure blocks. Every path submits one command per accepted request. For H count split copies, integer and fractional costs and misses independently, including the first fractional sample after a run of integer motion. Include the last write, setup, process energy, both GPU power orders, end and peak physical footprint and the original timing and hold criteria. Compare C with H explicitly. Do not substitute a read-only handoff for this test. The compute paths require a shader-writable destination. There is no drawable.

Run on M5 Max. Include the M4 Pro if the work laptop reconnects. Treat an incomplete or interrupted run as unavailable, never as a zero cost result.
