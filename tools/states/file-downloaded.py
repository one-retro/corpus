"""File the downloaded save states (state-candidates.json) as corpus entries.

One entry per (issue, core): <system>/<core>/<game> [<Repo> issue N]/ with the state files as the
emulator named them, any save from the same upload, and provenance with "files" and "states".
"""
import hashlib, json, os, re, shutil, sys, zipfile

ROOT = "/Volumes/Sources/one-retro/corpus"
DL = os.path.join(ROOT, ".cache/downloads/states")
CAND = json.load(open(sys.argv[1]))
TODAY = "2026-11-30"
DRY = "--dry" in sys.argv

FMT = {
    "mister": "MiSTer save state (savestates/<core>/<game>_<slot>.ss): u32 change counter, u32 size in 32-bit words, then the core's state",
    "project64": "Project64 save state: a zip holding <GoodName>.pj[N] (machine state, starts with the SaveID) and <GoodName>.dat; Save/<game dir>/<GoodName>.pj[N].zip",
    "project64-raw": "Project64 save state, unzipped: <GoodName>.pj (machine state) and its .dat",
    "mupen64plus": "Mupen64Plus save state: gzip of 'M64+SAVE' + version + machine state, <GoodName>.st0-.st9",
    "mupen64plus-plain": "Mupen64Plus 'M64+SAVE' state, uncompressed (not what the standalone writes)",
    "pcsx2": "PCSX2 save state (.p2s): a zip of 'PCSX2 Savestate Version.id', eeMemory.bin, ... named <serial> (<crc>).<slot>.p2s",
    "ppsspp": "PPSSPP save state (.ppst, compressed), <game id>_<version>_<slot>.ppst; .jpg thumbnail and .undo.ppst beside it",
    "duckstation": "DuckStation save state ('DUCC' header), as Fightcade's DuckStation build names it (<serial>_<n>.sav)",
    "mgba": "mGBA save state (.ssN): a PNG screenshot carrying the state in its gbAs/gbAx chunks, or a raw state",
    "melonds": "melonDS save state ('MELN' header), <ROM stem>.mlN",
    "desmume": "DeSmuME save state ('DeSmuME SState', zlib), <ROM stem>.dsN",
    "fceux": "FCEUX save state ('FCSX', compressed), <ROM stem>.fcN",
    "nestopia": "Nestopia save state ('NST\\x1a'), <ROM stem>.nsN",
    "snes9x": "Snes9x save state: gzip of '#!s9xsnp:' snapshot, <ROM stem>.000-.009",
    "snes9x-plain": "Snes9x '#!s9xsnp:' snapshot, uncompressed",
    "openemu": "OpenEmu save state bundle (.oesavestate): Info.plist, ScreenShot, State (the core's own state)",
    "retroarch": "RetroArch save state: rzip-compressed RASTATE or a bare core state (.state, .stateN, .state.auto)",
    "citra": "Citra-family save state ('CST\\x1b'), <title id>.<slot>.cst",
    "boytacean": "Boytacean save state (BOS container, 'BOSC')",
}

def sha1(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest()

def cdir(i):
    c = CAND[i]
    return os.path.dirname(c["local_path"])

def folder_name(i, game, suffix=""):
    c = CAND[i]
    m = re.match(r"https://github.com/([^/]+)/([^/]+)/issues/(\d+)", c["source_page"])
    repo = {"HeatXD/duckstation-fightcade-savestates": "duckstation-fightcade-savestates"}.get(f"{m[1]}/{m[2]}", m[2])
    return f"{game} [{repo} issue {m[3]}{suffix}]"

def game_of(i):
    c = CAND[i]
    if c.get("in_corpus") and c.get("corpus_folder") and os.path.isdir(os.path.join(ROOT, c["corpus_folder"].split(" (")[0] if False else c["corpus_folder"])):
        return os.path.basename(c["corpus_folder"])
    return c["game"]

# (candidate indices, system, core dir, game, fmt key, states [(src, dest)], saves [(src, dest)], suffix, extra note)
def S(i, name=None):
    p = CAND[i]["local_path"]
    return (p, name or os.path.basename(p))

def pjzip(i):
    """Project64's own .pj zip, from the download, named as Project64 names it."""
    c = CAND[i]
    z = c["archive"]
    inner = [n for n in zipfile.ZipFile(z).namelist() if re.search(r"\.pj\d?$", n)][0]
    return (z, os.path.basename(inner) + ".zip")

def near(i, name):
    return (os.path.join(cdir(i), name), name)

def others(i, *names):
    return [near(i, n) for n in names]

SPEC = []
def add(idx, system, core, fmt, states, saves=(), game=None, suffix="", note=None):
    SPEC.append(dict(idx=idx if isinstance(idx, list) else [idx], system=system, core=core, fmt=fmt,
                     states=list(states), saves=list(saves), game=game, suffix=suffix, note=note))

# MiSTer
add(0, "snes", "snes-mister", "mister", [S(0)], game="Super Mario World (USA)")
add(1, "snes", "snes-mister", "mister", [S(1)])
add([2, 3], "nes", "nes-mister", "mister", [S(2), S(3)])
add(4, "nes", "nes-mister", "mister", [S(4)], game="Super Mario Bros. 3")
add(5, "nes", "nes-mister", "mister", [S(5)], game="Blaster Master (U) [!]")
add(6, "gb", "gameboy-mister", "mister", [S(6)], others(6, "Donkey Kong (World) (Rev 1) (SGB Enhanced).sav"))
add(7, "gb", "sgb-mister", "mister", [S(7)], game="Donkey Kong Land 2 (USA, Europe) (SGB Enhanced)")
add(8, "gba", "gba-mister", "mister", [S(8)], others(8, "Mario & Luigi - Superstar Saga (USA).sav"))
add(9, "gba", "gba-mister", "mister", [S(9)], game="Super Mario Advance 4 - Super Mario Bros. 3 (USA, Australia) (Rev 1)")
add(10, "gba", "gba-mister", "mister", [S(10)], game="Pokemon Pinball - Ruby & Sapphire (USA)",
    note="The upload (savestates.zip) also held five states of leaked Pokemon debug ROMs; only the retail game's state is filed.")
add(11, "gba", "gba-mister", "mister", [S(11)], game="Gunstar Super Heroes (USA)")
add(12, "psx", "psx-mister", "mister", [S(12)], [(os.path.join(DL, "mister-psx/PSX_MiSTer-issue-122-Loaded.USA.En.Fr.zip/x/Loaded (USA) (En,Fr).sav"), "Loaded (USA) (En,Fr).sav")])
add(13, "psx", "psx-mister", "mister", [S(13)], game="Silent Hill (USA)")
add([14, 15, 16], "psx", "psx-mister", "mister", [S(14), S(15), S(16)],
    [(os.path.join(DL, "mister-psx/PSX_MiSTer-issue-215-Aconcagua.Japan._Save.zip/x/Aconcagua (Japan).sav"), "Aconcagua (Japan).sav")])
add(18, "psx", "psx-mister", "mister", [S(18)], others(18, "Warhammer - Shadow of the Horned Rat (USA).sav"))
add(17, "psx", "psx-mister", "mister", [S(17)], suffix=", Discord re-upload")
add(19, "psx", "psx-mister", "mister", [S(19)], others(19, "Doraemon 2 - SOS! Otogi no Kuni (Japan).sav"))
add(20, "psx", "psx-mister", "mister", [S(20)])
# Project64
for i in (21, 22, 24, 25, 26, 27, 29, 30, 31, 32, 33, 34):
    add(i, "n64", "project64", "project64", [pjzip(i)])
add(23, "n64", "project64", "project64", [pjzip(23)], game="Paper Mario Master Quest (hack of Paper Mario (USA))")
gex = CAND[28]["archive"]
add(28, "n64", "project64", "project64", [("zip:" + gex + ":Gex 3 Deep Cover Gec-50871F39AA418697D11BE4D44BF9F1A7/Gex 3 - Deep Cover Gecko (U).pj.zip", "Gex 3 - Deep Cover Gecko (U).pj.zip")],
    [("zip:" + gex + ":Gex 3 Deep Cover Gec-50871F39AA418697D11BE4D44BF9F1A7/Gex 3 Deep Cover Gec_Cont_1.mpk", "Gex 3 Deep Cover Gec_Cont_1.mpk")],
    game="Gex 3 - Deep Cover Gecko (USA)",
    note="The upload is the game's Project64 Save folder (Gex 3 Deep Cover Gec-50871F39AA418697D11BE4D44BF9F1A7/) zipped by the poster: Project64's own .pj.zip and the Controller Pak beside it.")
# Mupen64Plus family
for i in (36, 37, 38, 41):
    add(i, "n64", "mupen64plus", "mupen64plus", [S(i)])
add(39, "n64", "mupen64plus", "mupen64plus", [S(39)], game="Jet Force Gemini (USA)")
add(40, "n64", "mupen64plus", "mupen64plus-plain", [S(40)], game="Mario Party (USA)")
add(35, "n64", "mupen64plus@m64p", "mupen64plus", [S(35)], others(35, "Jet Force Gemini (U) [!].fla"), game="Jet Force Gemini (USA)",
    note="The .fla came with the state. The reporter moved the save to Project64 and back, so Project64 may have written the .fla last (n64/NOTES.md, Leads).")
add(42, "n64", "mupen64plus@rmg", "mupen64plus", [S(42)], game="Castlevania - Legacy of Darkness (Europe) (En,Fr,De)")
# PCSX2, PPSSPP
for i, g in ((43, "SLUS-21266"), (44, "SCUS-97501"), (45, "SLUS-20066"), (46, "SLES-53974")):
    add(i, "ps2", "pcsx2", "pcsx2", [S(i)], game=CAND[i]["game"])
for i in (47, 48, 49):
    add(i, "psp", "ppsspp@ppsspp", "ppsspp", [S(i)], game=CAND[i]["game"])
add(50, "psp", "ppsspp@ppsspp", "ppsspp", [S(50)] + others(50, "ULJM05474_1.01_0.jpg", "ULJM05474_1.01_0.undo.ppst", "ULJM05474_1.01_0.undo.jpg"), game=CAND[50]["game"])
# DuckStation (Fightcade)
for i in range(51, 59):
    sv = others(i, "SLUS-01066_1.bak") if i == 55 else []
    add(i, "psx", "duckstation@fightcade", "duckstation", [S(i)] + sv)
# mGBA app
add(59, "gba", "mgba@mgba", "mgba", [S(59)], game="Castlevania - Aria of Sorrow (USA)")
add(60, "gbc", "mgba@mgba", "mgba", [S(60)])
add(61, "gbc", "mgba@mgba", "mgba", [S(61)], others(61, "Warioland 2 (U) [C][b2].sav"), game="Wario Land II (USA, Europe) (SGB Enhanced) (GB Compatible) (bad dump)")
add(62, "gba", "mgba@mgba", "mgba", [S(62)] + others(62, "mlss-working.ss2", "mlss-broken-mariobros.ss3"), game="Mario & Luigi - Superstar Saga (Europe) (En,Fr,De,Es,It)")
add(63, "gbc", "mgba@mgba", "mgba", [S(63)], game="Legend of Zelda, The - Oracle of Seasons (Europe)")
add(64, "gba", "mgba@mgba", "mgba", [S(64)], game="Gunstar Super Heroes (USA)")
# melonDS, DeSmuME
add(65, "nds", "melonds@melonds", "melonds", [S(65)], game=CAND[65]["game"])
add(66, "nds", "melonds@melonds", "melonds", [S(66)], game="Pokemon - Black Version (USA, Europe)")
add(67, "nds", "melonds@melonds", "melonds", [S(67)], others(67, "Pokemon - Edicion Negra (Spain).sav"), game="Pokemon - Edicion Negra (Spain)")
add(68, "nds", "desmume@desmume", "desmume", [S(68)], game="Kono Quiz Yarou!! (Japan)")
# FCEUX, Nestopia, Snes9x
add(69, "nes", "fceux", "fceux", [S(69)])
add(70, "nes", "nestopia@nestopia", "nestopia", [S(70)], game="Final Fantasy (USA)")
add(71, "nes", "fceux", "fceux", [S(71)], game="Rockball (Sachen)")
add(72, "snes", "snes9x@snes9x", "snes9x", [S(72)])
add(73, "snes", "snes9x@snes9x", "snes9x", [S(73)])
add(74, "snes", "snes9x@snes9x", "snes9x", [S(74)] + others(74, "Firemen, The (Europe) (En,Fr,De).009"), game="Firemen, The (Europe) (En,Fr,De)")
add(75, "snes", "snes9x@snes9x", "snes9x-plain", [S(75)], game="Dragon View (USA)")
# OpenEmu
for i, core, g in ((76, "mgba@openemu", "GBA ROM hack (see note)"), (77, "desmume@openemu", CAND[77]["game"])):
    b = os.path.dirname(CAND[i]["local_path"])
    bn = os.path.basename(b)
    add(i, "gba" if i == 76 else "nds", core, "openemu",
        [(os.path.join(b, f), bn + "/" + f) for f in ("Info.plist", "ScreenShot", "State")], game=g)
# RetroArch-written
add(78, "psx", "beetle-psx", "retroarch", [S(78)], game="Digimon World 3 (USA)")
for f, g in (("galaga.state2", "galaga"), ("frogger.state1", "frogger"), ("mpatrol.state1", "mpatrol")):
    add(79, "mame", "finalburn-neo", "retroarch", [near(79, f)], game=g)
add(80, "dreamcast", "flycast", "retroarch", [S(80)], game="Sonic Adventure (USA) (En,Ja,Fr,De,Es) (Rev A)")
add(81, "dreamcast", "flycast", "retroarch", [S(81)], game="Ecco the Dolphin - Defender of the Future (USA) (En,Fr,De,Es)")
add(82, "3ds", "azahar@lime3ds", "citra", [S(82)], game=CAND[82]["game"])
add(83, "gbc", "boytacean@web", "boytacean", [S(83)])


def read_src(src):
    if src.startswith("zip:"):
        _, z, member = src.split(":", 2)
        return zipfile.ZipFile(z).read(member)
    return open(src, "rb").read()


made = []
for e in SPEC:
    c0 = CAND[e["idx"][0]]
    game = e["game"] or game_of(e["idx"][0])
    game = re.sub(r" \[[A-Z]{4}-?\d{5}\]", "", game)
    game = {"Ghost Trick - Detective Phantome (France?)": "Ghost Trick - Detective Phantome",
            "Pokemon - Platinum Version (USA?)": "Pokemon - Platinum Version"}.get(game, game)
    dest = os.path.join(ROOT, e["system"], e["core"], folder_name(e["idx"][0], game, e["suffix"]))
    if os.path.exists(dest):
        sys.exit(f"exists: {dest}")
    recs, files = {}, {}
    blobs = []
    for src, name in e["states"]:
        b = read_src(src)
        cand = next((CAND[i] for i in e["idx"] if CAND[i]["local_path"] == src), None)
        recs[name] = {"size": len(b), "sha1": hashlib.sha1(b).hexdigest(), "format": FMT[e["fmt"]]}
        if cand:
            recs[name]["emulator_version"] = cand.get("emulator_version")
            if cand.get("header_check"):
                recs[name]["header_check"] = cand["header_check"]
        blobs.append((name, b))
    for src, name in e["saves"]:
        b = read_src(src)
        files[name] = {"size": len(b), "sha1": hashlib.sha1(b).hexdigest()}
        blobs.append((name, b))
    cs = [CAND[i] for i in e["idx"]]
    notes = [c["note"] for c in cs if c.get("note")] + ([e["note"]] if e["note"] else [])
    prov = {
        "method": "downloaded",
        "system": e["system"], "core": e["core"],
        "url": cs[0]["url"] if len(cs) == 1 else [c["url"] for c in cs],
        "source_page": cs[0]["source_page"],
        "source": "GitHub (" + "/".join(cs[0]["source_page"].split("/")[3:5]) + " issue #" + cs[0]["source_page"].rsplit("/", 1)[1] + ")",
        "author": ", ".join(dict.fromkeys(c["author"] for c in cs if c.get("author"))) or None,
        "posted": cs[0].get("posted"),
        "licence": "none stated (a file attached to a public GitHub issue)",
        "fetched": TODAY,
        "what_it_is": " / ".join(dict.fromkeys(c["what_it_is"] for c in cs if c.get("what_it_is"))),
        "in_corpus": bool(cs[0].get("in_corpus")),
        "archive": {os.path.basename(c["archive"]): {"size": c["archive_size"], "sha1": c["archive_sha1"]} for c in cs if c.get("archive")},
        "files": files,
        "states": recs,
        "note": " ".join(dict.fromkeys(notes)) or None,
    }
    made.append((dest, prov, blobs))

for dest, prov, blobs in made:
    print(os.path.relpath(dest, ROOT), "|", ", ".join(n for n, _ in blobs))
    if DRY:
        continue
    os.makedirs(dest)
    for name, b in blobs:
        p = os.path.join(dest, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(b)
    with open(os.path.join(dest, "provenance.json"), "w") as f:
        json.dump(prov, f, indent=2, ensure_ascii=False)
        f.write("\n")
print(len(made), "entries")
