#!/usr/bin/env bash
# A function and a condition, each closed by a line of its own.
greet() {
  echo "Hello $1"
}
if [ "$1" != "" ]; then
  greet "$1"
fi
