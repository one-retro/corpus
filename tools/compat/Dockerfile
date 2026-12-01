# Linux x86_64 runner for the save-state compatibility matrix (tools/compat/).
# The buildbot keeps per-release cores only for Linux and Windows, so old cores run here.
FROM --platform=linux/amd64 debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential zlib1g-dev python3 p7zip-full unzip ca-certificates curl \
      libgl1 libegl1 libgles2 libgl1-mesa-dri libglu1-mesa \
      libstdc++6 libgomp1 libasound2 libpulse0 libudev1 libusb-1.0-0 libsdl2-2.0-0 \
      libavcodec59 libavformat59 libswscale6 libfreetype6 libopenal1 libvulkan1 \
    && rm -rf /var/lib/apt/lists/*
COPY retro-run.c Makefile /src/
RUN cd /src && cc -O2 -std=gnu11 -o /usr/local/bin/retro-run retro-run.c -lz -ldl -lm
