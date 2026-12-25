#!/usr/bin/env bash
# Run krrood check in one environment holding krrood's tools and every distribution of
# this checkout, so the check imports the code it reads. Arguments go to krrood check.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
editables=()
for distribution in packages/*/; do
    editables+=(--with-editable "$distribution")
done
exec uvx "${editables[@]}" --from "krrood-development-tools>=26.12.1" krrood check "$@"
