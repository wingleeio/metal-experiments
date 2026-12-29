# Dream Metal scroll lab for macOS

Use the folder that contains this file. Glide, WheelProbe and Floor save their local results in `results/`. The linked kit is ready when `build/scroll` and `build/display` exist. To link a new copy on an Apple silicon Mac with the macOS 26 or later SDK and Python 3.9+, run `./link.sh`. Verify the transfer with `shasum -a 256 -c --quiet KIT.sha256`.

### Start with your fingers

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
