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
mkdir -p "$kit/build" "$kit/src" "$kit/scripts" "$kit/lab" "$kit/tests"
OUT="$kit/build" ./build.sh
# Re-link the host locally on the destination so no host executable needs
# to be supplied. The SDK must include the Metal 4 headers.
rm "$kit/build/scroll"
cp build.sh Scroll.command Compare.command Glide.command Replay.command check-glide.sh "$kit/"
cp lab/link-kit.sh "$kit/link.sh"
cp src/* "$kit/src/"
cp tests/glide.m tests/coast.c tests/gesture.c tests/flick.m "$kit/tests/"
cp scripts/display.m scripts/analyze.py "$kit/scripts/"
cp lab/original.py lab/manual.py lab/score.py lab/coast.py lab/gesture.py lab/view.py lab/trace.html "$kit/lab/"
{
    git rev-parse HEAD
    git -C "$DREAM_REPO" rev-parse HEAD
} > "$kit/REVISION"
(
    cd "$kit"
    shasum -a 256 REVISION Scroll.command Compare.command Glide.command Replay.command check-glide.sh build.sh link.sh src/* scripts/* tests/* lab/* \
        build/libscroll.a build/scroll.h build/scroll.metallib > KIT.sha256
)
printf 'Kit directory %s\nRun ./link.sh and ./check-glide.sh in that folder on the other Mac.\n' "$kit"
