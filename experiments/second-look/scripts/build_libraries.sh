#!/bin/bash
# Installs the libraries of one pull request, at the place where the runs will see them.
# usage: build_libraries.sh KEY FOLDERS LIBRARIES HIDDEN
key=$1 folders=$2 libraries=$3 hidden=$4
[ -e "$libraries/$key.done" ] && exit 0
here=$(dirname "$(realpath "$0")"); copy=$libraries/copy-$key
mkdir -p "$libraries/$key"; rm -rf "$copy"; cp -r "$folders/$key" "$copy"
"$here/apart.sh" "$copy" "$libraries/$key" "$hidden" bash -c '
export UV_CACHE_DIR=/root/.cache/second-look UV_PROJECT_ENVIRONMENT=/work/libraries VIRTUAL_ENV=/work/libraries SETUPTOOLS_SCM_PRETEND_VERSION=99.0.0
unset UV_NATIVE_TLS; export UV_SYSTEM_CERTS=1
pip() { uv pip install -q "$@" 2>&1 | tail -3; }
fresh() { uv venv -q --clear --python "$1" /work/libraries; }
case $1 in
  core-*) fresh 3.14; pip aiohasupervisor; pip -r requirements.txt -r requirements_test.txt
    changed=$(git diff --name-only HEAD~1 HEAD | grep -oE "homeassistant/components/[a-z0-9_]+" | cut -d/ -f3 | sort -u)
    python3 /work/component_requirements.py $changed http recorder conversation assist_pipeline frontend cloud mqtt bluetooth usb zeroconf stream onboarding ffmpeg tts > /tmp/needed.txt
    while read -r one; do pip "$one"; done < /tmp/needed.txt; pip -e . --no-deps ;;
  basstler-*) fresh 3.12; if [ -d packages ]; then for one in packages/*/; do pip -e "$one"; done; pip pytest pytest-xdist ruff docformatter black tqdm playwright; else pip -e ".[dev,test]"; pip -e . pytest pytest-xdist ruff docformatter black tqdm playwright; fi ;;
  xagent-*) uv sync -q --python 3.12 2>&1 | tail -3; pip pytest pytest-asyncio pytest-mock pytest-xdist respx fakeredis pandas ruff pypdf pdfplumber python-docx ;;
  mteb-*) fresh 3.12; pip torch --index-url https://download.pytorch.org/whl/cpu; pip -e . pytest pytest-xdist pytest-rerunfailures ruff; uv pip install -q --group test --group dev 2>/dev/null ;;
  pennylane-*) fresh 3.12; pip -e . pytest pytest-mock pytest-xdist flaky pytest-benchmark ruff black tomli jax==0.7.1 jaxlib==0.7.1 ;;
  pr-agent-*) cd /; fresh 3.12; pip -e /work/repository pytest pytest-asyncio pytest-mock ;;
  harness-sdk-*) fresh 3.12; pip -e "./strands-py[all]" pytest pytest-asyncio pytest-cov pytest-xdist moto ruff mypy ;;
  google-cloud-python-*) fresh 3.12; for one in $(git diff --name-only HEAD~1 HEAD | grep -oE "^packages/[a-z0-9-]+" | sort -u); do pip -e "$one[testing,requests,aiohttp]"; done; pip pytest pytest-asyncio pytest-localserver mock responses ;;
  deer-flow-*) (cd backend; uv sync -q --python 3.12 2>&1 | tail -3); pip pytest pytest-asyncio ;;
  superset-*) fresh 3.12; pip -r requirements/base.txt; grep -E "^[a-z]" requirements/development.txt | grep -vE "mysqlclient|python-ldap|pyhive|^-e|psycopg2==|prophet|cmdstan" | cut -d" " -f1 > /tmp/needed.txt; pip -r /tmp/needed.txt; pip -e . --no-deps; pip pytest pytest-mock pytest-asyncio ;;
  NVFlare-*) fresh 3.12; pip --torch-backend cpu torch torchvision; pip -e . pytest pytest-xdist pytest-mock ;;
  *) if [ -f uv.lock ]; then uv sync -q --all-packages --python 3.12 2>&1 | tail -3 || true; [ -x /work/libraries/bin/python ] || uv sync -q --python 3.12 2>&1 | tail -3; pip pytest pytest-asyncio
     else fresh 3.12; pip -e ".[dev,test,tests]"; [ -f requirements-dev.txt ] && pip -r requirements-dev.txt; [ -f requirements.txt ] && pip -r requirements.txt; pip pytest pytest-asyncio; fi ;;
esac
/work/libraries/bin/python --version; /work/libraries/bin/python -m pytest --version; uv pip list 2>/dev/null | wc -l' build "$key"
rm -rf "$copy"; touch "$libraries/$key.done"
