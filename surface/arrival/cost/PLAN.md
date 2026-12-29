# Charge the immediate event path

The [first four-way test](../../relay/paired/README.md) sampled the latest contact at each requested position. The [event handler](../README.md) updates the layer immediately on finger input. On the continuous script, this means 1,222 mutations during the revised gesture compared with 982 in the sampled test. Neither fewer callbacks in a script nor a saved GPU pass alone establishes a resource saving.

## Keep movement fixed

Use the same 1,129 individual input deliveries and 1,215 output images for each client. Process every event, with the same flags, microsecond timestamp and subpixel target. Schedule events at their original delivery times and app/compositor samples at their nominal 120 Hz dates. Respect idle gaps. Only the existing direct viewport control can defer the Metal drawing to the next sample. The cached paths install each direct position as it arrives. Charge these layer changes, even when the next event overwrites one before the compositor samples. Compare the following four clients in eight balanced blocks on both GPUs.

* S renders each viewport in Metal with the 32 × 8 kernel, then composites the image.
* B moves the existing four-section Metal painting manually, using the same native motion filter.
* J can hand over an eligible curve at the next callback.
* R can hand over the same curve on event delivery. Require [the same timing checks](../Arrival.h), including the lead requirement.

Match every output position, including replacements and exact stops. Render all validation images with the same local compositor before timing. Verify both dimensions of correctness. Require the cached paths to agree with each other byte for byte and with the original locally rendered integer images. Check the same bounds for fractional positions. The pause experiments remain separate. No screen or display link in this kit.

## Time real calls

Drive application delivery and composition from one owner, using absolute clock waits for the replay only. The timer wakes for both events and composition in all four arms. The same logical script clock decides eligibility and sampled output even when the actual worker is late. Record actual event start and return times, actions, frame costs, proposed installation dates and missed opportunities. Never give an installation credit for being early when the call finishes past the intended local sample. Native layer updates have an explicit transaction flush in this harness so their CPU overhead counts. A normal application can batch changes until its run loop drains.

Measure whole-process CPU time, instructions, process energy, end and peak physical footprint, recorded application and compositor GPU command intervals and whole-device GPU energy. Count all time from the first scheduled event to the end of the replay, including late work. Report the new variant against the full redraw, the manual cache and the callback handoff. Keep the [same power test](../../relay/OVERLAP.md) and include every completed block. The shared meter cannot attribute watts to an app. The output is evidence about the cost and lead time of individual event dispatch under these conditions. It cannot establish live display cadence, AppKit wakeups or the system transaction deadline.
