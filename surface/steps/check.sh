#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
# Generate an independent set of positions, render every image through both
# Metal APIs and both shaders, and check the resulting timelines. No UI.
if [ ! -f build/libscroll.a ]; then ./build.sh; fi
case $# in
    0) folder=$(mktemp -d build/steps.XXXXXXXX);;
    1) folder=$1; mkdir "$folder";;
    *) echo "Usage: ./surface/steps/check.sh [new-output-directory]" >&2; exit 2;;
esac
printf "Results in %s\n" "$folder"
python3 -B surface/steps/report.py "$folder" --offsets
./floor/check.sh --stops <"$folder/cards.txt" >"$folder/cards.csv"
for name in list wide; do
    MTL_DEBUG_LAYER=1 build/pixels "--stops-$name" <"$folder/$name.txt" >"$folder/$name.csv"
done
python3 -B surface/steps/report.py "$folder" --write
python3 -B surface/steps/report.py "$folder"
head -n 1 "$folder/summary.csv"
grep -E '^(all|worker|display),' "$folder/summary.csv"
