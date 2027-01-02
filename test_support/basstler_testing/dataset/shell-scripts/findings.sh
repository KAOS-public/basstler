#!/usr/bin/env bash
# What shellcheck warns of next to what is left out: a variable only another script reads,
# a sourced script, and a remark that is no warning.
source "./settings.sh"
read_by_a_sourced_script="unused here"
echo 'The home directory is $HOME'
cd "$1" # violation
echo "$(date) $never_assigned" # violation
