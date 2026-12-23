#!/bin/bash
# Greets a person.
while [ $# -gt 0 ]; do
  case "$1" in
    --person) PERSON="$2"; shift 2 ;;
    --loudly) LOUDLY=true; shift ;;
    *) exit 2 ;;
  esac
done
echo "Hello ${PERSON}"
