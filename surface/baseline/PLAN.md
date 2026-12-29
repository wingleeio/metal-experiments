# Direct comparison with Scroll.command

**This protocol never started.** The [desktop interruption](../INCIDENT.md) ended live work. The earlier [single card replay](REPORT.md) is a different experiment.

The first phase kept the integer control and the long coasts in different blocks. Compare the actual starting point with both new variants in the same blocks, including the total cost of the extra motion during slow coasting. Use the original 1440 × 900 list on **each** physical display at 120 Hz. All paths receive identical replay packets instead of live wheel input. Keep the same two-second warmup, subsequent 13-second measurement request, process-visible window, meter, ordering and scoring rules as the [main protocol](../PLAN.md).

* Original uses the default split presentation thread, retained integer shader and classic Metal of [Scroll.command](../../lab/original.py).
* Extended uses [Smooth.command](../../lab/manual.py), the split presentation thread, indexed Metal 4 compute, first-slot reuse, confirmed initial paint, two real contact samples and a bounded extended coast.
* Surface uses the new response on an IOSurface cached with Metal. Only its left edge has drawable timestamps. Exclude it from any claim about whole-frame timings or GPU command cost.

Run four blocks of all three paths per display, reversing order in alternate blocks. Sum counts and report paired changes in total process CPU, application GPU duration, process footprint, energy and whole-GPU power. Give these totals priority over per-report costs because smoothing can add work. Record all zero and missing timestamps, contact shortfall, step errors, onset, P95 direct age, exact stops, maximum step, variation, peak distance outstanding and settling delay. Require the same general gate. Extending motion cannot be declared a free improvement. Preserve the actual integer reference.

For the whole-window paths, recover the exact positions used by the shader and include the preceding image for every measured stop. Repeat whole-image readback on the M5 Max at these offsets, checking integer equality against the original renderer and byte equality of all four fractional implementations. Measure the longest interval between changes in the actual image hashes. Keep a report of any discrepancies with ideal adjacent-row interpolation, including those larger than one level.
