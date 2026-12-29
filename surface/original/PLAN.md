# Price the original renderer and the candidate on the same input

The [first card run](../baseline/REPORT.md) measures the whole live app once per configuration. The [kernel study](../tile/CONFIRM.md) uses fractional Smooth as its reference. The two have different denominators. This final comparison prices the actual classic retained path in `Scroll.command`, including its lower submission count, on the same GPU as the candidate. Use only private Metal output textures for timing.

## Controls

| Arm | Scene and API | Submitted positions |
|---|---|---|
| A | Original retained, classic Metal render pass | 830 from the original Scroll run |
| B | Direct operations, 32 × 8, Metal 4 compute | The same 830 positions and times |
| C | Smooth map, 32 × 4, Metal 4 compute | All 1,093 positions from the extended replay |
| D | Direct operations, 32 × 8, Metal 4 compute | 1,091 positions including the small tapered endings |

A to B isolates the renderer and API switch on identical images. A to D prices the whole change including the cost of 261 additional submissions. C to D compares the two fractional schedules. Never take the resource savings from B and the movement results from D as one configuration.

Check full-size BGRA output at all 830 integer positions with the original render pass and the direct kernel. Match the two fractional schedules against the independent linear reference through the existing full-image check. Count all submissions, including drawables without a presentation time in the original runs. Use the original relative commit times with one common duration. Sleep only to replay the recorded dispatch times in the offscreen test. Record every late start and all resource waits. Set the measurement thread to user-interactive QoS, as in the live presentation thread. Check its actual class. The prior timing harness used the default class and experienced timer coalescing. Avoided lateness in this harness cannot count as avoided display misses.

Use two private full-size destinations, the same slot-selection policy and completion feedback. Keep the retained renderer on its ordinary command queue and the compute variants on their Metal 4 queue. Warm up both slots. Test all orders of a four-arm balanced Latin square twice, in fresh processes. Capture process CPU, energy estimate, footprint, peak footprint, setup, GPU duration and its upper tail, wall submission time and gross device GPU power and energy. Keep all blocks. Stop on missing samples, serious thermal state, incorrect images or GPU failure. This analysis excludes the app event loop, motion decoding, drawable acquisition and presentation. A shorter GPU command cannot prove that a drawable reached the display on time.
