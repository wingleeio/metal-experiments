# Charge the final consumer

The [ring comparison](../ring/PLAN.md) stops when the application can hand off a read-only Metal texture. A required final surface can change that decision. Before measuring the new work, freeze this question. On the same machines, movement, dates and checks, how much does each path cost through GPU completion of a dedicated 1,531 × 961 BGRA8 destination?

* F draws the prepared full page straight into the destination using the same full-screen triangle as the earlier control.
* P paints directly into a private GPU texture in document order during setup, with one duplicate row. It uses the same sampler, transform and final draw as F. No CPU-readable buffer, intermediate full-page texture or prebuilt views are needed for P.
* B acquires an [exact two-bank ring](../ring/DMRingPage.h) and uses a Metal blit to the destination.
* T acquires the same ring and uses a triangle with a single unfiltered texel read per fragment. This can target a render attachment.

Submit one command per accepted update. Reuse the final destination in order on a dedicated queue as in F. The two ring banks have disjoint writable storage. Choose the bank by command slot, retain the last reader, and reject reuse until command completion. Include admission, ring updates, encoding, CPU return and final GPU completion. Use the same cold starts, 0.1% ordinary miss limit, 300 µs CPU and 500 µs GPU P99 requirements, no application waits, burst delays, original deadlines and 7-of-8 power rule as [before](../edges/PLAN.md). Keep both launch orders, pooled and within-pair results. Charge preparation separately. A carryover to the final draw requires a cost win on that test itself.

Check exact integers at all 3,072 origins and all 1,215 requests. Require B and T to reproduce the same exact Q16 bytes as the original ring. Require F and P to match the independent interpolation reference within one code per channel and 0.004 physical pixels, with no lost move or reversal. Compare final-quarter-second movement including every missed position, the first fractional result after a long stretch of whole positions and any lost stops. Measure all 48 runs per Mac. This is a local GPU test. No drawable, presentation link, window, WindowServer timing or guarantee about scanout.
