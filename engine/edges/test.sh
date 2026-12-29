#!/bin/bash
set -eu
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
flags=(-std=c11 -O3 -Wall -Wextra -Werror)
if [[ ${1-} == --sanitize ]];then flags+=(-fsanitize=address,undefined -fno-sanitize-recover=all);fi
cc "${flags[@]}" test.c -o "$work/test"
"$work/test"
