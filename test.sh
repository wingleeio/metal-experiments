#!/bin/sh
set -eu
cd "$(dirname "$0")"
DREAM="${DREAM:-../dream/target/fastrel/dream}"
OUT="${OUT:-build}"
if ! test -x "$OUT/scroll"; then echo "Run ./build.sh first" >&2; exit 1; fi
"$DREAM" fmt --check src/scroll.dream src/motion.dream models/coverage.dream models/rebase.dream
"$DREAM" test src/scroll.dream
"$DREAM" test models/coverage.dream
"$DREAM" test models/rebase.dream
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc -I"$OUT" tests/policy.c "$OUT/libscroll.a" \
  -framework Foundation -framework Metal -o "$OUT/policy"
"$OUT/policy"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc -I"$OUT" tests/pack.c src/Pack.c "$OUT/libscroll.a" \
  -framework Foundation -framework Metal -o "$OUT/pack"
"$OUT/pack"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc tests/cadence.c -o "$OUT/cadence"
"$OUT/cadence"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc tests/long.c -o "$OUT/long"
"$OUT/long"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc tests/finish.c -o "$OUT/finish-tests"
"$OUT/finish-tests"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc -Isurface/coast tests/coast_plan.c -o "$OUT/coast-plan-tests"
"$OUT/coast-plan-tests"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc -Isurface/bands -I"$OUT" tests/bands.c \
   "$OUT/libscroll.a" -framework Foundation -framework Metal -o "$OUT/band-tests"
"$OUT/band-tests"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc -Isurface/steps tests/steps.c -o "$OUT/step-tests"
"$OUT/step-tests"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc -Isurface/relay tests/relay.c -o "$OUT/relay-tests"
"$OUT/relay-tests"
mkdir -p "$OUT/overlap"
patch -s -o "$OUT/overlap/Relay.h" surface/relay/Relay.h <surface/relay/paired/overlap.patch
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc -I"$OUT/overlap" -DTEST_OVERLAP tests/relay.c -o "$OUT/overlap-tests"
"$OUT/overlap-tests"
xcrun clang -Wall -Wextra -Werror -O2 -std=gnu11 -Isrc -I"$OUT/overlap" -Isurface/arrival tests/arrival.c -o "$OUT/arrival-tests"
"$OUT/arrival-tests"
python3 -m unittest discover tests
"$OUT/scroll" --verify --width 1440 --height 900
"$OUT/scroll" --verify --width 987 --height 561
"$OUT/scroll" --verify --width 800 --height 3072
MTL_DEBUG_LAYER=1 "$OUT/scroll" --verify --width 3024 --height 1964
"$OUT/scroll" --verify --cards --width 1191 --height 713
MTL_DEBUG_LAYER=1 "$OUT/scroll" --verify --cards --width 2608 --height 1731
