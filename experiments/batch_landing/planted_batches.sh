#!/usr/bin/env bash
# Checks three planted batches of real commits, each holding a change that merges without
# a conflict and fails with another one. Pull requests are read from bare repositories made
# here; nothing is read from or written to GitHub.
#
# Usage: planted_batches.sh <a bare clone holding refs/pull/*/head> <an empty directory>
# Run it from a clone of the repository, with its environment first on PATH.
set -euo pipefail

source_repository="$(realpath "$1")"
mkdir -p "$2"
scratch="$(realpath "$2")"

# The suite the pair breaks.
suite_command="$(dirname "$(realpath "$0")")/notes_suite.sh"

# plant <name> <main's commit> <number>=<commit>...
plant() {
  local name="$1" main_commit="$2"
  shift 2
  local hub="$scratch/$name.git" planted
  git clone --quiet --bare "$source_repository" "$hub"
  git -C "$hub" update-ref refs/heads/main "$(git -C "$hub" rev-parse "$main_commit^{commit}")"
  for planted in "$@"; do
    git -C "$hub" update-ref "refs/pull/${planted%%=*}/head" \
      "$(git -C "$hub" rev-parse "${planted#*=}^{commit}")"
  done
}

check() {
  local name="$1"
  shift
  echo "== $name: $* (load $(cut -d' ' -f1-3 /proc/loadavg))"
  local status=0
  python -m basstler land batch "$@" --remote "$scratch/$name.git" --command "$suite_command" \
    > "$scratch/$name.log" 2>&1 || status=$?
  # What the tests printed stays in the log; the report starts at its verdict.
  sed -n -E '/^(passed|nothing-to-land|no-step-ran|base-fails|unstable): /,$p' "$scratch/$name.log"
  echo "exit $status"
  cp "$(git rev-parse --git-common-dir)/basstler/landing-record.json" "$scratch/$name-record.json"
}

# Main on 20 December before both halves: 483 as of 19 December builds reviews without a
# commit, 486 as of 20 December requires one.
plant both-halves 5cf660d13 496=0ad26719a 483=a6d05bd3e 505=c74441b 486=a5f2e37ae
check both-halves 496 483 505 486

# The same pair the other way round: the later half is the one dropped.
plant other-order 5cf660d13 496=0ad26719a 483=a6d05bd3e 505=c74441b 486=a5f2e37ae
check other-order 486 496 505 483

# Main on 23 December holds 483 already, so 486 as of 4891a0f38 fails with main itself,
# among four pull requests open that day. 496 conflicts in text.
plant change-behind-in-main f5622eafe 543=17c87f973 496=0ad26719a 486=4891a0f38 561=4e4f175f9 480=2bd758019 500=627a78005
check change-behind-in-main 543 496 561 486 480 500
