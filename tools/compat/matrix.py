#!/usr/bin/env python3
"""Save-state compatibility across versions of the same libretro core.

    matrix.py run [--cores SLUG,...] [-j N] [--frames N]
    matrix.py versions

Runs in the Linux container (tools/compat/run.sh), with the corpus and the ROM
library mounted at their host paths. Reads .cache/compat/plan.json (prepare.py).

The cores are the buildbot's Linux x86_64 builds: every stable release's
RetroArch_cores.7z in .cache/compat/cores/<release>/, and the nightly of the day
in cores/nightly/. Releases that ship the same binary (same sha1) count once.

For each entry and each distinct build A:
  gen    replay the entry's script in A, save a state at its end (A.state).
For each pair of builds (A, B), B also A:
  load   load A.state in B, run FRAMES frames with no input, dump system RAM and
         the frame.
  fresh  B from power-on for the same frames, no state (what an ignored load
         looks like).
A pair is then compared with A's own load (A -> A): RAM and frame identical, how
much of each matches, whether B refused the state, crashed or hung.

The corpus's own state (made by the macOS arm64 nightly) is a further source,
"mac", loaded into every Linux build: it is the cross-architecture check.

Results: .cache/compat/results/<core>.jsonl, one line per run.
"""

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
COMPAT = os.path.join(ROOT, ".cache", "compat")
CORES = os.path.join(COMPAT, "cores")
RUNS = os.path.join(COMPAT, "runs")
RESULTS = os.path.join(COMPAT, "results")
BIOS = os.path.join(ROOT, ".cache", "bios")
EXE = os.environ.get("RETRO_RUN", "/usr/local/bin/retro-run")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import rastate  # noqa: E402


def rel_key(r):
    return (1, ()) if r == "nightly" else (0, tuple(int(x) for x in r.split(".")))


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def builds(buildbot):
    """Distinct builds of a core, oldest first: [{label, releases, path, sha1}]."""
    out = []
    for rel in sorted(os.listdir(CORES), key=rel_key):
        p = os.path.join(CORES, rel, f"{buildbot}_libretro.so")
        if not os.path.isfile(p):
            continue
        h = sha1(p)
        if out and out[-1]["sha1"] == h:
            out[-1]["releases"].append(rel)
            continue
        out.append({"label": rel, "releases": [rel], "path": p, "sha1": h})
    return out


def sysdir(work, system):
    d = os.path.join(work, "system")
    if os.path.isdir(d):
        return d
    os.makedirs(d)
    src = os.path.join(BIOS, system)

    def link(s, t):
        if os.path.isdir(s):
            os.makedirs(t)
            for f in sorted(os.listdir(s)):
                link(os.path.join(s, f), os.path.join(t, f))
        else:
            os.symlink(s, t)
    if os.path.isdir(src):
        for f in sorted(os.listdir(src)):
            link(os.path.join(src, f), os.path.join(d, f))
    return d


def retro_run(entry, core, work, script_text, state=None, timeout=600):
    os.makedirs(work, exist_ok=True)
    for d in ("saves",):
        os.makedirs(os.path.join(work, d), exist_ok=True)
    script = os.path.join(work, "run.txt")
    open(script, "w").write(script_text)
    exe = EXE
    if core.endswith(".dylib"):  # the host pass: the macOS harness for the core's arch
        exe = os.path.join(ROOT, "tools", "retro-run", "retro-run" + ("-x86_64" if "/x86_64/" in core else ""))
    cmd = [exe, "--core", core, "--rom", entry["rom"], "--savedir", os.path.join(work, "saves"),
           "--sysdir", sysdir(work, entry["system"]), "--shots", work, "--script", script,
           "--info", os.path.join(work, "info.json"), "--quiet", "--no-write"]
    if entry.get("options"):
        op = os.path.join(work, "options.txt")
        open(op, "w").write(entry["options"])
        cmd += ["--options", op]
    if entry.get("device"):
        cmd += ["--device", entry["device"]]
    if entry.get("accelerometer"):
        cmd += ["--accelerometer"]
    if state:
        cmd += ["--state", state]
    elif entry.get("srm"):
        cmd += ["--srm", entry["srm"]]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=work,
                           errors="replace")
        rc, err = p.returncode, p.stderr
    except subprocess.TimeoutExpired as e:
        rc, err = "timeout", (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
    info = {}
    try:
        info = json.load(open(os.path.join(work, "info.json")))
    except (OSError, ValueError):
        pass
    return rc, err[-2000:], info


def png_pixels(path):
    """RGB bytes of a PNG retro-run wrote (8-bit RGB, filter 0 on every row)."""
    try:
        b = open(path, "rb").read()
    except OSError:
        return None
    w, h = int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
    pos, idat = 8, b""
    while pos < len(b):
        n = int.from_bytes(b[pos:pos + 4], "big")
        if b[pos + 4:pos + 8] == b"IDAT":
            idat += b[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = 1 + w * 3
    return (w, h, b"".join(raw[y * stride + 1:(y + 1) * stride] for y in range(h)))


def similar(a, b):
    """Share of equal bytes when both exist and have the same size, else None."""
    if a is None or b is None or len(a) != len(b) or not a:
        return None
    if a == b:
        return 1.0
    eq, step = 0, 256
    for i in range(0, len(a), step):
        x, y = a[i:i + step], b[i:i + step]
        eq += len(x) if x == y else sum(1 for p, q in zip(x, y) if p == q)
    return round(eq / len(a), 6)


def read(path):
    try:
        return open(path, "rb").read()
    except OSError:
        return None


def core_bytes(path):
    b = read(path)
    if b is None:
        return None
    body, _ = rastate.unrzip(b)
    if body.startswith(b"RASTATE"):
        i = body.index(b"MEM ")
        n = int.from_bytes(body[i + 4:i + 8], "little")
        return body[i + 8:i + 8 + n]
    return body


def outcome(work):
    shot = png_pixels(os.path.join(work, "s.png"))
    return {"ram": read(os.path.join(work, "ram.bin")), "ram0": read(os.path.join(work, "ram0.bin")),
            "frame": shot[2] if shot else None,
            "dims": list(shot[:2]) if shot else None}


def entry_base(entry):
    tag = re.sub(r"[^A-Za-z0-9]+", "_", os.path.basename(entry["entry"]))[:60]
    return os.path.join(RUNS, entry["core"], tag)


def mac_state(entry, base):
    """The corpus's state as the core's own bytes (retro-run --state takes those)."""
    raw = os.path.join(base, "mac.state")
    if not os.path.exists(raw) and os.path.exists(entry["corpus_state"]):
        os.makedirs(base, exist_ok=True)
        open(raw, "wb").write(core_bytes(entry["corpus_state"]))
    return raw if os.path.exists(raw) else None


def load_script(frames, work):
    return f"ram {work}/ram0.bin\nwait {frames}\nram {work}/ram.bin\nshot s\n"


def run_once(entry, core_path, work, frames, state=None):
    if os.path.exists(os.path.join(work, "done")):
        return
    shutil.rmtree(work, ignore_errors=True)
    rc, err, _ = retro_run(entry, core_path, work, load_script(frames, work), state=state, timeout=600)
    json.dump({"rc": rc, "err": err}, open(os.path.join(work, "done"), "w"))


def run_entry(entry, bl, frames, pool, host_core=None):
    """Run what is missing. In the container: gen, loads and fresh runs of every
    Linux build. On the host (host_core): every state into the macOS core."""
    base = entry_base(entry)

    if host_core:
        srcs = [(g, os.path.join(base, "gen", g, "A.state")) for g in
                (os.listdir(os.path.join(base, "gen")) if os.path.isdir(os.path.join(base, "gen")) else [])]
        srcs = [(g, p) for g, p in srcs if os.path.exists(p)]
        m = mac_state(entry, base)
        if m:
            srcs.append(("mac", m))
        jobs = [(os.path.join(base, "load", f"{s}__mac"), p) for s, p in srcs]
        jobs.append((os.path.join(base, "fresh", "mac"), None))
        if m:
            jobs.append((os.path.join(base, "again", "mac"), m))
        list(pool.map(lambda j: run_once(entry, host_core, j[0], frames, j[1]), jobs))
        return

    def gen(b):
        work = os.path.join(base, "gen", b["label"])
        st = os.path.join(work, "A.state")
        if os.path.exists(os.path.join(work, "done")):
            return
        shutil.rmtree(work, ignore_errors=True)
        rc, err, info = retro_run(entry, b["path"], work,
                                  f"include {entry['script']}\nsavestate {st}\n", timeout=1800)
        json.dump({"rc": rc, "err": err, "releases": b["releases"], "sha1": b["sha1"], "info": info},
                  open(os.path.join(work, "done"), "w"))
    list(pool.map(gen, bl))
    srcs = [(b["label"], os.path.join(base, "gen", b["label"], "A.state")) for b in bl]
    srcs = [(s, p) for s, p in srcs if os.path.exists(p)]
    m = mac_state(entry, base)
    if m:
        srcs.append(("mac", m))
    jobs = [(os.path.join(base, "load", f"{s}__{b['label']}"), b["path"], p) for s, p in srcs for b in bl]
    jobs += [(os.path.join(base, "fresh", b["label"]), b["path"], None) for b in bl]
    jobs += [(os.path.join(base, "again", s), next(b["path"] for b in bl if b["label"] == s), p)
             for s, p in srcs if s != "mac"]
    list(pool.map(lambda j: run_once(entry, j[1], j[0], frames, j[2]), jobs))


def compare_entry(entry):
    """Records for everything run so far for an entry, from its run folders."""
    base = entry_base(entry)
    core, out = entry["core"], []
    gdir = os.path.join(base, "gen")
    for g in sorted(os.listdir(gdir)) if os.path.isdir(gdir) else []:
        try:
            d = json.load(open(os.path.join(gdir, g, "done")))
        except (OSError, ValueError):
            continue
        cb = core_bytes(os.path.join(gdir, g, "A.state"))
        info = d.get("info") or {}
        out.append({"kind": "gen", "core": core, "entry": entry["entry"], "build": g,
                    "releases": d.get("releases"), "sha1": d.get("sha1"), "rc": d["rc"],
                    "err": (d.get("err") or "")[-600:],
                    "core_version": info.get("version") or info.get("core_version") or info.get("library_version"),
                    "state_size": len(cb) if cb is not None else None,
                    "head": cb[:64].hex() if cb else None, "ok": cb is not None and d["rc"] == 0})
    m = mac_state(entry, base)
    if m:
        cb = core_bytes(m)
        out.append({"kind": "gen", "core": core, "entry": entry["entry"], "build": "mac", "releases": ["mac"],
                    "rc": 0, "core_version": entry.get("corpus_core_version"), "state_size": len(cb),
                    "head": cb[:64].hex(), "ok": True})
    ldir = os.path.join(base, "load")
    runs = {}
    for n in os.listdir(ldir) if os.path.isdir(ldir) else []:
        s, _, t = n.partition("__")
        try:
            runs[(s, t)] = (os.path.join(ldir, n), json.load(open(os.path.join(ldir, n, "done"))))
        except (OSError, ValueError):
            pass
    cache = {}

    def oc(w):
        if w not in cache:
            cache[w] = outcome(w)
        return cache[w]
    for (s, t), (w, d) in sorted(runs.items()):
        o = oc(w)
        ref = runs.get((s, s))
        r = oc(ref[0]) if ref else {"ram": None, "ram0": None, "frame": None}
        fw = os.path.join(base, "fresh", t)
        f = oc(fw) if os.path.isdir(fw) else {"ram": None, "frame": None}
        err = d.get("err") or ""
        rec = {"kind": "load", "core": core, "entry": entry["entry"], "src": s, "dst": t, "rc": d["rc"],
               "refused": "refused state" in err, "err": err[-400:],
               "ram_size": len(o["ram"]) if o["ram"] else None,
               "ram0_vs_own": similar(o["ram0"], r.get("ram0")),
               "ram_vs_own": similar(o["ram"], r["ram"]), "frame_vs_own": similar(o["frame"], r["frame"]),
               "ram_vs_fresh": similar(o["ram"], f["ram"]), "frame_vs_fresh": similar(o["frame"], f["frame"]),
               "dims": o["dims"]}
        aw = os.path.join(base, "again", s)
        if s == t and os.path.isdir(aw):
            g = oc(aw)
            rec["ram_repeat"] = similar(o["ram"], g["ram"])
            rec["frame_repeat"] = similar(o["frame"], g["frame"])
        out.append(rec)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "host", "compare", "versions"])
    ap.add_argument("--cores")
    ap.add_argument("-j", type=int, default=os.cpu_count())
    ap.add_argument("--frames", type=int, default=180)
    a = ap.parse_args()
    plan = json.load(open(os.path.join(COMPAT, "plan.json")))
    if a.cores:
        want = set(a.cores.split(","))
        plan = [p for p in plan if p["core"] in want]
    if a.cmd == "versions":
        for bb in sorted({p["buildbot"] for p in plan}):
            bl = builds(bb)
            print(f"{bb}: {len(bl)} builds  " + "  ".join(
                b["label"] + (f"..{b['releases'][-1]}" if len(b["releases"]) > 1 else "") for b in bl))
        return
    if a.cmd == "compare":
        os.makedirs(RESULTS, exist_ok=True)
        by = {}
        with cf.ProcessPoolExecutor(a.j) as pp:
            for entry, recs in zip(plan, pp.map(compare_entry, plan)):
                by.setdefault(entry["core"], []).extend(recs)
        for core, recs in by.items():
            with open(os.path.join(RESULTS, core + ".jsonl"), "w") as f:
                for r in recs:
                    f.write(json.dumps(r) + "\n")
        print(f"{sum(len(v) for v in by.values())} records for {len(by)} cores")
        return
    pool = cf.ThreadPoolExecutor(a.j)
    outer = cf.ThreadPoolExecutor(4)

    def one(entry):
        host_core = None
        if a.cmd == "host":
            out = subprocess.run([os.path.join(ROOT, "tools", "fetch-core.sh"), entry["core"]],
                                 capture_output=True, text=True)
            host_core = out.stdout.strip().splitlines()[-1] if out.returncode == 0 else None
            if not host_core:
                print(f"{entry['core']}: no macOS core", flush=True)
                return
        bl = [] if host_core else builds(entry["buildbot"])
        try:
            run_entry(entry, bl, a.frames, pool, host_core)
        except Exception as e:  # keep going: one entry's failure is reported, not fatal
            print(f"{entry['core']}: {e!r}", flush=True)
            return
        print(f"{entry['core']:<24} {os.path.basename(entry['entry'])[:44]:<44} done", flush=True)
    list(outer.map(one, plan))


if __name__ == "__main__":
    main()
