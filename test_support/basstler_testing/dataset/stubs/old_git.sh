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
  " rebase "*"--no-update-refs "*)
    echo "error: unknown option \`no-update-refs'" >&2
    exit 129 ;;
  " branch "*"--force "*)
    # Before git 2.38 only the branch checked out here is refused, whatever another
    # worktree does with the one named.
    branch="${*: -2:1}" commit="${*: -1}"
    if [ "$(run_git branch --show-current)" = "${branch}" ]; then
      echo "fatal: Cannot force update the current branch." >&2
      exit 128
    fi
    run_git update-ref "refs/heads/${branch}" "$(run_git rev-parse "${commit}")" ;;
  *) run_git "$@" ;;
esac
