#!/bin/bash
# Run check_generated.py in shards, each without network and with every folder but OUT_FOLDER read-only.
# usage: run_generated.sh PYTHON STATEMENTS SNAPSHOT IMPORT_ROOTS OUT_FOLDER SHARDS
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$5"
for ((i = 0; i < $6; i++)); do
  unshare -n -m bash -c 'mount --bind "$6" "$6" && mount -o remount,bind,ro / ; cd "$6" && HOME="$6" TMPDIR="$6" PYTHONDONTWRITEBYTECODE=1 timeout 100 "$1" "$2/check_generated.py" "$3" "$4" "$5" "$6/generated-$7.json" 25 "$7" "$8"' \
    _ "$1" "$here" "$2" "$3" "$4" "$5" "$i" "$6" &
done
wait
