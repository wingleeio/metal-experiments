#!/bin/sh
# Verify rejection at option parsing. No deliberate invalid Metal call.
set -eu
cd "$(dirname "$0")/.."
test -x build/scroll
dir=$(mktemp -d build/check-link.XXXXXXXX)
trap 'rm -rf "$dir"' EXIT
for request in target minimum grid; do
    status=0
    build/scroll --input clock --filter paced --metal4 --cards --driver split --mode glide-map \
        --present "$request" --csv "$dir/timing.csv" --seconds .25 --warmup 0 2>"$dir/error" || status=$?
    test "$status" -eq 2
    test ! -e "$dir/timing.csv"
    grep -q -- '--present' "$dir/error"
done
echo 'Timed requests on Metal display link rejected.'
