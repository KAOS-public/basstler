#!/bin/bash
# Stands in for python: writes each argument on a line of its own.
printf '%s\n' "$@" > "RECORDED"
exit EXIT_CODE
