# Reduce the end-of-momentum delay

The [five-path replay](../baseline/REPORT.md) exposed a 1.006 px remainder when the final event was sampled. Its first positive timestamp was 39.2 ms after the input. The original six increments consumed another 41.7 ms. The direct comparison is development data. Score the other archived full-window launches separately and include the irregular input and changing page. This is a comparison on recorded opportunities. Only the old paths have live timestamps.

## Motion contract

Keep native positions and flags. A new touch, a reversal or cancellation immediately takes control. No speculative distance. Change only the finish after an explicit momentum end. A zero-delta end is a real end. Carry the already committed position across the document seam. Cut off the old response when another gesture takes over. Keep the previous policy for residuals bigger than its 3.5 px bound. An update may spend at most one step even after callback starvation.

Test the unchanged extended response, immediate arrival, and distance-limited finishes targeting 0.4, 0.5 and 0.75 physical pixels per opportunity at 120 Hz. Use the shortest sequence of equal increments satisfying the limit. Control the number of steps at other nominal refresh rates. Keep the six-tick completion limit for larger residuals at 120 Hz. Use 0.4 as the first choice to preserve the peak direct comparison. Report faster alternatives even if they introduce bigger jumps. Evaluate worst changed-image hold, largest step, variation, time to half a pixel, exact rest and submission count. Track any change before the end marker or to direct contact. Explicitly include position steps caused by a recorded missing presentation.

## Reproduction

Feed the measured sample, target, event time, flags and position of each actual submitted frame through the native implementation. Reconstruct every old shader uniform to validate that the replay is faithful. Do not interpolate missing displays or create a new timestamp. Compare each candidate at those same recorded opportunities. If its first exact update has no presentation time, do not count it as shown. Report those cases separately. A live implementation might not get a retry at the same time. Mark the absence of evidence as a failure. Keep the first successful endpoint and separate any subsequent repeats from the time to exact rest.

Read back full-size Metal outputs at the new offsets and check against the linear reference. Measure actual step and changed-image intervals with those hashes, matching the [earlier checks](../stop/REPORT.md). Keep the two-pixel integer input and the older reference available. Treat shorter measured sequences as candidates for hardware cost tests, without treating them as new live evidence. Use no live windows on a work desktop after the [WindowServer incident](../INCIDENT.md).
