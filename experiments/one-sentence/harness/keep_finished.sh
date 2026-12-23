#!/bin/bash
# usage: keep_finished.sh <runs folder> <results folder inside the repository> <repeat> <how many runs>
# Collects, commits and pushes each run as soon as it is finished. A run with a session that the usage limit ended, or with
# anything private in its output, is not kept: its name goes to <runs folder>/held.log.
here="$(cd "$(dirname "$0")" && pwd)"; runs="$1"; results="$2"; mkdir -p "$results"; touch "$runs/held.log"
private="$(git -C "$here" config user.email)|/home/user|session_0|claude\.ai/code|gh[pousr]_[A-Za-z0-9]{20}|sk-ant-|Bearer [A-Za-z0-9]"
while :; do
  settled=0
  for record in "$runs"/*-"$3"/record; do
    run="$(basename "$(dirname "$record")")"
    if [ -d "$results/$run" ] || grep -q "^$run " "$runs/held.log"; then settled=$((settled + 1)); continue; fi
    if grep -lqiE '"result":"[^"]*(usage|weekly|session|hit your) limit' "$record"/*-transcript.jsonl; then
      echo "$run limit after $(ls "$record"/step-??.json 2>/dev/null | wc -l) steps" >> "$runs/held.log"; continue; fi
    [ -f "$record/step-20.json" ] || continue
    python3 "$here/../../many-changes/harness/collect.py" "$runs" "$runs/collected" "$run"
    if { cat "$runs/collected/$run"/record/*; xz -dc "$runs/collected/$run/talk.jsonl.xz"; cat $(find "$runs/collected/$run/program" -type f); } | grep -aqE "$private"; then
      echo "$run private" >> "$runs/held.log"; continue; fi
    cp -r "$runs/collected/$run" "$results/$run"
    cd "$results" && git add -f "$run" && git commit -qs -m "Keep the raw output of the run $run" -m "Made with AI assistance" -- "$run" && git push -q origin experiment/many-changes
  done
  [ "$settled" -ge "$4" ] && break
  sleep 20
done
