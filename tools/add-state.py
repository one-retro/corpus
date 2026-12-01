#!/usr/bin/env python3
"""Add RetroArch save states to entries played under retro-run.

    add-state.py [ENTRY_DIR | SYSTEM | SYSTEM/CORE ...] [-j N] [--force] [--list]

Each entry's play is run again from its provenance.json (the same core slug,
ROM, script, options, device, subsystem, starting save), through make-save.py
--dry --savestate. The replay must write byte-identical files to the ones filed
(every file in "files", by sha1) after the same number of frames; only then is
the state it ended on the same play's, and it is filed in the entry as
<ROM stem>.state, the file RetroArch writes for slot 0 (tools/rastate.py), with
a "states" record in provenance.json. A replay that differs is reported and
nothing is filed.

ROMs are found by name and verified by sha1: .cache/roms/SYSTEM/, then the
No-Intro 1G1R set (tools/rom.py, $ROMS), then a file index of $ROM_LIBRARY
(default /Volumes/Games, cached in .cache/rom-index.txt; delete it to rebuild),
by name, by a zip of the same stem, or by size and sha1 under any name; a
homebrew ROM with a "rom_source" is downloaded from it again.

Every result appends a line to .cache/states.jsonl.
"""

import argparse
import concurrent.futures
import glob
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TOOLS = os.path.join(ROOT, "tools")
CACHE = os.path.join(ROOT, ".cache")
LIBRARY = os.environ.get("ROM_LIBRARY", "/Volumes/Games")
INDEX = os.path.join(CACHE, "rom-index.txt")
os.environ.setdefault("ROMS", os.path.join(LIBRARY, "ROMS Library", "proper1g1r-collection", "ROMs"))

_spec = importlib.util.spec_from_file_location("make_save", os.path.join(TOOLS, "make-save.py"))
make_save = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_save)
sha1 = make_save.sha1


# --- finding the ROM ---------------------------------------------------------

_index = None


def index():
    global _index
    if _index is None:
        if not os.path.exists(INDEX):
            out = subprocess.run(["find", LIBRARY, "-type", "f", "!", "-name", "._*"],
                                 capture_output=True, text=True)
            with open(INDEX, "w") as f:
                f.write(out.stdout)
        _index = [l.rstrip("\n") for l in open(INDEX) if l.strip()]
    return _index


def matches(path, rec):
    if not os.path.isfile(path) or os.path.getsize(path) != rec["size"]:
        return False
    if sha1(path) != rec["sha1"]:
        return False
    for t in rec.get("tracks", []):
        if not matches(os.path.join(os.path.dirname(path), t["name"]), t):
            return False
    return True


def extract(zpath, rec, system):
    """The member of a zip that is this ROM (and its tracks), extracted into .cache/roms."""
    dest = os.path.join(CACHE, "roms", system)
    os.makedirs(dest, exist_ok=True)
    want = {rec["name"]: rec, **{t["name"]: t for t in rec.get("tracks", [])}}
    try:
        z = zipfile.ZipFile(zpath)
    except (zipfile.BadZipFile, OSError):
        return None
    members = {os.path.basename(m.filename): m for m in z.infolist() if not m.is_dir()}
    if not all(n in members and members[n].file_size == r["size"] for n, r in want.items()):
        return None
    for n in want:
        with z.open(members[n]) as src, open(os.path.join(dest, n), "wb") as out:
            shutil.copyfileobj(src, out)
    p = os.path.join(dest, rec["name"])
    return p if matches(p, rec) else None


def find_rom(prov):
    rec, system = prov["rom"], prov["system"]
    name, stem = rec["name"], os.path.splitext(rec["name"])[0]
    cached = os.path.join(CACHE, "roms", system, name)
    if matches(cached, rec):
        return cached
    out = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "rom.py"), "get", system, stem],
                         capture_output=True, text=True)
    if out.returncode == 0 and matches(out.stdout.strip(), rec):
        return out.stdout.strip()
    idx = index()
    for p in idx:
        if os.path.basename(p) == name and matches(p, rec):
            return p
    for p in idx:
        if os.path.basename(p) in (stem + ".zip",):
            got = extract(p, rec, system)
            if got:
                return got
    if isinstance(prov.get("rom_source"), str):
        dest = os.path.join(CACHE, "roms", system)
        os.makedirs(dest, exist_ok=True)
        try:
            urllib.request.urlretrieve(prov["rom_source"], cached)
        except OSError:
            pass
        if matches(cached, rec):
            return cached
    # Same bytes under another name (a library that dropped the No-Intro tags).
    ext = os.path.splitext(name)[1].lower()
    if not rec.get("tracks"):
        for p in idx:
            if p.lower().endswith(ext) and os.path.getsize(p) == rec["size"] and sha1(p) == rec["sha1"]:
                os.makedirs(os.path.dirname(cached), exist_ok=True)
                shutil.copyfile(p, cached)
                return cached
    return None


# --- one entry ---------------------------------------------------------------

def where_written(work, f):
    """Where make-save's run directory holds what the entry files as f."""
    head, _, rest = f.partition("/")
    if head == "system" and rest:
        return os.path.join(work, "system", rest)
    if head == "home" and rest:
        return os.path.join(work, "home", rest)
    if head == "cwd" and rest:
        return os.path.join(work, rest)
    return os.path.join(work, "saves", f)


def add_state(entry, force=False):
    res = {"entry": os.path.relpath(entry, ROOT)}
    pp = os.path.join(entry, "provenance.json")
    prov = json.load(open(pp))
    if not str(prov.get("frontend", "")).startswith("retro-run"):
        return {**res, "result": "skip", "why": "not played under retro-run"}
    ps2 = str(prov.get("runner", "")).startswith("ps2-save.py")
    if prov.get("runner") and not ps2:
        return {**res, "result": "skip", "why": "made by " + prov["runner"].split(":")[0]}
    if prov.get("states") and not force:
        return {**res, "result": "skip", "why": "has a state"}
    if prov.get("built_from") and not os.path.exists(
            os.path.join(CACHE, "cores", "built", "arm64", prov["core"] + "_libretro.dylib")) and not os.path.exists(
            os.path.join(CACHE, "cores", "built", "x86_64", prov["core"] + "_libretro.dylib")):
        return {**res, "result": "skip", "why": "core built from source (BUILT-CORES.md) is not built here"}
    rom = find_rom(prov)
    if not rom:
        return {**res, "result": "fail", "why": f"ROM not found: {prov['rom']['name']}"}

    tmp = tempfile.mkdtemp(prefix="add-state-", dir=CACHE)
    try:
        if ps2:
            cmd = [sys.executable, "-I", os.path.join(TOOLS, "ps2-save.py"),
                   prov["core"], rom, os.path.join(ROOT, prov["script"]), "--dry", "--savestate"]
            pace = (prov.get("frontend") or "").split("--pace ", 1)
            if len(pace) == 2:
                cmd += ["--pace", pace[1].split()[0].rstrip(";")]
        else:
            cmd = [sys.executable, "-I", os.path.join(TOOLS, "make-save.py"),
                   prov["system"], prov["core"], rom, os.path.join(ROOT, prov["script"]), "--dry", "--savestate"]
        if prov.get("options"):
            op = os.path.join(tmp, "options.txt")
            open(op, "w").write(prov["options"])
            cmd += ["--options", op]
        if prov.get("device"):
            cmd += ["--device", prov["device"]]
        if prov.get("started_from"):
            cmd += ["--start-from" if ps2 else "--srm", os.path.join(ROOT, prov["started_from"])]
        if prov.get("accelerometer"):
            cmd += ["--accelerometer"]
        if prov.get("subsystem"):
            sub = prov["subsystem"]
            cmd += ["--subsystem", sub["ident"]]
            for s in sub["slots"][1:]:
                if s is None:
                    cmd += ["--slot", "-"]
                else:
                    p = find_rom({"rom": s, "system": prov["system"]})
                    if not p:
                        return {**res, "result": "fail", "why": f"subsystem slot not found: {s['name']}"}
                    cmd += ["--slot", p]
        files = prov["files"]
        if not ps2 and any(f.startswith("system/") for f in files):
            cmd += ["--keep-sysdir"]
        if not ps2 and any(f.startswith("home/") for f in files):
            cmd += ["--home"]
        # ps2-save.py files paths as they are in its run directory.
        where = (lambda work, f: os.path.join(work, f)) if ps2 else where_written
        def replay():
            run = subprocess.run(cmd, capture_output=True, text=True)
            try:
                status = json.loads(run.stdout)
            except ValueError:
                return None, None, "make-save: " + (run.stderr.strip().splitlines() or ["?"])[-1]
            work = status.get("work")
            if not work or not os.path.exists(os.path.join(work, "core.state")):
                return status, work, "no state: " + json.dumps(status.get("error"))
            return status, work, None

        def differing(work, ref):
            return [f for f, r in files.items()
                    if not os.path.exists(where(work, f)) or sha1(where(work, f)) != ref(f, r)]

        works = []
        try:
            status, work, err = replay()
            works.append(work)
            if err:
                return {**res, "result": "fail", "why": err}
            info = json.load(open(os.path.join(work, "info.json")))
            diff = differing(work, lambda f, r: r["sha1"])
            if status.get("frames") != prov.get("frames"):
                return {**res, "result": "differs", "why": "frames",
                        "frames": [prov.get("frames"), status.get("frames")]}
            clock = None
            if diff:
                # Run it again. Files that differ between two replays of the same
                # play depend on the host clock; if those are exactly the files that
                # differ from the entry, the play is the same.
                status2, work2, err = replay()
                works.append(work2)
                if err:
                    return {**res, "result": "fail", "why": "second replay: " + err}
                again = differing(work2, lambda f, r: sha1(where(work, f)))
                if sorted(again) != sorted(diff):
                    return {**res, "result": "differs", "files": diff, "between_replays": again,
                            "core_version": [prov.get("core_version"), info.get("library_version")]}
                clock = diff
            name, rec = make_save.file_state(os.path.join(work, "core.state"), entry,
                                             make_save.game_stem(rom, None), status["frames"])
            rec["core_version"] = info.get("library_version")
            today = make_save.datetime.date.today().isoformat()
            if clock:
                rec["replayed"] = (f"the entry's script replayed under retro-run on {today}; every filed "
                                   "file came out byte-identical except " + ", ".join(clock) + ", which also "
                                   "differed between two replays: they follow the host clock. The state is "
                                   "the one this play ends on, with the replay's clock in it")
                rec["host_clock_files"] = clock
            else:
                rec["replayed"] = (f"the entry's script replayed under retro-run on {today}; every filed "
                                   "file came out byte-identical, so this is the state its play ended on")
            out = {}
            for k, v in prov.items():
                if k != "states":
                    out[k] = v
                if k == "files":
                    out["states"] = {name: rec}
            with open(pp, "w") as f:
                json.dump(out, f, indent=2)
                f.write("\n")
            return {**res, "result": "filed", "state": name, "size": rec["size"],
                    "core_state": rec["core_state"]["size"], **({"host_clock": clock} if clock else {})}
        finally:
            for w in works:
                if w:
                    shutil.rmtree(w, ignore_errors=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def entries(targets):
    for t in targets or ["."]:
        t = os.path.abspath(t)
        if os.path.exists(os.path.join(t, "provenance.json")):
            yield t
            continue
        for depth in ("*/*/*", "*/*", "*"):
            for p in sorted(glob.glob(os.path.join(t, depth, "provenance.json"))):
                d = os.path.dirname(p)
                if os.path.relpath(d, ROOT).count(os.sep) == 2:
                    yield d
            if glob.glob(os.path.join(t, depth, "provenance.json")):
                break


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("targets", nargs="*")
    ap.add_argument("-j", type=int, default=1)
    ap.add_argument("--force", action="store_true", help="redo entries that have a state")
    ap.add_argument("--list", action="store_true", help="only list the entries that would be tried")
    a = ap.parse_args()
    todo = []
    for e in dict.fromkeys(entries(a.targets)):
        prov = json.load(open(os.path.join(e, "provenance.json")))
        if str(prov.get("frontend", "")).startswith("retro-run") and (a.force or not prov.get("states")):
            todo.append(e)
    if a.list:
        print("\n".join(os.path.relpath(e, ROOT) for e in todo))
        return
    index()
    # Fetch each core once, before the workers start (fetch-core.sh is not safe to race).
    for slug in sorted({json.load(open(os.path.join(e, "provenance.json")))["core"] for e in todo}):
        out = subprocess.run([os.path.join(TOOLS, "fetch-core.sh"), slug], capture_output=True, text=True)
        if out.returncode != 0:
            print(json.dumps({"core": slug, "fetch": out.stderr.strip()[-200:]}), flush=True)
    log = open(os.path.join(CACHE, "states.jsonl"), "a")
    with concurrent.futures.ThreadPoolExecutor(a.j) as pool:
        def one(e):
            try:
                return add_state(e, a.force)
            except Exception as ex:  # one entry's trouble must not stop the rest
                return {"entry": os.path.relpath(e, ROOT), "result": "fail", "why": f"{type(ex).__name__}: {ex}"}
        for r in pool.map(one, todo):
            print(json.dumps(r), flush=True)
            log.write(json.dumps(r) + "\n")
            log.flush()


if __name__ == "__main__":
    main()
