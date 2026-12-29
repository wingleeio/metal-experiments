#!/bin/sh
# Build a transferable source kit with the compiled Dream and Metal pieces.
set -eu
cd "$(dirname "$0")/.."
test "$(uname -m)" = arm64
DREAM_REPO="${DREAM_REPO:-../dream}"
DREAM="${DREAM:-$DREAM_REPO/target/fastrel/dream}"
export DREAM
kit="${1:-build/Glide}"
if test -e "$kit"; then echo "Choose a new output folder." >&2; exit 2; fi
umask 077
mkdir -p "$kit/build" "$kit/src" "$kit/scripts" "$kit/lab" "$kit/tests" "$kit/floor" "$kit/lab/fixtures" "$kit/physics" "$kit/surface/paint" "$kit/surface/baseline/data/cards"
OUT="$kit/build" ./build.sh
# Re-link the host locally on the destination so no host executable needs
# to be supplied. The SDK must include the Metal 4 headers.
rm "$kit/build/scroll"
cp build.sh Scroll.command Compare.command Glide.command Review.command Smooth.command Floor.command WheelProbe.command Replay.command check-glide.sh "$kit/"
cp lab/link-kit.sh "$kit/link.sh"
cp lab/KIT.md "$kit/README.md"
cp src/* "$kit/src/"
cp physics/README.md physics/observe.html physics/inspect_scroll.py physics/handoff.py physics/queueing.py physics/placement.py physics/apple_stubs.py physics/points.py physics/layers.py physics/device_curves.py physics/audit.py "$kit/physics/"
mkdir "$kit/physics/data"
cp physics/data/*.json "$kit/physics/data/"
cp floor/build.sh floor/context.sh floor/context.m floor/work.m floor/work.py floor/deltas.py floor/queue_memory.py "$kit/floor/"
cp floor/check.sh floor/check-link.sh floor/ledger.sh floor/ledger.m floor/pixels.m floor/stop_pixels.h floor/stop-offsets.txt floor/atlas.sh floor/atlas_control.h "$kit/floor/"
cp lab/fixtures/continuous.csv "$kit/lab/fixtures/"
cp surface/baseline/data/cards/* "$kit/surface/baseline/data/cards/"
for device in m5 m4; do
    dest="$kit/surface/replica/$device"
    mkdir -p "$dest"
    cp "surface/replica/$device/trials.csv" "surface/replica/$device/environment.json" "$dest/"
done
cp surface/check.sh surface/pixels.m "$kit/surface/"
cp surface/paint/check.sh surface/paint/pixels.m "$kit/surface/paint/"
cp tests/long.c tests/cadence.c tests/spans.c tests/glide.m tests/coast.c tests/gesture.c tests/flick.m "$kit/tests/"
cp scripts/display.m scripts/analyze.py "$kit/scripts/"
cp lab/recorded.py lab/energy.m lab/continuous.py lab/wake.py lab/finish.py lab/fixture.py lab/original.py lab/manual.py lab/wheel_fields.py lab/score.py lab/coast.py lab/gesture.py lab/paired_replay.py lab/view.py lab/trace.html "$kit/lab/"
{
    git rev-parse HEAD
    git -C "$DREAM_REPO" rev-parse HEAD
} > "$kit/REVISION"
(
    cd "$kit"
    shasum -a 256 REVISION README.md Scroll.command Compare.command Glide.command Review.command Smooth.command Floor.command WheelProbe.command Replay.command check-glide.sh build.sh link.sh src/* scripts/* tests/* lab/*.py lab/*.m lab/*.html lab/fixtures/* floor/* surface/*.* surface/paint/*.* surface/baseline/data/cards/* surface/replica/*/* physics/*.* physics/data/* \
        build/libscroll.a build/scroll.h build/scroll.metallib > KIT.sha256
)
printf 'Kit directory %s\nRun ./link.sh and ./check-glide.sh in that folder on the other Mac.\n' "$kit"
