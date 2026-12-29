# How much does the CPU spend reclaiming a frame?

The [original renderer comparison](../original/PLAN.md) uses Metal feedback to learn when a command allocator and its associated resources can be reused. Measure the cost of that choice at exactly the same gesture spacing. Leave the desktop and swap chain out of this experiment.

[Apple’s Metal 4 example](https://developer.apple.com/documentation/metal/drawing-a-triangle-with-metal-4) uses a shared event to manage resources. The queue's [signal operation](https://developer.apple.com/documentation/metal/mtl4commandqueue/signalevent%28_%3Avalue%3A%29) orders the signal after the preceding queue work. Test one event on one queue. Every commit gets a strictly increasing value. Check `signaledValue` once when a new sample arrives and prefer the first free allocator. No polling loop. A presentation thread must decline an update if both slots are occupied. For the **offscreen cost measurement only**, mark this case, wait with a timeout and charge the update instead of measuring a cheaper stream.

## Conditions

Use the direct 32 × 8 kernel, the full tapered schedules for both list and cards, two private targets, two independent allocator slots, and a user-interactive submission thread. Keep the position, dimensions, shader, due time and number of updates fixed. Use fresh processes in balanced order and warm both slots before the timer. Keep all samples, including late starts. Compare the following paths separately.

* F uses one commit feedback handler per update to return the slot to the CPU.
* E commits without feedback, then signals a shared event. The next submission can reclaim a slot whose value has passed. This path forgoes per-command error information. Treat that difference as a real limitation.
* Repeat F and E with a Metal 4 timestamp heap to bracket the dispatch. Keep these runs separate. Counter commands may change the GPU work. Measure the uninstrumented paths for process CPU, instructions, wakeups, energy and memory. A missing timestamp is never a zero-cost operation.

Run eight matched blocks per scene for both comparisons. Count all slot conflicts and require exact event progress. Before timing, compare a full-size readback for every position on the event path with the reference stream under validation. Confirm that the two slots are both exercised. Check the timed endpoints separately. Stop on image differences, timeouts, missing energy data, invalid commands or serious thermal state. Report the median of paired percentage changes and how often the cost was lower. Include raw gross GPU energy samples. Without a repeatable CPU or energy reduction at constant work, keep the simpler feedback path. Do not infer latency or presentation success from this comparison.
