# Review the saved Mac measurements

This folder contains Python analysis, the five completed window replays on an M5 Max and 192 offscreen trial summaries from two Macs. It has no benchmark executable and never starts a render loop. The 1,129 scheduled events are the public fixture. They do not come from anyone’s trackpad.

Run `./Review.command` on a Mac with Python 3.9 or later. For a frame viewer, run `./Review.command --html Trace.html`, then open that local file. Choose a new file name if it already exists. To check the copy, run `shasum -a 256 -c --quiet REVIEW.sha256`. The script reads the saved timing and power traces. The pixel checks come from the archived hardware readbacks. Nothing is uploaded.

The results describe the Mac that recorded the experiment, independent of the computer opening this folder. CPU and GPU times cover a full measured replay. Surface has timing for one column of the page. No GPU time was imputed to the remaining composition work.

The second table uses the same subpixel positions and request times for the redraw, full cached page and smaller cached page. It recomputes paired changes from per-run totals. All offscreen tables include Metal timestamps for the local compositor. For the raw GPU intervals and validation procedure see the [two-device measurement](https://github.com/wingleeio/metal-experiments/tree/main/surface/replica).

The third table compares the native input filter and the same 1,215 requested positions on a local clock. Each GPU ran eight paired blocks. Overruns count commands completing more than 8.33 ms after their requested time. The additional image comparison counts movement in the correct direction when a scripted pause delays the app. [Handoff and limitations](https://github.com/wingleeio/metal-experiments/tree/main/surface/relay)

The last table charges each of the 1,129 deliveries separately. It compares installing an eligible animation on receipt to redrawing each viewport. Early means the transaction flush returned before the intended sample on the replay clock. The last two lines use a separate test with pauses starting just before the sample. The M5 Max and M4 Pro power readings include other clients. Read the [event timing experiment](https://github.com/wingleeio/metal-experiments/tree/main/surface/arrival/cost) for outcomes by run order and the pooled measurements.

A later changing-list experiment coincided with a WindowServer crash. The cause is unresolved. Use the offline results on a work machine. [Report](https://github.com/wingleeio/metal-experiments/blob/main/surface/baseline/REPORT.md) · [Interruption record](https://github.com/wingleeio/metal-experiments/blob/main/surface/INCIDENT.md)
