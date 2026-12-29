#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/merge-check
for policy in lane merge; do
    exe=build/merge-check/$policy
    xcrun clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
        -fno-sanitize-recover=all -fno-omit-frame-pointer -O1 -g engine/$policy/test.c -o "$exe"
    "$exe"
done
