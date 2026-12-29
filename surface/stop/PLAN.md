# Check the end of a coast and the cost of each change

Keep the same replay, meter, test windows and two displays as the [first trials](../PLAN.md). Use four alternating blocks per display. Keep the earlier measurements, including the second display's different behavior in the [timing sweep](../wake/sweep.py). Test these comparisons in fresh processes.

* **Glide to map** repeats the complete change from the reference to indexed compute, bounded contact sampling and the six-step answer to a widely separated final packet.
* **Map to extended** changes just the processing of slow inertial increments. A new packet can arrive after the previous 67 ms response is over. Spend the distance already received for longer, up to 200 ms. The input direction and the position already received bound this extension. Merge any outstanding long step when a small end packet or a separate end marker arrives. Immediately cancel for direct contact. Require exact stops, no backward steps, no overshoot, smaller worst gaps and lower normalized variation. Count extra work per gesture and report delay as well as the largest step. Do not reward extra reports merely for making the cost per report smaller.
* **Extended to private** changes only the cached representation. Compare a Metal image prepared once with an optimized private texture to the indexed shader. Charge the extra storage. The private source won the offscreen GPU time comparison on the M4 Pro. Test whether it helps in a window on the M5 Max.
* **Extended to worker** changes drawable acquisition and submission. Use two drawables, a single asynchronous worker, bounded retries on the final position and the same Metal 4 shader. Measure direct age, movement onset, first reversal, point shortfall and step errors together. Drawable acquisition may block this worker. AppKit stays independent.
* **Extended to surface** uses the same extended coast with a cached Metal image. Timing applies to a visible column only. Include process peak and end footprint.
* Separately compare Glide, map and private at constant 1,375 px/s. No motion filters are active on this input.

Publish the power counter readings with the CPU and GPU measurements. Use the same strict general recommendation gate. Prefer a narrow opt-in experiment to a default chosen on the best single trial.
