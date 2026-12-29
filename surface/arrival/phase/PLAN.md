# Can a deliberate pause erase a useful timing observation?

In the [event-time test](../README.md), the longest irregular stop with a 50 ms pause was 114.57 ms. On leg two, callbacks 573 and 578 were on the same underlying 120 Hz grid. They were five ticks apart. The clock's check for two consecutive observations reset it to one at tick 578. When delayed packets 128 and 129 ran together, the next callback at 595 was also nonconsecutive. Packet 130 arrived with 5.918 ms until tick 597. The clock still did not authorize an installation. The app then could not make another change until tick 605.

## First change

Keep the requirement for two consecutive samples to establish phase. Preserve that qualification across a forward gap only if the previous observation was qualified, the gap is at most half a second, the new timestamp matches the elapsed number of ticks within 350 µs, and the callback interval still matches a 120 Hz period within the same tolerance. Re-anchor on the actual observed time. Reject invalid, stale, backward, repeated, shifted or unstable observations. Never retain qualification through a touch or an explicit clock reset.

Compare with the existing R owner on every previously recorded event script. Include 32 phases, direction changes, new contact and replacements. Record every step rather than just endpoint times. Keep exact contact and uninterrupted motion. On the original 5, 10, 20 and 50 ms pauses report the longest stop, changed and unchanged images, recovery step and movement error. Keep the cases in which the event is still withheld. Add held-out timing tests that vary the offset of the pause relative to the first sample. A scripted clock can test preservation rules, not demonstrate that a display will stay phase locked.

Further changes to the shape of interrupted movement are separate experiments. Do not credit them to phase retention. Keep the [prior cost](../cost/README.md) separate until the number of owner operations, continuations and per-event work has been checked.
