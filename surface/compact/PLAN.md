# Reduce the memory traffic at identical scroll positions

This is a texture-only Metal experiment after the [desktop interruption](../INCIDENT.md). No window, drawable, display link, remote rendering, user input or synthetic frame generation. It cannot score presentation.

Take the **first** extended list replay from the [stop study](../stop/data/contact0) and the single [direct card comparison](../baseline/data/cards). Recover all measured submitted positions and their commit times, including any with zero presentation times. Change only the rendering representation. The same Dream geometry, active area, input positions and amount of motion are mandatory. Retain the existing launchers and defaults.

* L draws the reference linear renderer for the identical fractional positions.
* M uses the existing Smooth compute map, the primary comparison.
* S collapses repeated 32-pixel owner vectors into one dictionary, with 16-bit references and a precomputed shading operation per owner.
* D stores the shading operation directly at every uniform cell and in the mixed dictionary. This trades bytes for fewer dependent loads.

Before taking timings, read back the entire image on the local M5 Max for every recorded submission and compare all candidates to M. Require exact equality in every channel. Exercise the last partial group of the odd card width, fractional glyph edges, repeated positions and wrap. Include a separate small scene and extra offsets for limits. Reject unrepresentable scenes at setup, without truncating a coordinate or an index.

For individual-frame costs, replay saved relative commit times on a benchmark thread. These are deadlines for starting offscreen work only. Use fresh processes, a common private two-texture pool for all paths of a given type, a Metal 4 queue and two slots. Warm up before charging a block, count reused slots only after completion, and include the final drain in the measured totals. Count late submissions and queue pressure. No skipping or extrapolation. Use four balanced orders so each renderer appears once in each position and all 12 directed transitions appear once within blocks. Report every arm including regressions. Compare paths only within a block and workload.

Measure actual CPU time, GPU feedback durations, process footprint, allocated resources, process energy estimate and gross GPU energy from the local meter. Changes in power alone can be noise. Use medians of within-block changes and counts of lower readings. Report CPU setup separately. A saving in the index alone does not establish a saving of the same fraction in process memory. A renderer that changes an image cannot qualify. The offscreen work has no display server pacing feedback and cannot establish that a new shader improves live scrolling.
