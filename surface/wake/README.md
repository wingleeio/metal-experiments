# Scheduling a Metal 4 scroll

For offline verification, use `python3 -B surface/verify.py` at the repository root. Live protocols below are for isolated sessions only. A later test was interrupted by a [WindowServer crash](../INCIDENT.md).

The first comparison found 16 missing clock periods on cards with the indexed shader and 14 with Glide. I tried to recover those periods without increasing input age. The short answer from two more blocks on each display is to keep the ordinary `CAMetalDisplayLink` option available. **The configuration that had a perfect short run on cards missed 98 periods on the list.**

## Steady movement

Same 1,375 physical px/s input and the same two display/scene combinations as the [primary comparison](../PLAN.md). Two fresh launches in opposite order per path per desktop. Gaps count missing nominal periods between positive presentations. This includes losses that did not produce a zero timestamp. See [list](data/clock0/summary.csv) and [cards](data/clock1/summary.csv).

| Call and acquisition | List gaps | Cards gaps | List CPU µs/report | Cards CPU µs/report |
|---|---:|---:|---:|---:|
| Glide | 9 | 5 | 246 | 279 |
| Indexed map | 6 | 2 | 241 | 240 |
| Map with two drawables | 12 | 2 | 222 | 242 |
| Map requesting latency 2 | 5 | 2 | 223 | 242 |
| Acquire ahead of a display tick | 15 | 2 | 270 | 258 |
| Hold one request if late | 35 | 2 | 257 | 261 |
| Same with minimum duration | 127 | 2 | 266 | 260 |
| Same with target time | 98 | 0 | 248 | 263 |

The last four cases drive the same shader from `CADisplayLink` and asynchronously call `nextDrawable` on another queue. A new tick supersedes an unfilled request. On the list, the target-time variant recorded 1,694 positive reports, zero unpresented reports and 98 skipped callbacks. The cards variant had 1,792 positives and no gaps or step errors. A rate computed from successful submissions alone would say 100% for both.

## Contact and wake from idle

All rows received the same 1,129 scheduled events. Clean windows are out of eight. Times are medians of the two launch medians. The first movement starts at the first nonzero event in each of five starts. These durations end at the drawable timestamp. See [list](data/contact0/summary.csv) and [cards](data/contact1/summary.csv).

| Method | List clean | List shortfall | List first movement ms | Cards clean | Cards shortfall | Cards first movement ms |
|---|---:|---:|---:|---:|---:|---:|
| Glide | 2 | 35 | 29.2 | 4 | 10 | 29.8 |
| Indexed map | 6 | 17 | 29.0 | 7 | 2 | 31.2 |
| Map accepting input until 1.2 ms before deadline | 5 | 10 | 29.4 | 6 | 1 | 34.5 |
| Acquire ahead with immediate wake | 2 | 35 | 23.3 | 6 | 1 | 27.8 |
| Hold one request | 2 | 62 | 28.9 | 7 | 1 | 22.4 |
| Hold one request with immediate wake | 4 | 29 | 26.2 | 7 | 1 | 19.9 |
| Two-drawable worker | 2 | 72 | 21.0 | 6 | 2 | 19.5 |

The worker uses input and finite settling steps to request drawables. It samples the latest eligible position after acquisition. The worker can block there. The main thread continues delivering input. Lower delay was repeatable here, but the list lost more positions than Glide. On cards, keeping a request with immediate wake saved about 11 ms versus indexed map, at 2.40% versus 2.20% of one CPU core. These small samples are screening results. Different content, display and time of day change together.

## Repeat on an active 120 Hz desktop

Build the [project](../../README.md#build-on-a-mac), `./lab/build-tools.sh` and then run from the repository root. Change the display number if needed. The experimental [patch](schedules.patch) applies to the [versioned host](../data/sources/c85bbeb.tar.gz) in the build directory. It leaves the main app unchanged.

```sh
./surface/wake/build.sh
python3 surface/wake/sweep.py clock build/wake-clock --screen 0
python3 surface/wake/sweep.py contact build/wake-contact --screen 1 --cards
python3 surface/report.py build/wake-clock build/wake-contact
```

The original measurements used the host before the later extended filter. The archived host hash, the patched file hash and the executable hash serve different purposes. The [offline audit](../verify.py) checks the base source and reconstructs the patch. Neither playback nor reconstruction sends any input to other apps.
