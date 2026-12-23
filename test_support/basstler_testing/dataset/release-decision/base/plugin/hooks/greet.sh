#!/bin/bash
# Greets a person.
while [ $# -gt 0 ]; do
  case "$1" in
    --person) PERSON="$2"; shift 2 ;;
    *) exit 2 ;;
  esac
done
echo "Hello ${PERSON}"
