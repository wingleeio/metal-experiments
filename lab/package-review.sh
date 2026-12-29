#!/bin/sh
# Read-only copy of the evidence and Python analysis. No application or GPU binaries.
set -eu
cd "$(dirname "$0")/.."
out="${1:-build/Review}"
if test -e "$out"; then echo "Choose a new output directory." >&2; exit 2; fi
umask 077
mkdir -p "$out/lab/fixtures" "$out/scripts" "$out/surface/baseline/data/cards"
cp Review.command "$out/"
cp lab/recorded.py lab/continuous.py lab/finish.py lab/fixture.py lab/wake.py lab/score.py lab/gesture.py lab/paired_replay.py lab/view.py lab/trace.html "$out/lab/"
cp scripts/analyze.py "$out/scripts/"
cp lab/fixtures/continuous.csv "$out/lab/fixtures/"
cp surface/baseline/data/cards/* "$out/surface/baseline/data/cards/"
for device in m5 m4; do
    dest="$out/surface/replica/$device"
    mkdir -p "$dest"
    cp "surface/replica/$device/trials.csv" "surface/replica/$device/environment.json" "$dest/"
    dest="$out/surface/relay/paired/$device"
    mkdir -p "$dest"
    cp "surface/relay/paired/$device/trials.csv" "surface/relay/paired/$device/environment.json" "$dest/"
    dest="$out/surface/arrival/cost/$device"
    mkdir -p "$dest"
    cp "surface/arrival/cost/$device/trials.csv" "surface/arrival/cost/$device/environment.json" "$dest/"
done
mkdir -p "$out/surface/arrival/data"
cp surface/arrival/data/endpoints.csv "$out/surface/arrival/data/"
mkdir -p "$out/surface/relay/paired/stalls"
cp surface/relay/paired/stalls/blocked.csv "$out/surface/relay/paired/stalls/"
cp lab/REVIEW.md "$out/README.md"
git rev-parse HEAD >"$out/REVISION"
(
    cd "$out"
    shasum -a 256 REVISION README.md Review.command lab/*.py lab/*.html lab/fixtures/*.csv scripts/*.py surface/baseline/data/cards/* surface/replica/*/* surface/relay/paired/*/* surface/arrival/cost/*/* surface/arrival/data/endpoints.csv > REVIEW.sha256
    ./Review.command
)
