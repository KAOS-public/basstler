#!/bin/bash
set -euo pipefail

# Test stub standing in for an awk that ends a line at a NUL byte, as the one macOS ships
# descends from does.

perl -pe 's/\0.*//' | command -p awk "$@"
