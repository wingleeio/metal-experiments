# Check the component on both Macs

The [queue lifetime follow-up](../surface/arrival/slots/README.md) separated the classic render queue from the completed one-time compute queue. The component must do this by construction. Keep every other aspect of the final surface fixed for this measurement. Its purpose is to determine whether the saving survives in the actual API and whether abstraction, polling or changing the source affects performance.

| Control | Component | Surface |
|---|---|---|
| F | A | Full page from one IOSurface |
| X | P | Packed two-axis image created by the same compute function |

Use the same guarded input and nonblocking admission test as [the direct study](../surface/arrival/direct/PLAN.md). Issue one Dream draw into a shared BGRA8 texture. Require all 1,215 image records to equal the previous direct draw for that source on the same device. Check the 3,072 possible integer starts on every client. Use the same setup, eight normal phases and four stress phases. Count skipped and late requests. Compare A with F, P with X, and P with both full-page methods. Include lifetime peak as well as end memory. Treat the paired power rule and every-run timing checks exactly as in the [work laptop instructions](../lab/METAL.md).

A separate small test must cover non-aligned dimensions, output in both orientations, the seam, a newer publication replacing an older one, and backpressure. It is outside the timed trials. The component does not own input policy, physical presentation or a display clock.
