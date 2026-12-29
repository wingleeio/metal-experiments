# One application-owned render target

Some surfaces require the app to produce a Metal texture for each new position. Compare four ways to produce that same texture with the [guarded motion](../phase/README.md) and [two nonblocking slots](../admission/PLAN.md). Use all 1,129 deliveries and 1,215 original requests per run. The output is a shared, offscreen 1,531 × 961 BGRA8 render target in identical orientation. No display link, application or test window. This comparison dates from the start of the admission experiment, after its probe and before running the new implementations.

1. **N** uses the local Core Animation compositor. It is the same control as N in the admission study. The app installs any known motion for the compositor to execute.
2. **F** renders a full-screen triangle with Dream, sampling the same full-width Metal page directly.
3. **X** also samples a texture, after collapsing constant regions along *both* axes. Derive the coordinates from cut points in the geometry, including all glyph interiors. Keep an extra first row at the wrap. Preserve the exact fractional phase when crossing the end of a constant run. This path should remove the need to create extra layer objects for the narrower page.
4. **D** uses the existing scene dictionary and R8 atlas with a fragment function. It reconstructs geometry for the requested sample without a full-size backing. It does not require a shader-writable target.

All direct paths use one Dream draw into the destination. They price every input and advance the same filter. They rely on the **app** making these draws. They cannot keep an animation moving while the app is unavailable. They are relevant to an application-owned final pass such as a custom compositor or canvas. Drawing that target into a window would incur additional work. Comparing this with moving an onscreen cached layer whose sampling is handled by the system requires live measurement.

## Decision rules

Compare every requested image including the fractional steps to the original integer Metal images. Require exact integer images, at most one channel level of deviation from the mathematical interpolation, at most 0.004 px projection error and no lost or reversed movement relative to the validated full page. Check hash stability at repeated coordinates. Keep failed image checks visible. Test all 3,072 row origins on new eligible compact representations including the wrap. Any path failing the screen has no claim of equal image quality. Keep performance data separate from those failures.

Test normal input first, eight balanced blocks with the two opposite orders balanced within each pair, all clients on each phase. Then use four blocks of the [stress tape](../admission/schedule.py) including all recorded M4 entry delays and slot pressure. Apply the same N decision to every candidate. Charge every skip, stale request and late GPU completion, including the worst trial. Timing runs perform no readback during the loop. Always verify the final image.

Report setup cost and peak footprint separately from the hot path. Count storage retained by the app for the source, including any lookup arrays, and measure end physical footprint. Report the CPU time, GPU intervals, process energy, GPU rail and paired changes. A faster path with more missed dates is a tradeoff. Use the prior [whole-GPU rule](../../relay/OVERLAP.md) on the eight normal pairs only. Shorter GPU spans do not prove lower GPU power. A separate balanced energy test would need its own reference and controls.
