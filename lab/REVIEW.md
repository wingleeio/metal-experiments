# Review the saved Mac measurements

This folder contains Python analysis and the five completed card replays on an M5 Max. It has no benchmark executable and never starts a render loop. The 1,129 scheduled events are the public fixture. They do not come from anyone’s trackpad.

Run `./Review.command` on a Mac with Python 3.9 or later. For a frame viewer, run `./Review.command --html Trace.html`, then open that local file. Choose a new file name if it already exists. To check the copy, run `shasum -a 256 -c --quiet REVIEW.sha256`. The script reads the saved timing and power traces. The pixel checks come from the archived hardware readbacks. Nothing is uploaded.

The results describe the Mac that recorded the experiment, independent of the computer opening this folder. CPU and GPU times cover a full measured replay. Surface has timing for one column of the page. No GPU time was imputed to the remaining composition work.

A later changing-list experiment coincided with a WindowServer crash. The cause is unresolved. Use the offline results on a work machine. [Report](https://github.com/wingleeio/metal-experiments/blob/main/surface/baseline/REPORT.md) · [Interruption record](https://github.com/wingleeio/metal-experiments/blob/main/surface/INCIDENT.md)
