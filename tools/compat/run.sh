#!/bin/sh
# Run tools/compat/matrix.py in the Linux x86_64 container, with the corpus and the
# ROM library at their host paths (plan.json and the scripts name absolute paths).
# Build the image first: docker build --platform linux/amd64 -t corpus-compat tools/compat
# (with tools/retro-run/retro-run.c copied beside the Dockerfile; build.sh does that).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd -P)
lib=${ROM_LIBRARY:-/Volumes/Games}
exec docker run --rm --platform linux/amd64 \
  -v "$root:$root" -v "$lib:$lib:ro" -w "$root" \
  corpus-compat python3 -I "$root/tools/compat/matrix.py" "$@"
