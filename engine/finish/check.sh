#!/bin/bash
# Full-size offscreen textures with classic Metal and Metal 4.
set -eu
cd "$(dirname "$0")/../.."
if [ ! -f build/libscroll.a ]; then ./build.sh; fi
folder=$(mktemp -d build/ending.XXXXXXXX)
echo "Results in $folder"
python3 -B engine/finish/report.py "$folder" --offsets
./floor/check.sh --stops <"$folder/cards.txt" >"$folder/cards.csv"
for name in list wide; do
    MTL_DEBUG_LAYER=1 build/pixels "--stops-$name" <"$folder/$name.txt" >"$folder/$name.csv"
done
python3 -B engine/finish/report.py "$folder" --write
python3 -B engine/finish/report.py "$folder"
