#!/bin/bash
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
flags=(-I../edges -O3 -Wall -Wextra -Werror -std=c11)
if [[ ${1-} == --sanitize ]]; then flags+=(-fsanitize=address,undefined -fno-sanitize-recover=all); fi
cc "${flags[@]}" test.c -o "$d/test"
"$d/test"
cc "${flags[@]}" -DDM_SCALAR test.c -o "$d/plain"
"$d/plain"
