"""
Measures the behaviour diff on merged pull requests, step by step; a step skips what it has
already written, so it can be started again.

Usage:
    python experiments/behaviour-diff/measure.py pull-requests 521 560 --results <directory>
    python experiments/behaviour-diff/measure.py harmless --results <directory>
    python experiments/behaviour-diff/measure.py planted --results <directory>
    python experiments/behaviour-diff/measure.py reach 560 --results <directory>
    python experiments/behaviour-diff/measure.py tests --results <directory>
    python experiments/behaviour-diff/measure.py nearby-tests --results <directory>
"""

from __future__ import annotations

import itertools
import json
import os
import random
import sys
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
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
    FunctionComparison,
    FunctionVersion,
)
from basstler.behaviour_diff.probe.settings import RecordingLimits  # noqa: E402
from basstler.behaviour_diff.runs import ProbedCheckout, Recording  # noqa: E402
from basstler.behaviour_diff.test_files import ImportGraph, NearbyTests  # noqa: E402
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
                known_functions=tuple(
                    each
                    for each in FunctionComparison(
                        files=pull_request.change.file_versions()
                    ).functions()
                    if not each.is_changed
                ),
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
def measure_planted(
    *,
    results: Path,
    processes: int = 2,
    search: bool = False,
    for_each_function: int = 3,
    part: int = 0,
    parts: int = 1,
) -> None:
    """
    Plant behaviour changes in the changed functions of each pull request, one at a time,
    and compare the head with each. They are taken in an order drawn at random over all pull
    requests, so that those measured until the command is stopped are a random sample.

    :param search: Whether tests are searched for again for each change, as the command
        does, instead of taking those found for the pull request.
    :param for_each_function: How many changes are planted in one function at most.
    :param part: Which part of them is measured, counted from zero.
    :param parts: How many parts they are split into, one for each command run at once.
    """
    kept, git = Results(results), here()
    prefix = "planted-with-search" if search else "planted"
    planted = [
        (pull_request, document, f"{prefix}/{pull_request.number}-{number}", change)
        for pull_request, document in kept.pull_requests(git)
        for number, change in enumerate(
            planted_in(pull_request, document["lines_run"], for_each_function)
        )
    ]
    random.Random(PlantedSample.seed).shuffle(planted)
    for pull_request, document, name, change in planted[part::parts]:
        if kept.read(name) is not None:
            continue
        tests = calling_tests(
            ChangePlanter(pull_request.function_in_head(change.function), frozenset()),
            change,
            document["lines_run"][change.function],
            document["tests"],
        )
        found = compare_planted(
            pull_request, change, processes, () if search else tests
        )
        kept.write(name, found)
        print(name, change.kind, found["verdict"], found["total_seconds"], flush=True)


def planted_in(
    pull_request: MergedPullRequest,
    lines_run: dict[str, dict[str, list[int]]],
    for_each_function: int,
) -> list[PlantedChange]:
    """
    :param lines_run: The lines each test ran, by function.
    :param for_each_function: How many changes are planted in one function at most.
    :return: The changes chosen for one pull request.
    """
    return PlantedSample(for_each_function=for_each_function).choose(
        change
        for name, by_test in lines_run.items()
        for change in ChangePlanter(
            pull_request.function_in_head(name),
            frozenset(itertools.chain.from_iterable(by_test.values())),
        ).changes()
    )


def calling_tests(
    planter: ChangePlanter,
    change: PlantedChange,
    by_test: dict[str, list[int]],
    tests: list[str],
) -> tuple[str, ...]:
    """
    :param planter: What planted the change.
    :param change: The change.
    :param by_test: The lines of its function each test ran.
    :param tests: The tests run for the pull request, the quickest first.
    :return: Ten of the tests calling the function: as the command does, those running
        the changed line first, then the others.
    """

    def misses_the_line(test: str) -> bool:
        ran = replace(planter, lines_run=frozenset(by_test[test]))
        return not ran.runs(change.line)

    callers = [test for test in tests if test in by_test]
    return tuple(sorted(callers, key=misses_the_line))[:10]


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


# %% what the existing tests catch


@app.command(name="reach")
def measure_reach(
    number: int, *, results: Path, processes: int = 2, seconds: float = 5400
) -> None:
    """
    Run every test at the head of one pull request, to know which call each function
    measured.

    :param number: The pull request, the latest one measured, whose tests are the most.
    :param seconds: How long the run may take.
    """
    kept, git = Results(results), here()
    (latest,) = MergedPullRequest.between(git, number, number)
    functions = {}
    for _, document in kept.pull_requests(git):
        for name in (each["name"] for each in document["functions"]):
            path, _, qualified_name = name.partition("::")
            text = git.file_at(commit=latest.merge, path=path) or ""
            versions = FileFunctions(path=PurePosixPath(path), text=text).by_name()
            if qualified_name in versions:
                functions[name] = versions[qualified_name]
    checkout = ProbedCheckout.added_to(
        git, commit=latest.merge, name="every", work=new_directory()
    )
    recording = replace(checkout, functions=functions).run_tests(
        "every-test",
        files=[
            path.relative_to(checkout.directory)
            for path in sorted(checkout.directory.glob("packages/*/tests/**/test_*.py"))
        ],
        processes=processes,
        seconds=seconds,
        limits=RecordingLimits(
            calls_for_each_test=1, calls_for_each_process=10**9, records_values=False
        ),
    )
    tests: dict[str, set[str]] = defaultdict(set)
    for call in recording.calls:
        if call.test:
            tests[call.function].add(call.test)
    document = {
        "commit": latest.merge,
        "tests": {name: sorted(callers) for name, callers in tests.items()},
        "seconds": {test: round(t, 2) for test, t in recording.test_seconds.items()},
        "outcomes": Counter(recording.outcomes.values()),
    }
    kept.write("reach", document)
    print(len(tests), "functions called,", document["outcomes"])


@dataclass(frozen=True, kw_only=True)
class ExistingTests:
    """
    The existing tests of one pull request's head, run against planted changes.
    """

    checkout: ProbedCheckout
    """
    A copy of the head, where each change is planted in turn.
    """

    processes: int
    """
    How many tests run at once.
    """

    seconds: float
    """
    How long the tests of one change may take.
    """

    def failing(
        self, name: str, tests: list[str], path: PurePosixPath, text: str
    ) -> tuple[Recording, list[str]]:
        """
        Run tests until one fails.

        :param name: The run's name.
        :param tests: The tests, in their order.
        :param path: The file the change is planted in.
        :param text: The file's text with the change.
        :return: The run, and the tests that failed.
        """
        (self.checkout.directory / path).write_text(text, encoding="utf-8")
        files = dict.fromkeys(PurePosixPath(test.partition("::")[0]) for test in tests)
        run = self.checkout.run_tests(
            name,
            files=files,
            tests=tests,
            processes=self.processes,
            seconds=self.seconds,
            limits=RecordingLimits(),
            options=("-x",),
        )
        return run, [test for test, end in run.outcomes.items() if end == "failed"]


@app.command(name="tests")
def measure_tests(*, results: Path, processes: int = 2, seconds: float = 120) -> None:
    """
    Run the existing tests that call the function of each planted change, and see whether
    one that passed before now fails.

    :param seconds: How long the tests of one change may take, the quickest running first.
    """
    kept, git = Results(results), here()
    reach = kept.read("reach") or {"seconds": {}, "tests": {}}
    for pull_request, document in kept.pull_requests(git):
        names = [
            f"planted/{path.stem}"
            for path in sorted((results / "planted").glob(f"{pull_request.number}-*"))
        ]
        waiting = [each for each in names if kept.read(f"tests-of-{each}") is None]
        if not waiting:
            continue
        existing = ExistingTests(
            checkout=ProbedCheckout.added_to(
                git, commit=pull_request.merge, name="tests", work=new_directory()
            ),
            processes=processes,
            seconds=seconds,
        )
        for name in waiting:
            found = tests_of_planted(
                existing, pull_request, kept.read(name), document["lines_run"], reach
            )
            kept.write(f"tests-of-{name}", found)
            print(name, found["caught"], found["tests_run"], flush=True)
        git.run(
            "worktree",
            "remove",
            GitOption.FORCE,
            existing.checkout.directory.as_posix(),
        )


def tests_of_planted(
    existing: ExistingTests,
    pull_request: MergedPullRequest,
    planted: dict[str, Any],
    lines_run: dict[str, dict[str, list[int]]],
    reach: dict[str, Any],
) -> dict[str, Any]:
    """
    :param planted: The planted change, as :func:`compare_planted` found it.
    :param lines_run: The tests the comparison of the pull request ran, by the function
        they call.
    :param reach: What :func:`measure_reach` wrote.
    :return: Whether the existing tests catch it.
    """
    seconds = reach["seconds"]
    tests = {
        *lines_run[planted["function"]],
        *reach["tests"].get(planted["function"], ()),
    }
    ordered = sorted(tests, key=lambda test: (seconds.get(test, 0), test))
    path = PurePosixPath(planted["function"].partition("::")[0])
    name = f"{pull_request.number}-{planted['line']}-{planted['kind'].split()[0]}"
    run, failed = existing.failing(
        name,
        ordered,
        path,
        pull_request.git.file_at(commit=planted["commit"], path=path.as_posix()),
    )
    unchanged = pull_request.git.file_at(
        commit=pull_request.merge, path=path.as_posix()
    )
    _, failing_anyway = (
        existing.failing(f"{name}-unchanged", failed, path, unchanged)
        if failed
        else (None, [])
    )
    (existing.checkout.directory / path).write_text(unchanged, encoding="utf-8")
    output = (run.directories[0] / "output.txt").read_text(encoding="utf-8")
    breaks_import = not run.outcomes and "Interrupted: " in output
    return {
        "caught": breaks_import or bool(set(failed) - set(failing_anyway)),
        "breaks_import": breaks_import,
        "caught_by": sorted(set(failed) - set(failing_anyway)),
        "failing_anyway": failing_anyway,
        "tests_known": len(tests),
        "tests_run": len(run.outcomes),
    }


def cannot_load(run: Recording) -> bool:
    """
    :return: Whether a test file of a run could not be loaded, so none of its tests ran.
    """
    output = (run.directories[0] / "output.txt").read_text(encoding="utf-8")
    return "ERROR collecting" in output


@app.command(name="nearby-tests")
def measure_nearby_tests(
    *,
    results: Path,
    processes: int = 2,
    seconds: float = 90,
    file_count: int = 12,
    backwards: bool = False,
) -> None:
    """
    Hold each planted change the tests known to call its function did not catch against
    whole test files near it, so that the tests are not judged by the tool's own search.

    :param seconds: How long the files of one change may run.
    :param file_count: How many files run, those naming the function first.
    :param backwards: Whether to start with the latest pull request, for a second command
        beside the first.
    """
    kept, git = Results(results), here()
    pull_requests = list(kept.pull_requests(git))
    for pull_request, _ in reversed(pull_requests) if backwards else pull_requests:
        for path in sorted(
            (results / "tests-of-planted").glob(f"{pull_request.number}-*")
        ):
            name = f"nearby-tests-of-planted/{path.stem}"
            known = kept.read(f"tests-of-planted/{path.stem}")
            if known["caught"] or kept.read(name) is not None:
                continue
            planted = kept.read(f"planted/{path.stem}")
            function = pull_request.function_in_head(planted["function"])
            checkout = ProbedCheckout.added_to(
                git, commit=pull_request.merge, name="near", work=new_directory()
            )
            files = NearbyTests(
                graph=ImportGraph(checkout=checkout.directory)
            ).files_for(ComparedFunction(base=function, head=function))[:file_count]
            edited = checkout.directory / function.path
            unchanged = edited.read_text(encoding="utf-8")
            edited.write_text(
                git.file_at(commit=planted["commit"], path=function.path.as_posix()),
                encoding="utf-8",
            )
            run = checkout.run_tests(
                "changed",
                files=files,
                processes=processes,
                seconds=seconds,
                limits=RecordingLimits(),
            )
            failed = [test for test, end in run.outcomes.items() if end == "failed"]
            edited.write_text(unchanged, encoding="utf-8")
            again = checkout.run_tests(
                "unchanged",
                files=dict.fromkeys(
                    PurePosixPath(test.partition("::")[0]) for test in failed
                ),
                tests=failed,
                processes=processes,
                seconds=seconds,
                limits=RecordingLimits(),
            )
            passed = [test for test, end in again.outcomes.items() if end == "passed"]
            breaks_loading = cannot_load(run) and not cannot_load(
                checkout.run_tests(
                    "loading",
                    files=files,
                    processes=processes,
                    seconds=seconds,
                    limits=RecordingLimits(),
                    options=("--collect-only",),
                )
            )
            caught = breaks_loading or bool(set(failed) & set(passed))
            kept.write(
                name,
                {
                    "caught": caught,
                    "breaks_loading": breaks_loading,
                    "caught_by": sorted(set(failed) & set(passed)),
                    "files": [file.as_posix() for file in files],
                    "tests_run": len(run.outcomes),
                },
            )
            print(name, caught, len(run.outcomes), flush=True)
            git.run(
                "worktree",
                "remove",
                GitOption.FORCE,
                checkout.directory.as_posix(),
            )


if __name__ == "__main__":
    app()
