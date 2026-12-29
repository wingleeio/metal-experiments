# Keep exact pixels on the integer grid

Before timing, the first full sweep with `contentsCenter` failed in E at offset 241, row 655 on 2× cards. The earlier five probes missed that case. The unscaled geometry and source pixel comparisons passed. Keep the exact integer requirement.

The revised host selects nearest sampling for whole-pixel positions on E and F. Use linear sampling for fractional positions so glyphs and edges can cross a pixel boundary gradually. Cache the set of child layers on construction. Only change their sampling when crossing between the two cases. The original paths A through D keep their original sampling. This prices the combined change needed to pass the gate, including the additional filter mutations. The card replay has 80 such transitions. The list has 82.

Keep the same output targets, order, timing and acceptance limits. A timed run must verify final pixels as before. This technique requires explicit information about the sampled position and applies only to manual layer positioning. An independently running Core Animation curve could enter and leave the integer grid without an application update. It uses the original unsplit layers.
