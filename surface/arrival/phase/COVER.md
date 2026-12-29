# The two-pixel jump

The [shifted tests](data/held.csv) revealed seven changes over a pixel inside the last quarter second. All were in the third continuous stroke with a 50 ms pause. This follow-up is exploratory.

In the 1,041 µs phase with a −3,000 µs shift, packet 807 assigned an eight-period response to the two-pixel movement at 10.725 s. Its duration was **66,666 µs**. At tick 1291 there was still a pixel to spend. A series of app pauses held the image through tick 1303. Two new movements arrived together. The filter limited its distance to target to 3.5 px, forcing a 1.5 px change at 1304. A second pause held the new image for six more samples. The next packet forced an additional two-pixel jump at 1311. Only the latter is inside the scored window. The clock had not moved the earlier impulses because they did not exceed eight periods.

## Proposed test

In addition to longer eligible impulses, allow a curve while any impulse has reached the maximum duration of the short filter. Use a 2 µs tolerance since the duration is twice a difference of microsecond timestamps. Keep the same bounds, clock, positions and interruption rules. Try it on top of P and D. A shorter impulse still uses its original shape. Use a staged decision so short movements accepted only at a callback cannot advance further than the reference at the next interruption.

Require uninterrupted equality in all 96 schedules and all interruption cases. Count extra installations, author calls and changed images. Re-evaluate the 320 exploratory schedules. Add a second set of 320 using phases halfway between the eight original phases, shifts of −4, −2, −0.25, +1 and +3 ms, both scripts and all four pauses. Count over-one-pixel steps over the final 400 ms as well as the existing 250 ms. Retain all shifts that withhold input. Check direction, timing, stalls, peaks and terminal steps. Treat timing improvements, work and motion costs separately. Do not claim savings from a reduction in call count.
