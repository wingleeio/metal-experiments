# Can one paint replace the staging page and the conversion?

The [combined replay](../candidate/README.md) reduced end footprint on both GPUs. Peak process memory on M4 Pro nevertheless grew by 18%. Q paints a full-width IOSurface and then creates a second allocation in consumer order. While preparing the view table, the first source, secondary queue and command references may still be live.

Use one worker to encode the original page directly into the aligned backing of all viewport views. The shader shades each row in final orientation. Append the guard region as part of the same grid. Use the existing painting queue, let that worker retire before opening the interactive queue, and never allocate the intermediate IOSurface. Preserve the integer table, exact filtering, original dimensions and 32 MiB backing limit. No online pipeline compilation. Check every byte against Q on both Macs, including the wrap.

Compare four methods at the same 1,215 dates and 1,129 event deliveries on each Mac.

* F draws the original full page at every admitted position.
* Q prepares views from the intermediate image and uses compute for fractions.
* L prepares the table directly and uses exactly Q’s interaction path.
* A uses L and prepares at most one upcoming fraction in the same command, only when the owner has already committed to an independently running animation. Discard the offer on a new packet, different position, unfinished producer, different page, or expiry. The one additional aligned texture counts towards memory.

The primary comparison is L vs Q for startup CPU, paint GPU time, peak memory, end memory and retained motion. Compare A against L and all three against F using the [same timing and energy criteria](../candidate/PLAN.md), 8 paired normal blocks plus 4 stress blocks, and the [same per-deadline motion check](../../lab/playout/PLAN.md). Report unused work. Prefer the single paint for memory only if it reduces median paired peak footprint on both devices and passes exact images. Evaluate whole-GPU energy independently. Keep CPU time spent building the pipeline and bindings in the setup-inclusive totals.

This tests one immutable density and one scene family, using actual Metal execution. No display callback, final presentation or downstream texture reader is included.
