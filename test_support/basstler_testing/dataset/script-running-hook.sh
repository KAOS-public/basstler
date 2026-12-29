#!/bin/bash
# A git hook that runs a script, with what git sets for a hook.
#
# SCRIPT_THE_HOOK_RUNS names the script.
# ARGUMENTS_OF_THE_SCRIPT holds what it is given, one argument on each line.
# Fails from its 6th run on, so that a script whose own git commands run it ends.
RUNS="$0.runs"
echo run >> "${RUNS}"
[ "$(wc -l < "${RUNS}")" -le 5 ] || exit 1
IFS=$'\n'
set -f
# shellcheck disable=SC2086
exec "${SCRIPT_THE_HOOK_RUNS:?}" ${ARGUMENTS_OF_THE_SCRIPT:-}
