#!/bin/bash
shopt -s extglob
# drive-retry.sh ROM PLAN OUT TIMEOUT [TRIES]: ~/Wine/project64/drive.sh, again when Wine dies
# before the plan quits (Project64 under Wine crashes now and then, more often the longer it runs).
#
# Save/ is emptied before the first try only. If the plan saves states ({"at": n, "key": "74"}, F5;
# the harness keeps each as OUT/try<t>/state<n>.pj.zip), a later try puts back the last state saved
# at least 60 polls before the crash, loads it (F7 at poll 150, or the plan's "resume_at", after
# its "resume_pre" steps) and carries on from poll n.
# START_STATE=<state.pj.zip> START_FRAME=<n> STATE_NAME=<folder/name.pj.zip under Save/> make the
# first try start that way too. A {"at": n, "require": [addr, value]} step that fails ends the try
# and the next one starts over the same way (a check that the game took the intended path). At the end each try's pictures are gathered in OUT and log.txt holds
# every try's log, one after the other.
rom="$1" plan="$2" out="$3" timeout="$4" tries="${5:-3}"
save="$HOME/Wine/project64/Project64/Save"
rm -rf "$out"; mkdir -p "$out"
rm -rf "$save/"*
gather() { for d in "$out"/try*; do cp "$d"/*.png "$d"/*.bin "$out"/ 2>/dev/null; echo "== $(basename "$d")"; cat "$d/log.txt"; done >"$out/log.txt"; }
resume_plan() { # resume_plan <poll> <dst>: the plan's steps after <poll>, after loading the state
  python3 -I - "$plan" "$1" "$2" <<'PY'
import json, sys
plan, s, dst = sys.argv[1], int(sys.argv[2]), sys.argv[3]
p = json.load(open(plan))
at = p.get("resume_at", 150)
p["steps"] = p.get("resume_pre", []) + [{"at": at, "key": "76"}, {"at": at, "setframe": s}] + [x for x in p["steps"] if x["at"] > s]
json.dump(p, open(dst, "w"))
PY
}
# EXTRA_SAVE="<file>:<path under Save/>[;<file>:<path>...]" puts other files there (a Controller
# Pak, an EEPROM) before the first try.
put_extra() {
  local e; local IFS=';'
  for e in $EXTRA_SAVE; do mkdir -p "$(dirname "$save/${e#*:}")"; cp "${e%%:*}" "$save/${e#*:}"; done; true
}
# put_state <state.pj.zip>: also puts back the Controller Paks kept with it (<state>.<name>.mpk,
# read when F5 was sent), or, for a state without any, removes the paks a crashed try left.
put_state() {
  local d="$save/$(dirname "$STATE_NAME")" p
  mkdir -p "$d"; cp "$1" "$save/$STATE_NAME"; rm -f "$d"/*.mpk; put_extra
  for p in "${1%.pj.zip}".*.mpk; do [ -f "$p" ] && cp "$p" "$d/${p##*/state*([0-9]).}"; done; true
}
cur="$plan" from=0
if [ -n "$START_STATE" ]; then
  put_state "$START_STATE"; from="$START_FRAME"; resume_plan "$from" "$out/resume0.json"; cur="$out/resume0.json"
fi
for ((t = 1; t <= tries; t++)); do
  pkill -f Project64.exe 2>/dev/null; sleep 1
  [ "$t" = 1 ] && [ -z "$START_STATE" ] && put_extra
  "$HOME/Wine/project64/drive.sh" "$rom" "$cur" "$out/try$t" "$timeout" >/dev/null
  if grep -q 'require .* failed' "$out/try$t/log.txt" 2>/dev/null; then echo "try $t: $(grep -o 'require .* failed: [0-9]*' "$out/try$t/log.txt")"; continue; fi
  if grep -q ': quit' "$out/try$t/log.txt" 2>/dev/null; then echo "try $t: finished"; gather; exit 0; fi
  echo "try $t: died at $(grep tick "$out/try$t/log.txt" | tail -1)"
  # The state file's name under Save/, from the harness's "kept" lines.
  [ -z "$STATE_NAME" ] && STATE_NAME=$(grep -ho 'kept .*' "$out"/try*/log.txt | head -1 | sed 's/^kept //; s/.*\\Save\\//; s#\\#/#g')
  last=$(grep -oE '^[0-9]+' "$out/try$t/log.txt" | sort -n | tail -1)
  s=$(ls "$out/try$t" | sed -n 's/^state\([0-9]*\)\.pj\.zip$/\1/p' | sort -n | awk -v l="$last" '$1 + 60 <= l' | tail -1)
  if [ -n "$s" ]; then cp "$out/try$t/state$s".* "$out/"; from=$s; fi
  if [ "$from" -gt 0 ] && [ -n "$STATE_NAME" ]; then
    if [ -f "$out/state$from.pj.zip" ]; then put_state "$out/state$from.pj.zip"; else put_state "$START_STATE"; fi
    resume_plan "$from" "$out/resume$t.json"; cur="$out/resume$t.json"; echo "  resume from poll $from"
  fi
done
gather
exit 1
