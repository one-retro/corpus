#!/bin/sh
# Build the corpus-compat image: Debian x86_64 with retro-run built for Linux.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
ctx=$(mktemp -d)
cp "$here/Dockerfile" "$here/../retro-run/retro-run.c" "$here/../retro-run/Makefile" "$ctx/"
docker build --platform linux/amd64 -t corpus-compat "$ctx"
rm -rf "$ctx"
