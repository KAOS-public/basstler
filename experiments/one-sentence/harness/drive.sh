#!/bin/bash
# usage: drive.sh <frozen one-sentence folder> <runs folder> <repeat>   All arms and programs of one round together.
for project in notes shifts query spans stock layout; do for arm in A N P; do
  python3 "$1/harness/run_chain.py" $project $arm "$3" "$2" > "$2/$project-$arm-$3.log" 2>&1 &
done; done
wait; echo "round $3 done $(date -u)" >> "$2/drive.log"
