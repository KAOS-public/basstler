#!/bin/bash
# Build the clones, working copies and environments the search needs: set_up.sh WORK
set -u
W=$(realpath "$1"); here=$(cd "$(dirname "$0")" && pwd); mkdir -p "$W"/{clones,trees,envs,reg}
while read -r name repository; do
  [ -d "$W/clones/$name" ] || git clone -q --single-branch --shallow-since=2026-01-01 "https://github.com/$repository" "$W/clones/$name"
done < "$here/repositories.txt"
while read -r name packages; do
  git -C "$W/clones/$name" worktree add -q --detach "$W/trees/$name" HEAD
  uv venv -q --python 3.12 "$W/envs/$name"
  (cd "$W/trees/$name" && SETUPTOOLS_SCM_PRETEND_VERSION=99.0 AIOHTTP_NO_EXTENSIONS=1 uv pip install -q --python "$W/envs/$name/bin/python" pytest pytest-xdist pytest-mock hypothesis $packages)
done < "$here/environments.txt"
# mypy also needs: -e trees/mypy attrs filelock lxml psutil. fastmcp: fastmcp opentelemetry-sdk pytest-retry prefab-ui cryptography pydocket from the index.
# pytest-asyncio was added for scrapy, zarr, marimo, xarray and those naming it; elsewhere it stops the run.
# A project with several jobs needs a working copy per job: trees/<name>1, trees/<name>2.
