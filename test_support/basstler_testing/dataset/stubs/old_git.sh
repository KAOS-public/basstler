#!/bin/bash
set -uo pipefail

# Test stub standing in for git 2.30, as on Debian 11: it answers what a newer git
# answers, except for the features that git does not have, which it answers as 2.30.2 did.
#   STUB_GIT - the git each run is handed to

# Read since git 2.31; before, git takes no notice of it.
unset GIT_CONFIG_COUNT

before_subcommand=()
while [ $# -gt 0 ]; do
  case "$1" in
    -C | -c) before_subcommand+=("$1" "$2"); shift 2 ;;
    -*) before_subcommand+=("$1"); shift ;;
    *) break ;;
  esac
done
run_git() { "${STUB_GIT}" ${before_subcommand[@]+"${before_subcommand[@]}"} "$@"; }

case " $* " in
  " rev-parse "*"--path-format="*)
    # An option rev-parse does not know is part of its answer.
    shift
    for argument in "$@"; do
      case "${argument}" in
        --path-format=*) printf '%s\n' "${argument}" ;;
        *) run_git rev-parse "${argument}" || exit ;;
      esac
    done ;;
  " merge-tree --write-tree "*)
    # Before git 2.38 it takes a base and two sides, so the option is read as the base.
    if [ $# -eq 4 ]; then
      echo "fatal: unknown rev --write-tree" >&2
      exit 128
    fi
    echo "usage: git merge-tree <base-tree> <branch1> <branch2>" >&2
    exit 129 ;;
  " worktree add "*"--orphan "*)
    # Git 2.42 brought the option.
    echo "error: unknown option \`orphan'" >&2
    exit 129 ;;
  *) run_git "$@" ;;
esac
