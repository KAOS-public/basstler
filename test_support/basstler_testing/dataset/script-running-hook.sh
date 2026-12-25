#!/bin/bash
# A git hook that runs a script, with what git sets for a hook.
#
# SCRIPT_THE_HOOK_RUNS names the script.
exec "${SCRIPT_THE_HOOK_RUNS:?}"
