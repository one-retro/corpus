#!/usr/bin/env python3
"""Pick the entries the save-state compatibility matrix replays, and find their ROMs.

    prepare.py [--per-core N] [--cores SLUG,...]

Runs on the host (the ROM library is here). For every core folder with a state
filed by add-state.py (a retro-run play), it takes the N entries with the
shortest plays, resolves each ROM the way add-state.py does, and writes
.cache/compat/plan.json for matrix.py, which runs in the Linux container with the
corpus and the ROM library mounted at the same paths.
"""

import argparse
import glob
import importlib.util
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
TOOLS = os.path.join(ROOT, "tools")
OUT = os.path.join(ROOT, ".cache", "compat")

_spec = importlib.util.spec_from_file_location("add_state", os.path.join(TOOLS, "add-state.py"))
add_state = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(add_state)


def buildbot_names():
    names = {}
    for line in open(os.path.join(TOOLS, "cores.tsv")):
        if line.startswith("#") or not line.strip():
            continue
        cols = line.rstrip("\n").split("\t")
        if len(cols) >= 2 and cols[1]:
            names[cols[0]] = cols[1]
    return names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-core", type=int, default=1)
    ap.add_argument("--cores")
    a = ap.parse_args()
    only = set(a.cores.split(",")) if a.cores else None
    names = buildbot_names()

    by_core = {}
    for pp in sorted(glob.glob(os.path.join(ROOT, "*", "*", "*", "provenance.json"))):
        prov = json.load(open(pp))
        states = prov.get("states") or {}
        if not states or not str(prov.get("frontend", "")).startswith("retro-run"):
            continue
        if prov.get("runner") or prov.get("subsystem") or prov.get("built_from"):
            continue  # ps2-save.py plays, subsystems and cores built from source: not here
        core = prov["core"]
        if only and core not in only:
            continue
        name, rec = next(iter(states.items()))
        by_core.setdefault(core, []).append((prov.get("frames") or 0, pp, prov, name, rec))

    plan, missing = [], []
    for core, cands in sorted(by_core.items()):
        if core not in names:
            missing.append(f"{core}: no buildbot name")
            continue
        picked = 0
        for frames, pp, prov, sname, srec in sorted(cands, key=lambda c: c[0]):
            if picked >= a.per_core:
                break
            rom = add_state.find_rom(prov)
            if not rom:
                missing.append(f"{core}: ROM not found for {os.path.dirname(pp)}")
                continue
            entry = os.path.dirname(pp)
            plan.append({
                "core": core, "buildbot": names[core], "system": prov["system"],
                "entry": os.path.relpath(entry, ROOT), "rom": os.path.abspath(rom),
                "script": os.path.join(ROOT, prov["script"]), "frames": frames,
                "options": prov.get("options"), "device": prov.get("device"),
                "srm": os.path.join(ROOT, prov["started_from"]) if prov.get("started_from") else None,
                "accelerometer": bool(prov.get("accelerometer")),
                "corpus_state": os.path.join(entry, sname),
                "corpus_core_version": srec.get("core_version") or prov.get("core_version"),
            })
            picked += 1
    os.makedirs(OUT, exist_ok=True)
    json.dump(plan, open(os.path.join(OUT, "plan.json"), "w"), indent=1)
    print(f"{len(plan)} entries for {len({p['core'] for p in plan})} cores -> .cache/compat/plan.json")
    for m in missing:
        print("  skipped", m, file=sys.stderr)


if __name__ == "__main__":
    main()
