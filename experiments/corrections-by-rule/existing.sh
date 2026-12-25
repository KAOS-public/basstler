#!/usr/bin/env bash
# Run the checkers main has today on the file before each drawn correction, one output file a correction:
# existing.sh <sample.json> <folder with ruff and python of main> <output folder> <part, 0 to 3>
set -euo pipefail
mkdir -p "$3"
sample="$(realpath "$1")" tools="$(realpath "$2")" output="$(realpath "$3")" root="$(git rev-parse --show-toplevel)"
clone="$(mktemp -d)"
git clone -q --shared --no-checkout "$root" "$clone"
cd "$clone"
editables=()
for distribution in "$root"/packages/*/; do editables+=(--with-editable "$distribution"); done
run() { # a checker ends with 1 when it finds something; what it ends with is kept
  "$@" 2>&1 < /dev/null | sed "s/^/$checker /" || echo "$checker ended with ${PIPESTATUS[0]}"
}
jq -r --argjson part "$4" 'to_entries[] | select(.key % 4 == $part).value | [.name, .commit, .path] | @tsv' "$sample" |
  while IFS=$'\t' read -r name commit path; do
    git checkout -qf "$commit^"
    cp "$root/pyproject.toml" .
    {
      checker=code-rules run "$tools/python" -m basstler code-rules check --all-lines "$path"
      checker=ruff run "$tools/ruff" check --output-format concise --config "$root/pyproject.toml" "$path"
      checker=krrood run uvx -q "${editables[@]}" --from "krrood-development-tools>=26.12.1" krrood check --all-lines "$path"
    } > "$output/$name.txt"
  done
