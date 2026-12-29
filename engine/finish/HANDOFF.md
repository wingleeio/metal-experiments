# Checking the scrolling layer through an interruption

**The shorter rule changed 124 of 20,655 full-size compositor samples. Every unchanged position reproduced its prior image hash.** This is the exact bounded header set compiled into the opt-in host by [application.sh](../../surface/relay/application.sh). At 120 Hz it installs known movement on receipt when the [guarded owner](../../surface/arrival/phase/README.md) accepts it. The system can keep moving the layer through a missed application sample.

The test paints the page with Dream and Metal. An offscreen Core Animation renderer samples its layers into a GPU texture at each scripted date, even when the application owner may not update. During validation a worker reads back the images. Both the dates and interruptions are supplied by the test. There is no window, vsync measurement or performance timing in this test.

| Interruption at the selected samples | Stops on the uninterrupted date | Slowest stop | Earlier than G |
|---|---:|---:|---:|
| None | 8 / 8 | 54.65 ms | 3 |
| 5 ms | 8 / 8 | 54.65 ms | 3 |
| 10 ms | 8 / 8 | 54.65 ms | 3 |
| 20 ms | 6 / 8 | 71.32 ms | 2 |
| 50 ms | 6 / 8 | 106.235 ms | 2 |
| 50 ms before delivery | 0 / 8 | 114.57 ms | 2 |

The on-time criterion is relative to **each rule’s own uninterrupted end**. The time starts at the last movement's source timestamp. Against [G](../../surface/arrival/admission/README.md) there were 15 earlier stops and no later ones across all 48 tests. The four late post-receipt cases are the second and fourth endings of the irregular script. Under 20 ms pauses each needed two additional periods. Under 50 ms pauses they needed seven and four. An input that had not been delivered could not be included in the handoff.

With the latest packet available and motion planned during a blocked sample, the rendered movement had the correct direction in **372 of 372** steps across the 5–50 ms cases. Of those, 347 matched the uninterrupted output byte for byte. On the 21 previously identified jump sequences the largest rendered step in the last 250 ms was 0.40224 px. The test also includes both orientations of interruption, replacement before the first key, and cancellation under two scale factors.

## Repeat without a display

From a [configured checkout](../../lab/METAL.md) run the following. Choose a new folder for each collection.

```sh
./surface/tile/build.sh
./engine/finish/handoff.sh
python3 -B engine/finish/handoff.py build/end-layer --collect
python3 -B engine/finish/handoff.py build/end-layer
```

The build checks arguments only in the demo. In the full checkout `python3 -B engine/finish/handoff.py` audits the archived captures. The shorter policy is selected by the optional `--bounded` relay flag in the experimental launcher. Default review remains offline because of the unresolved [WindowServer incident](../../surface/INCIDENT.md). No live host has been used to validate this change.

[Raw summary](handoff/summary.csv) · [Every endpoint](handoff/endpoints.csv) · [Blocked steps](handoff/steps.csv) · [21 difficult endings](handoff/jumps.csv) · [Changed positions](handoff/changes.csv) · [Header and image checksums](handoff/environment.json)
