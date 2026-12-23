"""
Run form A and form B on pull requests as CI would see them.

``replay.py <results.jsonl> <work directory> <number:base:head>...`` writes one JSON
line a pull request. Form A is the step of ``tests.yml``, word for word, in a checkout
whose first parent is the base; the rules are this repository's, everything else the
pull request's.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import yaml

REPOSITORY = Path(__file__).resolve().parents[3]
"""
The checkout holding the form measured.
"""

OPTIONS = "packages/git/src/basstler/git/command_options.py"
"""
The one file outside the rules' package form A changes.
"""

COMPARISON_BRANCH = "origin/experiment/debt-only-falls"
"""
The branch holding form B's comparison.
"""

REPORT_LINE = re.compile(r"(?P<path>[^:]+):(?P<line>\d+): (?P<description>.+)")
"""
A violation as form A prints it.
"""


def run(*command: str, directory: Path, **options: Any) -> str:
    """
    :return: What the command prints; it must succeed.
    """
    return subprocess.run(
        command,
        cwd=directory,
        check=True,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        **options,
    ).stdout


# %% the checkouts


def worktree(*, directory: Path, commit: str) -> None:
    """
    Check the commit out in a worktree of its own, with its packages installed.
    """
    if not directory.exists():
        run(
            *("git", "worktree", "add", "--quiet", "--detach"),
            *(directory.as_posix(), commit),
            directory=REPOSITORY,
        )
    run("git", "checkout", "--quiet", "--force", commit, directory=directory)
    run(
        *("uv", "sync", "--quiet", "--frozen", "--all-packages"),
        directory=directory,
        env={k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"},
    )


def with_git_option(*, directory: Path, commit: str, parents: list[str]) -> str:
    """
    :return: A commit of *commit*'s files with the git option form A adds.
    """
    run("git", "checkout", "--quiet", "--force", commit, directory=directory)
    added = '    MERGE_BASE = "--merge-base"\n    """\n    Added.\n    """\n\n'
    source = (directory / OPTIONS).read_text(encoding="utf-8")
    anchor = '    MERGED = "--merged"\n'
    if anchor not in source:
        raise SystemExit(f"{commit} has another list of git options")
    (directory / OPTIONS).write_text(
        source.replace(anchor, added + anchor), encoding="utf-8"
    )
    run("git", "add", OPTIONS, directory=directory)
    tree = run("git", "write-tree", directory=directory).strip()
    flags = [flag for parent in parents for flag in ("-p", parent)]
    return run(
        "git", "commit-tree", tree, *flags, "-m", "Replay", directory=directory
    ).strip()


# %% the two forms


def checking_step() -> str:
    """
    :return: The shell of the step of ``tests.yml`` that runs form A.
    """
    workflow = yaml.safe_load(
        (REPOSITORY / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    )
    (command,) = (
        step["run"]
        for step in workflow["jobs"]["lint"]["steps"]
        if "code-rules check" in step.get("run", "")
    )
    return command


def timed(command: list[str], *, directory: Path, environment: dict[str, str]) -> dict:
    """
    :return: How the command ended, what it printed and how long it took.
    """
    load, start = os.getloadavg()[0], time.monotonic()
    ended = subprocess.run(
        command,
        cwd=directory,
        env=os.environ | environment,
        capture_output=True,
        encoding="utf-8",
    )
    return {
        "exit": ended.returncode,
        "seconds": round(time.monotonic() - start, 1),
        "load": round(load, 1),
        "out": ended.stdout,
        "errors": ended.stderr[-2000:],
    }


def form_a(*, checkout: Path, work: Path) -> dict:
    """
    :return: What the workflow's step reports in the checkout.
    """
    summary = work / "summary.md"
    summary.write_text("", encoding="utf-8")
    result = timed(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", checking_step()],
        directory=checkout,
        environment={
            "PATH": f"{checkout}/.venv/bin:{os.environ['PATH']}",
            "PYTHONPATH": f"{REPOSITORY}/packages/rules/src",
            "GITHUB_STEP_SUMMARY": summary.as_posix(),
        },
    )
    lines = result.pop("out").splitlines()
    matches = [REPORT_LINE.fullmatch(line) for line in lines]
    result["reports"] = [
        match.groupdict() | {"line": int(match["line"])} for match in matches if match
    ]
    result["other_output"] = [
        line for line, match in zip(lines, matches, strict=True) if not match
    ]
    return result


def comparison_environment(*, work: Path) -> dict[str, str]:
    """
    :return: The environment form B runs in: its comparison with this repository's rules.
    """
    checkout, rules = work / "comparison", work / "comparison-rules"
    if not rules.exists():
        worktree(directory=checkout, commit=COMPARISON_BRANCH)
        source = "packages/rules/src/basstler"
        run("cp", "-r", f"{REPOSITORY}/packages/rules/src", rules, directory=work)
        run(
            *("cp", "-r", f"{checkout}/{source}/code_rules/debt"),
            f"{rules}/basstler/code_rules/debt",
            directory=work,
        )
    return {
        "PATH": f"{checkout}/.venv/bin:{os.environ['PATH']}",
        "PYTHONPATH": rules.as_posix(),
    }


def form_b(*, checkout: Path, work: Path, base: str, head: str) -> dict:
    """
    :return: What the comparison of the two commits reports.
    """
    script = Path(__file__).with_name("compare_commits.py")
    result = timed(
        ["python", script.as_posix(), base, head],
        directory=checkout,
        environment=comparison_environment(work=work),
    )
    result["reports"] = [json.loads(line) for line in result.pop("out").splitlines()]
    return result


# %% every pull request

if __name__ == "__main__":
    results, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    comparison_environment(work=work)
    for argument in sys.argv[3:]:
        number, base, head = argument.split(":")
        checkout = work / "checkout"
        worktree(directory=checkout, commit=head)
        base = with_git_option(directory=checkout, commit=base, parents=[base])
        head = with_git_option(directory=checkout, commit=head, parents=[base, head])
        run("git", "checkout", "--quiet", "--force", head, directory=checkout)
        record = {
            "pull_request": int(number),
            "base": argument.split(":")[1],
            "head": argument.split(":")[2],
            "A": form_a(checkout=checkout, work=work),
            "B": form_b(checkout=checkout, work=work, base=base, head=head),
        }
        with results.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")
        print(
            number,
            *(
                f"{form}: exit {record[form]['exit']}, {len(record[form]['reports'])} "
                f"reports, {record[form]['seconds']} s;"
                for form in "AB"
            ),
            flush=True,
        )
