# Dream Metal scroll lab for macOS

**Use `./Review.command` on a work laptop.** A WindowServer crash interrupted a later live experiment. The cause is unresolved. [Incident details](https://github.com/wingleeio/metal-experiments/blob/main/surface/INCIDENT.md)

`./Review.command` reads the five saved M5 Max replays without a native build or live rendering. Run `./Review.command --html Trace.html` to make a self-contained viewer. The default `Smooth.command` entry point opens the same offline review. Use a new filename if the viewer already exists. A [smaller offline package](https://github.com/wingleeio/metal-experiments/blob/main/lab/REVIEW.md) has no renderer.

## Live experiments in an isolated session only

All live launchers below create real windows. Older commands have no offline guard. Keep them off a work desktop. Use the folder that contains this file. Smooth, Glide, WheelProbe and Floor save their local results in `results/`. The linked kit is ready when `build/scroll` and `build/display` exist. To link a new copy on an Apple silicon Mac with the macOS 26 or later SDK and Python 3.9+, run `./link.sh`. Verify the transfer with `shasum -a 256 -c --quiet KIT.sha256`.

### Indexed renderer

The live invocation is `./Smooth.command --live`. Hold the pointer over the lower-right window, wait two seconds, then flick and let it stop. Test a reversal and catch a moving coast. This uses the indexed full-window Metal renderer with fractional motion on slow momentum. The visible page is a small, repeating test scene.

For an equal-input comparison, use Terminal in this folder. Run the first command and scroll inside the window after warmup. Leave your fingers off the trackpad during the five automatic replays. The second command supplies a fixed 120 Hz card workload. The last two try a shorter coast and a lower-memory alternative interactively.

```sh
./Smooth.command --live --record-compare --power --seconds 12
./Smooth.command --live --bench --power --cards
./Smooth.command --live --filter settle --power
./Smooth.command --live --surface --power
```

Each local report includes CPU time, peak and final footprint, app GPU durations where available, the process energy estimate, and whole-GPU readings when supported. The surface path reuses a Metal image across two Core Animation layers. Only its synchronized left edge has drawable timestamps. Keep it separate from the four full-window timings. Use the same desktop and no screen recording. The power estimate includes other apps.

For a shorter comparison that controls for run order, run `./Smooth.command --live --record-compare --power --seconds 12 --against-glide --rounds 2`. Record one gesture. The app runs Glide, Smooth, Smooth and Glide in that order. This takes about 80 seconds including capture. Use `--rounds 4` for a second pair of blocks. To compare the full set in reversed order as well, omit `--against-glide`. Keep other workloads as steady as possible.

The first table in `Report.txt` groups replay results by path. `replays.csv` has one row per replay, excluding the capture. `vs-glide.csv` gives paired differences and counts for whole-window feedback only. Check the motion and age columns before treating a cost reduction as an improvement. Zero reports count submitted drawables with no presentation time. An absent submission is outside that count. There is no independent display timing for the entire Core Animation image.

To test a page whose colors change ten times a second, try `./Smooth.command --live --bench --update-stall 50 --power --rounds 2` at 120 Hz. Use `--record-compare --seconds 12` in place of `--bench` for your own gesture. The app compares a linear draw with a shared geometry index and small color buffers. Both paths use the same extended stop and input policy. Their paired differences go into `vs-linear.csv`. The requested 50 ms delay runs on the document queue. Set it to 0 for a changing list without injected delay. The static-page idle results do not apply to a page updating at 10 Hz.

Open `Report.txt` or `Trace.html` in the newest results folder. The local `motion.csv` stores relative vertical offsets, phases and timestamps. Keep it private. Reuse it with `./Smooth.command --live --replay path/to/motion.csv --power`. No upload is needed. Fixed-window scores apply only to the built-in 120 Hz benchmark. A variable refresh laptop may use a different cadence. The optional `--on-demand 2` tries a lower-latency worker at a requested 120 Hz. The list missed more contact positions with that worker on one test display.

### Inspect native input

1. Open **Glide.command**. Keep the pointer over the lower-right list. Wait two seconds and flick. Try a slow turn, a medium turn, catching a coast and letting one end naturally. **Scroll.command** keeps the earlier integer scroll for comparison.
2. Open **WheelProbe.command** and repeat the gestures. Leave the view unobscured. The probe captures relative input fields inside this view. It takes no screen recording. Open `Report.txt` in the printed folder. Inspect `Trace.html` for the frame sequence.
3. For a pause near rest, look at `coast-gaps.csv`. A long `pending` interval means movement was still outstanding. For `new_after_rest`, `before_change_ms` shows the wait for the next input after reaching the previous target. For a turn, `turn-travel.csv` separates path length lost before and after submission. `zero-contact.csv` isolates a new touch during momentum. A file appears only when there is corresponding evidence. [Field guide](https://github.com/wingleeio/metal-experiments/blob/main/physics/README.md#get-real-motion-evidence)
4. In Safari and Chrome separately, open `physics/observe.html` from disk. Choose **Go to middle**, then **Start recording**. Try the same motions, first with positions alone, then with passive wheel events. Save the local JSON if you want to compare runs. Browser sampling cannot measure native wheel phase or the time an image reached the panel.

### Compare renderer cost separately

The first command replays the vertical input you record in this view against linear Glide and the indexed renderer. The second uses a fixed card workload for a repeatable comparison. Run one command at a time from Terminal inside the kit. Avoid capture, profiling and other experiments during timing.

```sh
./Floor.command --mode glide-map --metal4 --record-compare
./Floor.command --mode glide-map --metal4 --bench --cards --power
```

The optional research reader uses an undocumented macOS interface. It estimates **whole-device GPU power**. Omit `--power` if unavailable. This shortcut always runs the reference first. Use the full study’s paired order for inference. Keep the same display, zoom, scene and power state. Retain failed and skipped submissions when comparing costs.

For offscreen pixel checks, run `./floor/check.sh --stops <floor/stop-offsets.txt >build/stops.csv`. It checks both APIs at 85 saved positions. The absolute image hashes can vary with the system font rasterizer. Use the [full report](https://github.com/wingleeio/metal-experiments/blob/main/floor/REPORT.md) for protocols and limits. Keep local gesture recordings private.
