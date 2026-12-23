"""Runs the arms on every pull request, each in a fresh copy of the prepared folder.

Usage: run_arms.py CASES_FILE FOLDERS LIBRARIES WORK RUNS_FOLDER HIDDEN PARALLEL ARMS LAST_START PUBLISH...

The model is read from ``ARM_MODEL``. A run that has a file already is not repeated; one that was cut off gets no file and stops the
program, so the next start repeats it from its beginning. ``LAST_START`` is the time (UTC, ISO) after which no run starts, ``PUBLISH`` the
command called after every finished run.
"""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from headless_agent import HERE, run

SEED = 20261224
"""The seed of the order of the runs."""

MOST_SECONDS = 1500
"""How long a run may take."""

TOOLS = "Bash,Read,Edit,Write,Grep,Glob"
"""What an agent may use."""

CUT = threading.Event()
"""Set when a run was cut off, so that no other one starts."""

PUBLISHING = threading.Lock()
"""Held while a finished run is pushed."""

FINDINGS = {
    "type": "object",
    "required": ["findings"],
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["file", "line", "finding"],
                "properties": {
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "finding": {"type": "string"},
                },
            },
        }
    },
}
"""The form of the list of the arm that only lists."""


def edits_of(folder: Path) -> str:
    """:return: Everything a run changed, new files included, without what tests leave behind."""
    subprocess.run(["git", "-C", str(folder), "add", "-A", "-N", "."], check=True)
    return subprocess.run(
        ["git", "-C", str(folder), "diff", "--no-ext-diff", "HEAD", "--", ".", ":(exclude)*.pyc", ":(exclude)uv.lock"],
        check=True, capture_output=True, encoding="utf-8", errors="replace",
    ).stdout  # fmt: skip


def one_run(case: dict, arm: str, places: dict[str, Path]) -> tuple:
    """:return: What to print about one run, whose file is written."""
    name = f"{case['key']}-{arm}"
    target = places["runs"] / f"{name}.json"
    if target.exists():
        return name, "kept"
    if CUT.is_set() or datetime.now(UTC) >= datetime.fromisoformat(sys.argv[9]):
        return name, "not started"
    folder = places["work"] / name
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(places["folders"] / case["key"], folder, symlinks=True)
    start = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, encoding="utf-8").stdout.strip()  # fmt: skip
    prompts = HERE.parent / "prompts"
    prompt = (prompts / "task.md").read_text(encoding="utf-8").format(
        project=case["repository"].split("/")[1],
        title=case["title"],
        messages=case["messages"].strip()[:4000],
        sentence=(prompts / f"arm-{arm}.md").read_text(encoding="utf-8").strip(),
    )  # fmt: skip
    outcome = run(
        prompt,
        folder,
        os.environ["ARM_MODEL"],
        tools=TOOLS,
        schema=FINDINGS if arm == "B" else None,
        timeout=MOST_SECONDS,
        prefix=(
            str(HERE / "apart.sh"),
            str(folder),
            str(places["libraries"] / case["key"]),
            str(places["hidden"]),
        ),
    )
    answer = outcome["answer"] or {}
    stopped_by_us = (
        outcome["seconds"] >= MOST_SECONDS
        or answer.get("subtype") == "error_max_budget_usd"
    )
    if not stopped_by_us and answer.get("is_error", True):
        CUT.set()
        return name, "CUT OFF", outcome["seconds"], str(answer.get("result"))[:300], outcome["errors"][-300:]  # fmt: skip
    subprocess.run(
        ["git", "-C", str(folder), "reset", "-q", "--soft", start], check=True
    )
    outcome |= {"case": case["key"], "arm": arm, "edits": edits_of(folder)}
    target.write_text(json.dumps(outcome, indent=1), encoding="utf-8")
    shutil.rmtree(folder)
    with PUBLISHING:
        subprocess.run([*sys.argv[10:], f"Keep the raw outcome of {name}"], check=False)
    return name, answer.get("subtype"), outcome["seconds"], answer.get("total_cost_usd"), len(outcome["steps"]), len(outcome["edits"].splitlines())  # fmt: skip


def main() -> None:
    """Runs what is missing: all arms of a pull request before the next, in a shuffled order within it."""
    names = ("cases", "folders", "libraries", "work", "runs", "hidden")
    places = {
        name: Path(value).resolve()
        for name, value in zip(names, sys.argv[1:7], strict=True)
    }
    parallel, arms = int(sys.argv[7]), sys.argv[8]
    places["runs"].mkdir(parents=True, exist_ok=True)
    places["work"].mkdir(parents=True, exist_ok=True)
    cases = json.loads(places["cases"].read_text(encoding="utf-8"))
    jobs = []
    for case in cases:
        wanted = [arm for arm in arms if arm != "B" or case.get("place", 1) % 2]
        random.Random(f"{SEED}{case['key']}").shuffle(wanted)
        jobs += [(case, arm) for arm in wanted]
    with ThreadPoolExecutor(parallel) as pool:
        for line in pool.map(lambda job: one_run(*job, places), jobs):
            print(*line, flush=True)


if __name__ == "__main__":
    main()
