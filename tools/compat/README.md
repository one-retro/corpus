# tools/compat: save state compatibility across builds

Measures which builds of a libretro core load each other's save states. Results
in `COMPAT.md` at the corpus root.

    tools/compat/build.sh                      # the Linux image (retro-run built in it)
    python3 -I tools/compat/prepare.py --per-core 2   # pick entries, find ROMs (host)
    tools/compat/run.sh run -j 22              # Linux builds: replay, save, load all pairs
    python3 -I tools/compat/matrix.py host     # the macOS core loads every state
    tools/compat/run.sh compare                # results/<core>.jsonl from the run folders
    python3 -I tools/compat/report.py [--epochs | --markdown] [CORE ...]

**Cores.** `.cache/compat/cores/<release>/` holds the `.so` files of the
buildbot's `stable/<release>/linux/x86_64/RetroArch_cores.7z`, and `nightly/`
the day's `nightly/linux/x86_64/latest/` builds of the cores in the plan. Only
Linux and Windows keep per-release cores; macOS keeps only the app. Releases
that ship the same binary (by sha1) count as one build.

**One entry.** For each build, the entry's script is replayed with its options,
device and starting save, and the state saved at its end (`gen/<build>/A.state`,
the core's own bytes). The corpus's own state, made by the macOS arm64 nightly,
is a further source, `mac`. Then every state is loaded in every build
(`load/<source>__<build>/`): system RAM is dumped right after the load and
after 180 frames with no input, and the frame shot. The same build's load of
the same state is the reference; B's run from power-on (`fresh/`) is what an
ignored load looks like; and each build loads its own state twice (`again/`)
to know whether it replays it the same way.

**Why RAM right after the load.** The frame alone mixes up a state read wrongly
with a core that draws differently (Gambatte 1.17 changed its palette default).
RAM equal right after the load says the state's memory went where it belongs;
equal after 180 frames, that the machine ran on the same.

**Linux image.** Debian bookworm x86_64 (Rosetta on Apple silicon), `retro-run`
built with `-std=gnu11`: with `-std=c11`, glibc hides `strdup`, which then
returns a truncated pointer and every run crashes. No GL context on Linux, so
hardware-rendered cores do not run there.

Everything under `.cache/compat/` (cores, runs, results) stays on this machine.
