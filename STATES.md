# Save states

How the corpus's save states were made, and what is still missing. The format and the
provenance record are described in README.md ("Save states"); `COVERAGE.md` counts entries with
a state per core (`S`).

**912 entries hold a state** (2026-11-30): 829 played entries got one by replay, and 83 entries
are downloaded states. Together they cover 135 core folders and about 680 MB; the largest file is
25 MB (a Lime3DS `.cst`).

## Played entries (retro-run): replayed

`tools/add-state.py` replayed every entry played under retro-run, including PS2 through
`ps2-save.py`, and filed `<ROM stem>.state` where the replay matched the entry's saves (README).
The cores were the buildbot nightlies of 2026-11-30. The BIOS files were put back in `.cache/bios/`
from the same places the system notes name: SCPH-5501 (psx), the Sega CD set, System Card 3,
`disksys.rom`, `gba_bios.bin`, AES/neogeo.zip, and blueMSX's system files from the buildbot.

- **Host clock.** About 130 states were filed with `host_clock_files`. These are `.rtc` sidecars,
  and every PS2 card (the PS2 RTC follows the host): the file differed from the entry's and also
  between two replays.
- **Not filed, with the reason:**

| Reason | Entries | Cores |
| --- | ---: | --- |
| Core built from source (BUILT-CORES.md), not rebuilt here | 70 | finalburn-neo subsets, doublecherrygb, beetle-supafaust, bsnes-jg, chimerasnes, higan-balanced, bnes, mame-2009 |
| Disc image no longer in the library here | 61 | saturn (all Saturn `.cue`s), sega-cd 19, ps2 17 (`.bin/.cue` discs), c64 8 (converted `.g64`/`.nib`), snes 3 |
| Replay wrote different saves (same frames) | 49 | swanstation 12, blastem 7, Boktai/Ruby (GBA solar/clock), Genesis EEPROM games, MSX, others; the core changed since, or the difference comes from the clock but two replays agreed (Gold's clock-derived `.srm` bytes) |
| Core has no save states (`retro_serialize_size` 0) | 35 | fixNES, fixGB, mame2000 |
| armsx2 needs `.cache/ps2-deps` (not here) | 11 | armsx2 |
| Saturn BIOS (no copy on this machine any more) | 5 | beetle-saturn, yabause |
| Other | 10 | SNES coprocessor firmware (st010/st011) missing, bsnes-mercury, bsnes2014; 4 FDS disk-swap scripts |

The full list is written by the tool's log (`.cache/states.jsonl`).

## Other emulators

- **Project64**: Mario Kart 64's own F5 state from the play that made the filed pak
  (`n64/project64/Mario Kart 64 (USA)/Mario Kart 64 (U).pj.zip`; the pak kept with it is
  byte-identical to the filed one).
- **Mednafen, FCEUX, Mupen64Plus, Dolphin, PPSSPP, PCSX2, mGBA.app, CrabEmu**: not done. None of
  them is installed on this Mac any more (the played entries were made when they were).
- **MiSTer**: not done; it needs sessions on the owner's MiSTer.

## Downloaded states

There are 83 entries from GitHub issue attachments, named `<game> [<repo> issue N]`. They were
found and downloaded on 2026-11-30, and filed by `tools/states/file-downloaded.py` from
`tools/states/candidates.json`, which records each file's URL, poster, version, header check and
doubts. Where the upload also held a save from the same emulator, the save is filed too, under
`"files"`.

| Producer | Entries | Notes |
| --- | ---: | --- |
| MiSTer (snes, nes, gameboy, sgb, gba, psx) | 18 | `.ss`; several with the `.sav` from the same upload |
| project64 | 14 | Project64's own `.pjN.zip` (1980-dated entries), renamed back from GitHub's mangled names |
| mupen64plus, `@m64p`, `@rmg` | 8 | gzipped `M64+SAVE`; Mario Party's is uncompressed and probably from a libretro frontend (note) |
| duckstation@fightcade | 8 | Fightcade's DuckStation build (`DUCC`) |
| mgba@mgba, @openemu | 7 | PNG-carried states; Wario Land II is a bad dump; one is a European release |
| ppsspp@ppsspp, pcsx2 | 8 | games not in the corpus |
| snes9x@snes9x, fceux, nestopia@nestopia | 7 | Dragon View's `.000` is uncompressed (probably RetroArch's core) |
| melonds@melonds, desmume@desmume, desmume@openemu | 5 | |
| RetroArch-written (beetle-psx, finalburn-neo, flycast) | 6 | Flycast ones from RetroArch's core |
| azahar@lime3ds, boytacean@web | 2 | |

These were left out: a state converted by boytacean's author (not written by the emulator),
states of leaked Pokemon debug ROMs, and uploads that held ROMs (deleted).

## Not yet checked against RetroArch itself

`tools/rastate.py` writes what RetroArch 1.22.2's source says it writes (`tasks/task_save.c`,
`rzip_stream.c`, `trans_stream_zlib.c` at v1.22.2): RASTATE, rzip at deflate level 6, no
thumbnail on arm64. It has not yet been compared byte for byte against a state saved by
RetroArch.app, because RetroArch is no longer installed here. One thing could differ even with the
layout right: the deflate output of RetroArch's bundled zlib against Python's. Both use level 6,
window 15 and memLevel 8, which normally gives the same bytes. Every state also carries
`core_state` (the sha1 of the uncompressed core bytes), so that comparison is independent of zlib.
