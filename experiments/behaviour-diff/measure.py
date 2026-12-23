"""
Measures the behaviour diff on merged pull requests, step by step; a step skips what it has
already written, so it can be started again.

Usage:
    python experiments/behaviour-diff/measure.py pull-requests 521 560 --results <directory>
    python experiments/behaviour-diff/measure.py harmless --results <directory>
    python experiments/behaviour-diff/measure.py planted --results <directory>
    python experiments/behaviour-diff/measure.py tests --results <directory>
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Any

from cyclopts import App

sys.path.insert(0, Path(__file__).parent.as_posix())

from edited_commits import (  # noqa: E402
    ChangePlanter,
    EditedCommit,
    HarmlessCommit,
    PlantedChange,
    PlantedSample,
)

from basstler.behaviour_diff.behaviour import BehaviourDiff  # noqa: E402
from basstler.behaviour_diff.behaviour_page import BehaviourPage  # noqa: E402
from basstler.behaviour_diff.functions import (  # noqa: E402
    ComparedFunction,
    FileFunctions,
    FunctionVersion,
)
from basstler.git.command_options import GitOption  # noqa: E402
from basstler.git.commands import GitCommandRunner  # noqa: E402
from basstler.git.commit_range import CommitRange  # noqa: E402

app = App(help=__doc__)
"""
The command.
"""

LEFT_OUT = 523
"""
The pull request that changes 813 files mechanically, which is in no total.
"""

# %% what is measured


@dataclass(frozen=True)
class MergedPullRequest:
    """
    A pull request merged into the default branch.
    """

    git: GitCommandRunner
    """
    The checkout.
    """

    number: int
    """
    Its number.
    """

    merge: str
    """
    Its merge commit.
    """

    @classmethod
    def between(cls, git: GitCommandRunner, first: int, last: int) -> Iterator:
        """
        :return: The pull requests merged with these numbers, the lowest first.
        """
        merges = git.run(
            "log", GitOption.FIRST_PARENT, "--merges", "--format=%H %s", "origin/main"
        )
        numbers = {}
        for line in merges.splitlines():
            commit, _, subject = line.partition(" ")
            words = subject.split()
            if words[:3] == ["Merge", "pull", "request"]:
                numbers[int(words[3].lstrip("#"))] = commit
        yield from (
            cls(git, number, numbers[number])
            for number in sorted(numbers)
            if first <= number <= last
        )

    @cached_property
    def change(self) -> CommitRange:
        """
        The commits before and after it.
        """
        base = self.git.commit_at(reference=f"{self.merge}^1")
        return CommitRange(git=self.git, base_commit=base, head_commit=self.merge)

    def function_in_head(self, name: str) -> FunctionVersion:
        """
        :param name: The name of a function, by its file and qualified name.
        :return: The function as the head has it.
        """
        path, _, qualified_name = name.partition("::")
        text = self.git.file_at(commit=self.merge, path=path) or ""
        functions = FileFunctions(path=PurePosixPath(path), text=text).by_name()
        return functions[qualified_name]


@dataclass(frozen=True)
class Results:
    """
    The directory the results are written to.
    """

    directory: Path
    """
    The directory.
    """

    def read(self, name: str) -> dict[str, Any] | None:
        """
        :return: The document of that name, ``None`` while it is not written.
        """
        path = self.directory / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def write(self, name: str, document: dict[str, Any]) -> None:
        """
        Write a document.
        """
        path = self.directory / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document, indent=1), encoding="utf-8")

    def pull_requests(self, git: GitCommandRunner) -> Iterator[tuple]:
        """
        :return: Each pull request measured, with its document.
        """
        for path in sorted(self.directory.glob("pull-request-*.json")):
            number = int(path.stem.rpartition("-")[2])
            if number != LEFT_OUT:
                (pull_request,) = MergedPullRequest.between(git, number, number)
                yield pull_request, self.read(path.stem)


def compare(comparison: BehaviourDiff, title: str) -> tuple[BehaviourPage, dict]:
    """
    :return: The page of a comparison, and its document with the time and the load.
    """
    started, load = time.monotonic(), os.getloadavg()
    page = BehaviourPage(title=title, report=comparison.report())
    document = {
        **page.document(),
        "total_seconds": round(time.monotonic() - started, 1),
        "load_before": load,
        "load_after": os.getloadavg(),
        "processes": comparison.processes,
    }
    return page, document


def new_directory() -> Path:
    """
    :return: An empty directory for one comparison.
    """
    return Path(tempfile.mkdtemp(prefix="behaviour-diff-"))


def here() -> GitCommandRunner:
    """
    :return: The checkout the command is started in.
    """
    return GitCommandRunner(working_directory=Path.cwd())


# %% the steps


@app.command(name="pull-requests")
def measure_pull_requests(
    first: int, last: int, *, results: Path, processes: int = 2, unchanged: bool = True
) -> None:
    """
    Compare each merged pull request, and once more the functions it only moved or
    reformatted.
    """
    kept = Results(results)
    for pull_request in MergedPullRequest.between(here(), first, last):
        name = f"pull-request-{pull_request.number}"
        title = f"Behaviour diff of #{pull_request.number}"
        if kept.read(name) is None:
            comparison = BehaviourDiff(
                change=pull_request.change, work=new_directory(), processes=processes
            )
            page, document = compare(comparison, title)
            kept.write(name, document)
            (results / f"{name}.html").write_text(page.render(), encoding="utf-8")
            verdicts = Counter(each["verdict"] for each in document["functions"])
            print(name, document["total_seconds"], dict(verdicts), flush=True)
        document = kept.read(name)
        natural = f"natural-{pull_request.number}"
        if unchanged and document["unchanged"] and kept.read(natural) is None:
            comparison = BehaviourDiff(
                change=pull_request.change,
                work=new_directory(),
                processes=processes,
                runs_unchanged=True,
            )
            _, document = compare(comparison, title)
            kept.write(natural, document)
            print(natural, document["total_seconds"], flush=True)


@app.command(name="harmless")
def measure_harmless(*, results: Path, processes: int = 2) -> None:
    """
    Edit the changed functions of each pull request without changing what they do, and
    compare the head with that.
    """
    kept, git = Results(results), here()
    for pull_request, document in kept.pull_requests(git):
        name = f"harmless-{pull_request.number}"
        if kept.read(name) is not None or not document["functions"]:
            continue
        functions = tuple(
            pull_request.function_in_head(each["name"])
            for each in document["functions"]
        )
        texts, kinds = HarmlessCommit(functions).texts()
        work = new_directory()
        edited = EditedCommit(git, pull_request.merge).write(texts, work)
        after = {
            path: FileFunctions(path=path, text=text).by_name()
            for path, text in texts.items()
        }
        _, found = compare(
            BehaviourDiff(
                change=CommitRange(
                    git=git, base_commit=pull_request.merge, head_commit=edited
                ),
                work=work,
                processes=processes,
                known_functions=tuple(
                    ComparedFunction(
                        base=function,
                        head=after[function.path][function.qualified_name],
                    )
                    for function in functions
                ),
                known_tests=tuple(document["tests"]),
            ),
            name,
        )
        kept.write(name, {**found, "kinds": kinds})
        print(name, dict(Counter(each["verdict"] for each in found["functions"])))


@app.command(name="planted")
def measure_planted(*, results: Path, processes: int = 2, search: bool = False) -> None:
    """
    Plant behaviour changes in the changed functions of each pull request, one at a time,
    and compare the head with each.

    :param search: Whether tests are searched for again for each change, as the command
        does, instead of taking those found for the pull request.
    """
    kept, git = Results(results), here()
    for pull_request, document in kept.pull_requests(git):
        tests_of = document["tests"]
        planted = PlantedSample().choose(
            change
            for name, lines in document["lines_run"].items()
            for change in ChangePlanter(
                pull_request.function_in_head(name), frozenset(lines)
            ).changes()
        )
        for number, change in enumerate(planted):
            prefix = "planted-with-search" if search else "planted"
            name = f"{prefix}/{pull_request.number}-{number}"
            if kept.read(name) is not None:
                continue
            found = compare_planted(
                pull_request, change, processes, () if search else tuple(tests_of)
            )
            kept.write(name, found)
            print(name, change.kind, found["verdict"], found["total_seconds"], flush=True)


def compare_planted(
    pull_request: MergedPullRequest,
    planted: PlantedChange,
    processes: int,
    tests: tuple[str, ...],
) -> dict[str, Any]:
    """
    :return: What the comparison of the head with one planted change shows.
    """
    work = new_directory()
    function = pull_request.function_in_head(planted.function)
    texts = {function.path: planted.edit.apply(function.file_text)}
    edited = EditedCommit(pull_request.git, pull_request.merge).write(texts, work)
    _, document = compare(
        BehaviourDiff(
            change=CommitRange(
                git=pull_request.git,
                base_commit=pull_request.merge,
                head_commit=edited,
            ),
            work=work,
            processes=processes,
            known_tests=tests,
        ),
        planted.function,
    )
    sections = document["functions"]
    return {
        "pull_request": pull_request.number,
        "commit": edited,
        "function": planted.function,
        "kind": planted.kind,
        "line": planted.line,
        "before": planted.before,
        "after": planted.edit.text,
        "verdict": sections[0]["verdict"] if sections else "text not seen as changed",
        "section": sections[0] if sections else None,
        "total_seconds": document["total_seconds"],
    }


if __name__ == "__main__":
    app()
