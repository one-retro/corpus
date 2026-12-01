# Save state compatibility

Which builds of a libretro core load each other's save states, measured. The
method and the tools are in `tools/compat/README.md`; this is what they found
(run of 2026-11-30 to 2026-12-01). 1Retro's `libs/one_savestate` reads its
rules from here: a state goes to another device only where this says the core
there loads it.

**What was run.** Every core with a state filed by `add-state.py` that the
harness could replay, two games each (69 cores, 134 entries). Builds: the
buildbot's Linux x86_64 cores of eleven stable releases (1.9.14, December 2021,
to 1.22.2, November 2025) and the 2026-11-30 nightly, run in Docker; releases
that ship the same binary count once. Plus the macOS arm64 nightly the corpus's
own states were made with, on this Mac. Each build replayed the entry's script
and saved a state at its end; each state was loaded in every build of the
core, and the machine compared with the state's own build: system RAM right
after the load and 180 frames later, and the frame.

**Marks.** `=` identical; `v` same RAM, drawn differently (palette or filter
defaults); `~` the same right after the load, a little drift after; `d` the
same right after the load, then a different run; `!` RAM already different
right after the load, so the state was read another way, **without the core
refusing it**; `0` the load did nothing; `R` the core refused it; `X` crashed;
`T` hung.

## Findings

- **A version string says nothing.** Gambatte calls itself `v0.5.0-netlink` in
  every build; the nightly's states are 24 bytes longer and it and every older
  build refuse each other's.
- **Silent misreads happen** (`!`): bsnes 1.9.14 to 1.15 against 1.16 to 1.21
  (same size, same first word), SameBoy, VBA-M, irogb. Divergence after a
  clean-looking load (`d`, `0`): Beetle PSX, PCSX ReARMed, Geargrafx, FBNeo,
  MAME, mGBA. Crashes (`X`) and hangs (`T`): BlastEm, FBNeo, Gearsystem,
  NeoCD, ParaLLEl N64's nightly on every older state.
- **Stable across every build** (only `=`, `v`, `~`, three builds or more):
  Beetle GBA, NeoPop, PCE, PCE Fast, SuperGrafx; blueMSX; bsnes-hd beta,
  bsnes-mercury, bsnes2014; DeSmuME and DeSmuME 2015; fMSX; Genesis Plus GX and
  its Wide build; Handy; MAME 2003 (0.78); Mesen; Nestopia; PicoDrive; QuickNES;
  Snes9x 2002, 2005, 2005 Plus; Stella 2023. Their sizes still move between
  builds (Nestopia, PicoDrive 1.9.14), which is why 1Retro also matches a
  state's size against one the device's own core wrote.
- **arm64 and x86_64 agree** for the same build: every core but irogb loads the
  other architecture's states identically (Stella and FB Alpha's marks there
  are the harness's, below).

## Not measured, or not to be read

- **GL-only cores** do not run in the container (no GL context there):
  Mupen64Plus-Next, melonDS DS, SkyEmu, clownmdemu, Flycast, PPSSPP, Dolphin,
  PCSX2's cores. They show `none ran` or `X` across architectures.
- **FB Alpha and SMS Plus GX refuse even their own state** when it is loaded
  before the first frame runs, which is how the harness loads one: their `R`
  marks say nothing about versions.
- **melonDS's** `X` marks are erratic between builds with the same header and
  size and are not trusted either way.
- One state per build per game: a core could break on a game or a part of the
  machine the corpus's plays never reached. The list above is what has been
  seen to hold, not a promise.

## Per core

| Core | Builds | Groups that load each other | Across groups | arm64 ↔ x86_64 |
| --- | ---: | --- | --- | --- |
| beetle-gba | 3 | 1.9.14..mac | — | = |
| beetle-neopop | 7 | 1.9.14..mac | — | = |
| beetle-pce | 11 | 1.9.14..mac | — | = |
| beetle-pce-fast | 12 | 1.9.14..mac | — | = |
| beetle-psx | 11 | 1.9.14..1.22.2 / nightly..mac | Rd | = |
| beetle-psx-hw | 11 | 1.9.14..1.22.2 / nightly..mac | Rd | v |
| beetle-supergrafx | 10 | 1.9.14..mac | — | = |
| beetle-wonderswan | 9 | 1.9.14..1.20.0 / nightly..mac | R | = |
| blastem | 2 | 1.9.14 / nightly..mac | X | = |
| bluemsx | 10 | 1.9.14..mac | — | = |
| bsnes | 12 | 1.9.14..1.15.0 / 1.16.0..1.21.0 / 1.22.2..mac | !R | = |
| bsnes-hd-beta | 3 | 1.9.14..mac | — | = |
| bsnes-mercury | 6 | 1.9.14..mac | — | = |
| bsnes2014 | 6 | 1.9.14..mac | — | = |
| clownmdemu | 0 | none ran | — | X |
| desmume | 7 | 1.9.14..mac | — | = |
| desmume-2015 | 3 | 1.9.14..mac | — | = |
| fb-alpha | 5 | 1.9.14 / 1.10.3 / 1.17.0 / 1.20.0 / nightly | R | R |
| fceumm | 12 | 1.9.14..1.22.2 / nightly..mac | R | = |
| finalburn-neo | 12 | 1.9.14..1.10.3 / 1.12.0..1.14.0 / 1.15.0..1.16.0 / 1.17.0..1.21.0 / 1.22.2 / nightly..mac | RTXd | ~ |
| fmsx | 8 | 1.9.14..mac | — | = |
| gambatte | 11 | 1.9.14..1.22.2 / nightly..mac | R | = |
| gearboy | 7 | 1.9.14..1.22.2 / nightly..mac | R | = |
| geargrafx | 2 | 1.22.2 / nightly..mac | Rd | = |
| gearsystem | 8 | 1.9.14..1.10.3 / 1.17.0..1.19.1 / 1.20.0 / 1.21.0..1.22.2 / nightly..mac | RX | = |
| genesis-plus-gx | 12 | 1.9.14..mac | — | = |
| genesis-plus-gx-wide | 9 | 1.9.14..mac | — | = |
| geolith | 5 | 1.19.1..1.22.2 / nightly..mac | RX | =X |
| gpsp | 11 | 1.9.14..1.15.0 / 1.16.0..mac | R | = |
| handy | 8 | 1.9.14..mac | — | = |
| higan-super-famicom | 0 | none ran | — | — |
| irogb | 1 | nightly | !0R | !0R |
| mame | 12 | 1.9.14 / 1.10.3 / 1.12.0..1.15.0 / 1.16.0..1.17.0 / 1.19.1 / 1.20.0 / 1.21.0 / 1.22.2 / nightly..mac | 0R | = |
| mame-2003-0-78 | 11 | 1.9.14..mac | — | = |
| mame-2003-plus | 12 | 1.9.14..1.22.2 / nightly..mac | R | = |
| mame-2010 | 0 | none ran | — | = |
| mame-2015 | 1 | nightly..mac | — | = |
| mame-2016 | 1 | nightly..mac | — | = |
| mednafen-bsnes | 0 | none ran | — | X |
| melonds | 7 | 1.9.14 / 1.10.3 / 1.12.0 / 1.14.0 / 1.16.0 / 1.20.0 / nightly | ?X | =?X |
| melonds-ds | 1 | 1.17.0 | RX | X |
| mesen | 9 | 1.9.14..mac | — | = |
| mesen-s | 1 | nightly..mac | — | = |
| mgba | 11 | 1.9.14 / 1.10.3 / 1.12.0..mac | 0R | = |
| mupen64plus-next | 0 | none ran | — | X |
| neocd | 8 | 1.9.14 / 1.10.3..1.20.0 / nightly..mac | RX | = |
| nestopia | 11 | 1.9.14..mac | — | = |
| noods | 2 | 1.20.0 / nightly | RX | X |
| parallel-n64 | 12 | 1.9.14 / 1.10.3 / 1.12.0 / 1.14.0 / 1.15.0 / 1.16.0 / 1.17.0 / 1.19.1 / 1.20.0 / 1.21.0 / 1.22.2 / nightly..mac | 0RTX | = |
| pcsx-rearmed | 8 | 1.9.14..1.10.3 / 1.17.0..mac | Xd | ~ |
| picodrive | 12 | 1.9.14..nightly | R | = |
| quicknes | 8 | 1.9.14..mac | — | = |
| race | 5 | 1.9.14..1.20.0 / nightly..mac | R | = |
| rustynes | 1 | nightly..mac | — | = |
| sameboy | 8 | 1.9.14..1.10.3 / 1.12.0 / 1.19.1..mac | !0R | = |
| skyemu | 0 | none ran | — | X |
| sms-plus-gx | 6 | 1.9.14 / 1.10.3 / 1.12.0 / 1.17.0 / 1.20.0 / nightly | R | R |
| snes9x | 11 | 1.9.14..1.15.0 / 1.16.0..1.22.2 / nightly..mac | R | = |
| snes9x-2002 | 4 | 1.9.14..mac | — | = |
| snes9x-2005 | 5 | 1.9.14..mac | — | = |
| snes9x-2005-plus | 5 | 1.9.14..mac | — | = |
| snes9x-2010 | 6 | 1.9.14..1.20.0 / nightly..mac | R | = |
| stella | 12 | 1.9.14..1.10.3 / 1.12.0..1.19.1 / 1.20.0..1.21.0 / 1.22.2..mac / nightly | R | R |
| stella-2023 | 3 | 1.20.0..mac | — | = |
| swanstation | 12 | 1.9.14..1.22.2 / nightly..mac | R | v |
| tgb-dual | 5 | 1.9.14..1.22.2 / nightly..mac | R | = |
| vba-m | 7 | 1.9.14..mac / 1.22.2 | !0RT | = |
| vba-next | 6 | 1.9.14..1.20.0 / nightly..mac | R | = |
| virtual-jaguar | 1 | nightly..mac | — | = |

