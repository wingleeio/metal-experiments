#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
mkdir -p build/compact
xcrun clang -std=gnu11 -O1 -Wall -Wextra -Werror -Ibuild -Isrc -fsanitize=address,undefined \
  -fno-sanitize-recover=all surface/compact/check.c src/Pack.c -o build/compact/check
build/compact/check
