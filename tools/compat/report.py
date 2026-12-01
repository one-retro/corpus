#!/usr/bin/env python3
"""Read the compatibility matrix's results (.cache/compat/results/*.jsonl).

    report.py [CORE ...] [--json OUT] [--summary]

Each load of a state made by build A into build B gets one mark, compared with
A's own load of the same state after the same frames:

  =  identical: system RAM and frame both equal A's own
  v  same RAM, different picture: B draws differently (palette, filter defaults)
  ~  RAM equal right after the load, >= 99% equal after FRAMES (small drift)
  d  RAM equal right after the load, then diverged (B emulates differently)
  !  RAM already differs right after the load: B read the state another way
  0  not applied: ends nearer to B's power-on than to A's own load
  R  refused: retro_unserialize returned false (a clean rejection)
  X  crashed;  T  hung (timeout)
  ?  nothing to compare (no RAM and no frame from one side)

Cores without system RAM (retro_get_memory SYSTEM_RAM) are judged on the
frame alone: = identical, ~ >= 97%, ! otherwise.

A build that does not replay its own state the same way twice (ram_repeat < 1)
is shown with * after its label: its '!' marks then say less.
"""

import argparse
import glob
import json
import os
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RESULTS = os.path.join(ROOT, ".cache", "compat", "results")


def rel_key(r):
    if r == "mac":
        return (2, ())
    if r == "nightly":
        return (1, ())
    return (0, tuple(int(x) for x in r.split(".")))


def mark(r):
    if r["rc"] == "timeout":
        return "T"
    if r.get("refused"):
        return "R"
    if r["rc"] not in (0, None):
        return "X"
    r0, ro, fo = r.get("ram0_vs_own"), r.get("ram_vs_own"), r.get("frame_vs_own")
    rf, ff = r.get("ram_vs_fresh"), r.get("frame_vs_fresh")
    if ro is None and fo is None:
        return "?"
    if ro is None:  # no system RAM from this core: the frame alone
        return "=" if fo == 1.0 else ("~" if fo >= 0.97 else ("0" if ff is not None and ff > fo else "!"))
    if ro == 1.0:
        return "=" if fo in (None, 1.0) else "v"
    if rf is not None and rf > ro and (r0 is None or r0 < 1.0):
        return "0"
    if r0 == 1.0:
        return "~" if ro >= 0.99 else "d"
    return "!"


def load(cores):
    recs = []
    for p in sorted(glob.glob(os.path.join(RESULTS, "*.jsonl"))):
        if cores and os.path.basename(p)[:-6] not in cores:
            continue
        recs += [json.loads(l) for l in open(p)]
    return recs


def matrices(recs):
    by = defaultdict(lambda: {"gen": {}, "load": {}})
    for r in recs:
        k = (r["core"], r["entry"])
        if r["kind"] == "gen":
            by[k]["gen"][r["build"]] = r
        elif r["kind"] == "load":
            by[k]["load"][(r["src"], r["dst"])] = r
    return by


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cores", nargs="*")
    ap.add_argument("--json")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--markdown", action="store_true", help="the per-core table COMPAT.md carries")
    ap.add_argument("--epochs", action="store_true",
                    help="group builds by mutual loading, with each group's state sizes and header versions")
    a = ap.parse_args()
    by = matrices(load(set(a.cores)))
    if a.epochs:
        print_epochs(by)
        return
    if a.markdown:
        print(markdown(by))
        return
    out = {}
    for (core, entry), m in sorted(by.items()):
        dsts = sorted({d for _, d in m["load"]}, key=rel_key)
        srcs = sorted({s for s, _ in m["load"]}, key=rel_key)
        failed = [b for b, g in m["gen"].items() if not g.get("ok")]
        rows = {}
        for s in srcs:
            rows[s] = "".join(mark(m["load"][(s, d)]) if (s, d) in m["load"] else " " for d in dsts)
        nondet = {s for s in srcs if (m["load"].get((s, s)) or {}).get("ram_repeat") not in (None, 1.0)}
        out[f"{core} | {entry}"] = {"builds": dsts, "rows": rows, "gen_failed": failed,
                                    "nondeterministic": sorted(nondet),
                                    "heads": {b: g.get("head") for b, g in m["gen"].items()},
                                    "versions": {b: g.get("core_version") for b, g in m["gen"].items()}}
        if a.summary:
            continue
        print(f"\n== {core}  {os.path.basename(entry)}")
        if failed:
            print("   no state from:", " ".join(sorted(failed, key=rel_key)))
        w = max(len(s) for s in srcs) + 1 if srcs else 8
        print(" " * (w + 3) + "loaded in: " + " ".join(dsts))
        colw = [len(d) for d in dsts]
        for s in srcs:
            cells = " ".join(m_.center(cw) for m_, cw in zip(rows[s], colw))
            print(f"   {s + ('*' if s in nondet else ''):<{w}} {cells}")
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


# --- epochs -------------------------------------------------------------------

GOOD = set("=v~")


def header_version(head_hex):
    """The format's version field, as libs/one_savestate reads it, from a
    state's first 64 bytes; None for a core whose data keeps none."""
    if not head_hex:
        return None
    b = bytes.fromhex(head_hex)
    u32 = lambda o: int.from_bytes(b[o:o + 4], "little") if len(b) >= o + 4 else None
    if b.startswith(b"MDFNSVST"):
        return f"mednafen:{u32(16)}"
    if b.startswith(b"GENPLUS-GX "):
        return "gpgx:" + b[11:27].split(b"\0")[0].decode(errors="replace")
    if b.startswith(b"BST1"):
        return "bst1:" + b[4:16].split(b"\0")[0].decode(errors="replace") if b[4:5].isdigit() \
            else "bst1:" + (b[8:16].split(b"\0")[0].decode(errors="replace") if b[8:9].isdigit() and b"." in b[8:16] else str(u32(4)))
    for m in (b"#!s9xsnp:", b"#!snes9x:"):
        if b.startswith(m):
            return "snes9x:" + b[9:13].decode(errors="replace")
    if b.startswith(b"M64+SAVE"):
        return "m64p:" + b[8:12].hex()
    if b.startswith(b"MAMESAVE"):
        return f"mame:{b[8]}"
    if b.startswith(b"DeSmuME SState"):
        return f"desmume:{u32(16)}"
    if b.startswith(b"MELN"):
        return f"melonds:{int.from_bytes(b[4:6], 'little')}.{int.from_bytes(b[6:8], 'little')}"
    if b.startswith(b"DUCC"):
        return f"duck:{u32(4)}"
    if b.startswith(b"FCSX") or b.startswith(b"FCS\xff"):
        return f"fceu:{u32(8)}"
    if b.startswith(b"MST"):
        return f"mesen:{u32(7)}"
    if b.startswith(b"RUSTYNES"):
        return f"rustynes:{int.from_bytes(b[8:10], 'little')}"
    if b.startswith(b"SAME") or b.startswith(b"EMAS"):
        return f"sameboy:{u32(4)}"
    n = u32(0)
    if n and 9 <= n < 32 and b[4:4 + n].endswith(b"state"):
        return "stella:" + b[4:4 + n - 5].decode(errors="replace")
    return None


def epochs(core, entry, m):
    """Builds grouped by mutual loading, oldest first, and how groups treat
    each other's states."""
    builds = sorted({d for _, d in m["load"]}, key=rel_key)
    gen_ok = {b for b, g in m["gen"].items() if g.get("ok")}

    def ok(a, b):
        r = m["load"].get((a, b))
        return r is not None and mark(r) in GOOD

    groups = []
    for b in builds:
        if b not in gen_ok:
            continue
        for g in groups:
            if all(ok(b, x) and ok(x, b) for x in g if x in gen_ok):
                g.append(b)
                break
        else:
            groups.append([b])
    cross = {}
    for i, gi in enumerate(groups):
        for j, gj in enumerate(groups):
            if i != j:
                cross[(i, j)] = "".join(sorted({mark(m["load"][(a, b)]) for a in gi for b in gj
                                                  if (a, b) in m["load"]}))
    info = [(g, sorted({m["gen"][b].get("state_size") for b in g}),
             sorted({str(header_version(m["gen"][b].get("head"))) for b in g})) for g in groups]
    return info, cross


def print_epochs(by):
    for (core, entry), m in sorted(by.items()):
        info, cross = epochs(core, entry, m)
        print(f"\n== {core}  {os.path.basename(entry)}")
        for i, (g, sizes, vers) in enumerate(info):
            span = g[0] if len(g) == 1 else f"{g[0]}..{g[-1]}"
            print(f"   E{i}: {span:<22} size={','.join(map(str, sizes))}  hdr={','.join(vers)}  ({' '.join(g)})")
        for (i, j), marks in sorted(cross.items()):
            print(f"      E{i} state -> E{j} core: {marks}")
        macs = {d: mark(r) for (s, d), r in m["load"].items() if s == "mac"}
        if macs:
            print("   mac (arm64) state ->", " ".join(f"{d}:{v}" for d, v in sorted(macs.items(), key=lambda x: rel_key(x[0]))))
        tomac = {s: mark(r) for (s, d), r in m["load"].items() if d == "mac" and s != "mac"}
        if tomac:
            print("   -> mac core:", " ".join(f"{s}:{v}" for s, v in sorted(tomac.items(), key=lambda x: rel_key(x[0]))))


# --- the table COMPAT.md carries ----------------------------------------------

def markdown(by):
    """One row per core: its builds, which load each other, what happens across
    the groups, and across CPUs."""
    cores = {}
    for (core, entry), m in by.items():
        c = cores.setdefault(core, {"groups": None, "bad": set(), "builds": set(), "arch": set(),
                                    "gen_failed": set()})
        info, cross = epochs(core, entry, m)
        spans = [g[0] if len(g) == 1 else f"{g[0]}..{g[-1]}" for g, _, _ in info if g != ["mac"]]
        c["groups"] = c["groups"] or spans
        c["bad"] |= {x for marks in cross.values() for x in marks} - GOOD
        c["builds"] |= {b for b, g in m["gen"].items() if g.get("ok") and b != "mac"}
        c["gen_failed"] |= {b for b, g in m["gen"].items() if not g.get("ok")}
        for (s, d), r in m["load"].items():
            if {s, d} == {"mac", "nightly"}:
                c["arch"].add(mark(r))
    out = ["| Core | Builds | Groups that load each other | Across groups | arm64 ↔ x86_64 |",
           "| --- | ---: | --- | --- | --- |"]
    for core, c in sorted(cores.items()):
        groups = " / ".join(c["groups"] or []) or "none ran"
        bad = "".join(sorted(c["bad"])) or ("—" if len(c["groups"] or []) <= 1 else "".join(sorted(GOOD)))
        arch = "".join(sorted(c["arch"])) or "—"
        out.append(f"| {core} | {len(c['builds'])} | {groups} | {bad} | {arch} |")
    return "\n".join(out)


if __name__ == "__main__":
    main()
