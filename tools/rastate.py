#!/usr/bin/env python3
"""RetroArch's save state file, made from a core's own state and taken apart again.

    rastate.py wrap CORE_STATE OUT [--plain]   RetroArch's .state from retro_serialize bytes
    rastate.py unwrap STATE OUT                the core's bytes back out of a .state
    rastate.py info STATE...                   what a .state holds

What RetroArch 1.22.2 writes when it saves a state (tasks/task_save.c,
libretro-common/streams/rzip_stream.c and trans_stream_zlib.c at tag v1.22.2):

  RASTATE container      "RASTATE" + version byte 1, then blocks, each a 4-byte id,
                         a u32 LE length, and the data padded with zeros to 8 bytes:
                         "MEM " (the core's retro_serialize bytes, the length unpadded),
                         then "END " with length 0. "RPLY" (before MEM, only while a
                         replay records or plays) and "ACHV" (after MEM, only with
                         achievements logged in) are absent in a plain save.
  rzip                   savestate_file_compression, on by default except on Windows
                         Phone: "#RZIPv" + version byte 1 + "#", u32 LE chunk size
                         (131072), u64 LE size of the whole container, then per 128 KiB
                         of container a u32 LE length and an independent zlib stream
                         (deflateInit2 level 6, window 15, memLevel 8, default
                         strategy, Z_FINISH per chunk).

No thumbnail: savestate_thumbnail_enable defaults to false except on x86_64
builds, and the universal RetroArch.app runs as arm64 on Apple silicon.

RetroArch also loads a bare core state (no RASTATE) and an uncompressed file;
unwrap accepts all four combinations.
"""

import struct
import sys
import zlib

RZIP_MAGIC = b"#RZIPv\x01#"
CHUNK = 131072


def _align(n):
    return (n + 7) & ~7


def container(core_state):
    n = len(core_state)
    return (b"RASTATE\x01"
            + b"MEM " + struct.pack("<I", n) + core_state + b"\0" * (_align(n) - n)
            + b"END " + struct.pack("<I", 0))


def rzip(data):
    out = [RZIP_MAGIC, struct.pack("<IQ", CHUNK, len(data))]
    for i in range(0, len(data), CHUNK):
        c = zlib.compressobj(6, zlib.DEFLATED, 15, 8, zlib.Z_DEFAULT_STRATEGY)
        z = c.compress(data[i:i + CHUNK]) + c.flush(zlib.Z_FINISH)
        out += [struct.pack("<I", len(z)), z]
    return b"".join(out)


def wrap(core_state, compress=True):
    """The bytes RetroArch writes for a core state (savestate_file_compression on by default)."""
    c = container(core_state)
    return rzip(c) if compress else c


def unrzip(data):
    if not data.startswith(RZIP_MAGIC):
        return data, False
    chunk, total = struct.unpack_from("<IQ", data, 8)
    pos, out = 20, []
    while pos < len(data):
        (n,) = struct.unpack_from("<I", data, pos)
        out.append(zlib.decompress(data[pos + 4:pos + 4 + n]))
        if len(out[-1]) > chunk:
            raise ValueError("rzip chunk larger than its header says")
        pos += 4 + n
    body = b"".join(out)
    if len(body) != total:
        raise ValueError(f"rzip holds {len(body)} bytes, header says {total}")
    return body, True


def blocks(c):
    if not c.startswith(b"RASTATE"):
        return None
    pos, out = 8, []
    while pos + 8 <= len(c):
        tag = c[pos:pos + 4].decode("latin-1")
        (n,) = struct.unpack_from("<I", c, pos + 4)
        out.append((tag, c[pos + 8:pos + 8 + n]))
        pos += 8 + _align(n)
        if tag == "END ":
            break
    return out


def unwrap(data):
    """The core's own state, from any file RetroArch would load as one."""
    body, _ = unrzip(data)
    b = blocks(body)
    if b is None:
        return body
    for tag, d in b:
        if tag == "MEM ":
            return d
    raise ValueError("RASTATE without a MEM block")


def main():
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "wrap":
        data = wrap(open(a[1], "rb").read(), compress="--plain" not in a)
        open(a[2], "wb").write(data)
    elif len(a) == 3 and a[0] == "unwrap":
        open(a[2], "wb").write(unwrap(open(a[1], "rb").read()))
    elif len(a) >= 2 and a[0] == "info":
        for p in a[1:]:
            data = open(p, "rb").read()
            body, z = unrzip(data)
            b = blocks(body)
            parts = ", ".join(f"{t.strip()} {len(d)}" for t, d in b) if b else f"bare core state {len(body)}"
            print(f"{p}: {len(data)} bytes, {'rzip' if z else 'uncompressed'}, "
                  f"{'RASTATE: ' if b else ''}{parts}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
