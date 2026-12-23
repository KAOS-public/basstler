"""
Checks marks drawn at random by applying them to the version before and comparing the
compiled code and the outcome of the project's tests:

``python check_marks.py <clones> <work> <interpreter> <basstler interpreter>``.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from types import CodeType
from xml.etree import ElementTree

from basstler.git.commit_range import FileVersions
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from changed_lines import Difference, PythonText
from draw import SEED
from reader_folders import VersionSign
from sample import DATA_DIRECTORY, ChangedPath, Sample
from summarize import MARKS_DIRECTORY, ChangedLine, JudgedPullRequest, Mark, Reading

MARKS_PER_KIND = 8
"""
How many marks of each kind are drawn.
"""

COUNTERPART = "its counterpart in the other version"
"""
Says that a marked line replaced the line it changes, or was replaced by it.
"""

SMALLEST_SIMILARITY = 0.6
"""
How alike a removed and an added line must be to count as one changed line.
"""

TEST_TARGETS = {
    "KAOS-public__basstler-185": (
        "src",
        "tests/plan/test_check_dependency_readiness.py",
        "tests/plan/test_merged_items.py",
        "tests/plan_site",
        "tests/github",
        "tests/test_pull_request_state.py",
    ),
    "KAOS-public__basstler-13": ("src", "tests/test_upstream_reviews.py"),
    "KAOS-public__basstler-71": ("src", "tests/setup", "tests/plan/test_item_mode.py"),
    "KAOS-public__basstler-128": ("src", "tests/code_rules"),
    "pallets__flask-5812": ("src", "tests"),
    "pallets__flask-5818": ("src", "tests"),
    "psf__black-5242": ("src", "tests/test_black.py", "tests/test_format.py"),
    "celery__celery-9799": ("", "t/unit/app"),
    "aio-libs__aiohttp-11876": (
        "",
        "tests/test_client_ws.py",
        "tests/test_websocket_writer.py",
        "tests/test_http_writer.py",
        "tests/test_web_response.py",
        "tests/test_client_request.py",
    ),
    "python-poetry__poetry-11301": ("src", "tests/puzzle"),
    "python-poetry__poetry-10694": ("src", "tests/vcs"),
    "pytest-dev__pytest-14568": ("src", "testing/python/fixtures.py"),
}
"""
For each pull request whose tests can run here, the directory its packages are in and
the tests to run.

The others need libraries this machine does not have.
"""

# %% the record


class CheckedMark(ValidatedJSONModel):
    """
    One mark with what applying it showed.
    """

    reading: str
    """
    The reader.
    """

    pull_request: str
    """
    The pull request.
    """

    row: int
    """
    The mark's place in the reader's file, counted from one.
    """

    lines: str
    """
    The marked lines.
    """

    kind: str
    """
    The kind the reader gave.
    """

    reason: str
    """
    The reader's reason.
    """

    applied_with: str
    """
    Which other marks were applied together with it.
    """

    has_same_compiled_code: bool
    """
    Whether every changed file compiles to the same code, line numbers aside.
    """

    tests_before: dict[str, int] | None
    """
    How many tests ended in each way before; ``None`` when they cannot run here.
    """

    tests_changed: tuple[str, ...]
    """
    The tests whose outcome changed, at most ten.
    """

    source: str
    """
    The marked lines' text, at most twelve lines.
    """


# %% compiled code


def comparable(code: CodeType) -> tuple[object, ...]:
    """
    :param code: Compiled code.
    :return: All it holds except where in the source it stands.
    """
    return (
        code.co_name,
        code.co_code,
        code.co_names,
        code.co_varnames,
        code.co_freevars,
        code.co_cellvars,
        code.co_flags,
        code.co_exceptiontable,
        tuple(
            comparable(constant) if isinstance(constant, CodeType) else repr(constant)
            for constant in code.co_consts
        ),
    )


# %% applying marks


@dataclass(frozen=True)
class CheckedPullRequest:
    """
    A pull request some of whose marks are applied.
    """

    judged: JudgedPullRequest
    """
    The pull request.
    """

    clones: Path
    """
    The directory holding the clones.
    """

    work: Path
    """
    Where trees are written.
    """

    interpreter: Path
    """
    The interpreter its tests run in.
    """

    @property
    def repository(self) -> Path:
        """
        The clone it is in.
        """
        return self.clones / self.judged.drawn.identifier.rpartition("-")[0]

    @cached_property
    def changes(self) -> tuple[FileVersions, ...]:
        """
        Its changed Python files, in the order the readers saw them.
        """
        return tuple(
            change
            for change in self.judged.drawn.commits(self.clones).file_versions()
            if ChangedPath(change.path).is_python
        )

    def applied(self, lines: frozenset[ChangedLine]) -> dict[Path, str]:
        """
        :param lines: Changed lines.
        :return: The version before with only these lines changed, for every file they
            are in.
        """
        texts: dict[Path, str] = {}
        git = self.judged.drawn.commits(self.clones).git
        for position, change in enumerate(self.changes, start=1):
            if not any(line.file_position == position for line in lines):
                continue
            before = PythonText((change.base_text or "").strip("\n"))
            after = PythonText((change.head_text or "").strip("\n"))
            result: list[str] = []
            done = 0
            for hunk in Difference.between(git, before.text, after.text).hunks:
                start = hunk.removed.start - 1 if hunk.removed else hunk.removed.start
                result += before.lines[done:start]
                result += [
                    before.lines[number - 1]
                    for number in hunk.removed
                    if ChangedLine(position, VersionSign.BEFORE, number) not in lines
                ]
                result += [
                    after.lines[number - 1]
                    for number in hunk.added
                    if ChangedLine(position, VersionSign.AFTER, number) in lines
                ]
                done = start + len(hunk.removed)
            result += before.lines[done:]
            texts[Path(change.path)] = "\n".join(result) + "\n"
        return texts

    def with_counterparts(self, mark: Mark) -> dict[Path, str]:
        """
        :param mark: A mark.
        :return: The version before with each marked line and the most similar line of
            the other version in the same block swapped in place; nothing when a marked
            line has no counterpart at least as similar as ``SMALLEST_SIMILARITY``.
        """
        first = mark.lines[0]
        change = self.changes[first.file_position - 1]
        before = PythonText((change.base_text or "").strip("\n"))
        after = PythonText((change.head_text or "").strip("\n"))
        git = self.judged.drawn.commits(self.clones).git
        hunks = Difference.between(git, before.text, after.text).hunks
        result = list(before.lines)
        for line in mark.lines:
            is_removed = line.sign == VersionSign.BEFORE
            pairs = [
                (removed, added)
                for hunk in hunks
                for removed in hunk.removed
                for added in hunk.added
                if (removed if is_removed else added) == line.number
            ]
            likeness = {
                pair: SequenceMatcher(
                    None, before.lines[pair[0] - 1], after.lines[pair[1] - 1]
                ).ratio()
                for pair in pairs
            }
            best = max(pairs, key=likeness.__getitem__, default=None)
            if best is None or likeness[best] < SMALLEST_SIMILARITY:
                return {}
            result[best[0] - 1] = after.lines[best[1] - 1]
        return {Path(change.path): "\n".join(result) + "\n"}

    def compiles_alike(self, texts: dict[Path, str]) -> bool:
        """
        :param texts: Files with some marks applied.
        :return: Whether each compiles to the code of the version before.
        """
        versions = {Path(change.path): change.base_text for change in self.changes}
        return all(
            PythonText(text).has_tree_of(PythonText(versions[path] or "x = 1"))
            or (
                self.parses(text)
                and versions[path] is not None
                and comparable(compile(text, "file", "exec"))
                == comparable(compile(versions[path], "file", "exec"))
            )
            for path, text in texts.items()
        )

    @staticmethod
    def parses(text: str) -> bool:
        """
        :param text: The text of a file.
        :return: Whether it compiles.
        """
        with ThreadPoolExecutor(1) as executor:
            compiling = executor.submit(compile, text, "file", "exec")
        return compiling.exception() is None

    def outcomes(self, name: str, texts: dict[Path, str]) -> dict[str, str]:
        """
        :param name: A name for the run.
        :param texts: The files to write over the version before.
        :return: How each test ended, by its name.
        """
        tree = self.work / self.judged.drawn.identifier / name
        tree.mkdir(parents=True)
        commits = self.judged.drawn.commits(self.clones)
        archive = subprocess.run(
            ["git", "-C", self.repository, "archive", commits.base_commit],
            capture_output=True,
            check=True,
        )
        subprocess.run(["tar", "-x", "-C", tree], input=archive.stdout, check=True)
        for path, text in texts.items():
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            TextFile(tree / path).write(text)
        if (tree / "src/_pytest").exists():
            TextFile(tree / "src/_pytest/_version.py").write(
                'version = "9.1.0"\nversion_tuple = (9, 1, 0)\n'
            )
        root, *targets = TEST_TARGETS[self.judged.drawn.identifier]
        report = self.work / f"{self.judged.drawn.identifier}-{name}.xml"
        finished = subprocess.run(
            [
                self.interpreter,
                "-m",
                "pytest",
                *targets,
                "-q",
                "-p",
                "no:randomly",
                "-p",
                "no:cacheprovider",
                "--timeout=60",
                f"--junitxml={report}",
                "--continue-on-collection-errors",
                "-o",
                "addopts=",
                "-p",
                "pytester",
                "-W",
                "ignore::pytest.PytestDeprecationWarning",
                *(
                    []
                    if tree.parent.name.startswith("aio-libs")
                    else ["-p", "no:asyncio"]
                ),
            ],
            cwd=tree,
            capture_output=True,
            encoding="utf-8",
            env={
                "PATH": os.environ["PATH"],
                "HOME": (self.work / "home").as_posix(),
                "PYTHONPATH": f"{tree / root}:{tree}",
                "PYTHONHASHSEED": "0",
                "AIOHTTP_NO_EXTENSIONS": "1",
                "SETUPTOOLS_SCM_PRETEND_VERSION": "9.0.0",
            },
        )
        TextFile(report.with_suffix(".txt")).write(
            finished.stdout[-4000:] + finished.stderr[-4000:]
        )
        if not report.exists():
            return {"every test": "cannot start"}
        return {
            f"{case.get('classname')}::{case.get('name')}".replace(
                tree.as_posix(), "TREE"
            ): (case[0].tag if len(case) else "passed")
            for case in ElementTree.parse(report).iter("testcase")
        }


# %% drawing


def drawn_marks(
    judged: tuple[JudgedPullRequest, ...],
) -> list[tuple[JudgedPullRequest, Reading, int]]:
    """
    :param judged: The pull requests.
    :return: The marks to check, each as its place in a reading.
    """
    by_kind: dict[str, list[tuple[JudgedPullRequest, Reading, int]]] = {}
    for pull_request in judged:
        for reading in pull_request.readings:
            for place, mark in enumerate(reading.marks):
                if pull_request.code.intersection(mark.lines):
                    by_kind.setdefault(mark.kind, []).append(
                        (pull_request, reading, place)
                    )
    randomness = random.Random(SEED)
    return [
        chosen
        for kind in sorted(by_kind)
        for chosen in randomness.sample(
            by_kind[kind], min(MARKS_PER_KIND, len(by_kind[kind]))
        )
    ]


def main() -> None:
    """
    Check the drawn marks and record what happened.
    """
    clones, work, interpreter, own_interpreter = map(Path, sys.argv[1:])
    judged = tuple(JudgedPullRequest(drawn) for drawn in Sample.drawn().pull_requests)
    marks = drawn_marks(judged)
    baselines: dict[str, dict[str, str]] = {}
    known: dict[tuple[str, bool, frozenset[ChangedLine]], dict[str, str]] = {}

    def subject(pull_request: JudgedPullRequest) -> CheckedPullRequest:
        is_own = pull_request.drawn.identifier.startswith("KAOS-public")
        return CheckedPullRequest(
            pull_request, clones, work, own_interpreter if is_own else interpreter
        )

    def check(number: int) -> CheckedMark:
        pull_request, reading, place = marks[number]
        identifier = pull_request.drawn.identifier
        mark: Mark = reading.marks[place]
        target = subject(pull_request)
        same_kind = [other for other in reading.marks if other.kind == mark.kind]
        attempts = {
            "nothing": [mark],
            COUNTERPART: [mark],
            "the reader's marks of the same kind": same_kind,
            "all the reader's marks": list(reading.marks),
        }
        applied_with, alike, changed = "", False, ["every file: does not compile"]
        for attempt, (others, group) in enumerate(attempts.items()):
            applied_with = others
            lines = frozenset(line for one in group for line in one.lines)
            texts = (
                target.with_counterparts(mark)
                if others == COUNTERPART
                else target.applied(lines)
            )
            if not texts:
                continue
            if not all(map(target.parses, texts.values())):
                continue
            alike = target.compiles_alike(texts)
            if alike or identifier not in baselines:
                changed = []
            else:
                key = (identifier, others == COUNTERPART, lines)
                if key not in known:
                    known[key] = target.outcomes(f"{number}-{attempt}", texts)
                after = known[key]
                before = baselines[identifier]
                changed = [
                    f"{test}: {before.get(test)} -> {after.get(test)}"
                    for test in sorted(before.keys() | after.keys())
                    if before.get(test) != after.get(test)
                ]
            if not changed:
                break
        counts = (
            {
                outcome: list(baselines[identifier].values()).count(outcome)
                for outcome in set(baselines[identifier].values())
            }
            if identifier in baselines
            else None
        )
        source = [
            PythonText(
                (
                    target.changes[line.file_position - 1].base_text
                    if line.sign == VersionSign.BEFORE
                    else target.changes[line.file_position - 1].head_text
                ).strip("\n")
            ).lines[line.number - 1]
            for line in mark.lines[:12]
        ]
        row = TextFile(reading.path).read().split("\n")[place]
        return CheckedMark(
            reading.path.parent.relative_to(MARKS_DIRECTORY).as_posix(),
            identifier,
            place + 1,
            row.split("\t")[0],
            mark.kind,
            mark.reason,
            applied_with,
            alike,
            counts,
            tuple(changed[:10]),
            "\n".join(source),
        )

    (work / "home").mkdir(parents=True)
    runnable = {
        pull_request.drawn.identifier: pull_request
        for pull_request, _, _ in marks
        if pull_request.drawn.identifier in TEST_TARGETS
    }
    with ThreadPoolExecutor(4) as pool:
        baselines |= zip(
            runnable,
            pool.map(
                lambda one: subject(one).outcomes("before", {}), runnable.values()
            ),
            strict=True,
        )
        for name, outcomes in baselines.items():
            print(
                name,
                len(outcomes),
                {o: list(outcomes.values()).count(o) for o in set(outcomes.values())},
                flush=True,
            )
        checked = list(pool.map(check, range(len(marks))))
    TextFile(DATA_DIRECTORY / "checked_marks.json").write(
        json.dumps([mark.to_json() for mark in checked], indent=1) + "\n"
    )
    for mark in checked:
        print(
            mark.pull_request,
            mark.lines,
            mark.kind,
            "|",
            mark.applied_with,
            "|",
            mark.has_same_compiled_code,
            bool(mark.tests_before),
            mark.tests_changed[:2],
        )


if __name__ == "__main__":
    main()
