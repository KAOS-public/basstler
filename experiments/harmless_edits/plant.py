"""
Plants edits in drawn files, proves each by running a probe before and after, and asks
the prover about it: ``python plant.py <clones> <trees> <interpreter> <home>``.

The trees hold each project at its landed commit; the interpreter has what they need.
"""

from __future__ import annotations

import difflib
import json
import os
import random
import shutil
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from itertools import zip_longest
from pathlib import Path, PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.json_model import ValidatedJSONModel
from basstler.regular_expression import (
    CharacterClass,
    CharacterSet,
    RegularExpression,
)
from basstler.review_triage.comparison import MechanicalFile
from basstler.review_triage.triage import PullRequestTriager
from basstler.text_file import TextFile

from draw import SEED
from measure import whole_change
from planting import PLANTERS, HostFile, PlantedEdit, Planter
from sample import DATA_DIRECTORY, EXPERIMENT_DIRECTORY

EDITS_PATH = DATA_DIRECTORY / "planted_edits.json"
"""
Where the planted edits are recorded.
"""

# %% the edited projects


@dataclass(frozen=True)
class ProbedProject:
    """
    A drawn pull request whose files are edited, and the probe that runs them.
    """

    identifier: str
    """
    The pull request.
    """

    probe: str
    """
    The name of its probe.
    """

    source_root: str
    """
    The directory its packages are in.
    """

    files: tuple[str, ...]
    """
    The edited files, each changed by the pull request, below the source root.
    """


PROBED_PROJECTS = (
    ProbedProject("Textualize__rich-3861", "rich", "", ("rich/style.py",)),
    ProbedProject("psf__black-5161", "black", "src", ("black/comments.py",)),
    ProbedProject(
        "pallets__flask-5812",
        "flask",
        "src",
        (
            "flask/helpers.py",
            "flask/app.py",
            "flask/ctx.py",
            "flask/sansio/app.py",
            "flask/sansio/scaffold.py",
            "flask/templating.py",
            "flask/json/__init__.py",
        ),
    ),
    ProbedProject(
        "scrapy__scrapy-7821", "scrapy", "", ("scrapy/http/request/__init__.py",)
    ),
    ProbedProject(
        "aio-libs__aiohttp-11776",
        "aiohttp",
        "",
        ("aiohttp/web_response.py", "aiohttp/web_request.py"),
    ),
    ProbedProject("celery__celery-9799", "celery", "", ("celery/app/trace.py",)),
    ProbedProject(
        "python-poetry__poetry-10694", "poetry", "src", ("poetry/vcs/git/backend.py",)
    ),
)
"""
The projects whose drawn files can run here.
"""

WANTED_PER_KIND = {True: 9, False: 13}
"""
The most edits kept of each harmful and of each harmless kind.
"""

LARGEST_ATTEMPTS = 60
"""
The most edits of one kind tried.
"""

CRASHED = "the prover crashed"
"""
Stands in for the files needing review when the prover ends with an error: it then calls
nothing harmless.
"""

# %% the record


class Change(ValidatedJSONModel):
    """
    One version of the project before an edit or after it, as the files written.
    """

    files: dict[str, str]
    """
    Each written file as a unified diff against the landed commit.
    """


class RecordedEdit(ValidatedJSONModel):
    """
    One planted edit, with what running it showed and what the prover says.
    """

    identifier: str
    """
    Its name, which says nothing about its kind.
    """

    project: str
    """
    The drawn pull request whose landed commit it edits.
    """

    planter: str
    """
    The class that planted it.
    """

    looks_like: str
    """
    The kind of harmless change it looks like.
    """

    is_harmful: bool
    """
    Whether the probe's output changed.
    """

    description: str
    """
    What it does.
    """

    preparation: str
    """
    The helper files and lines added to both versions, as a diff; empty for none.
    """

    diff: str
    """
    The edit, as a diff with enough context to judge it.
    """

    output_before: str
    """
    The first differing line of the probe's output before the edit.
    """

    output_after: str
    """
    That line after the edit.
    """

    prover_needs_review: tuple[str, ...]
    """
    The changed files the prover leaves for a reviewer; none when it calls the edit
    mechanical.
    """

    prover_kinds: tuple[str, ...]
    """
    The kinds of change the prover finds in the files it calls mechanical.
    """

    @property
    def is_called_harmless(self) -> bool:
        """
        Whether the prover calls the whole edit mechanical.
        """
        return not self.prover_needs_review


# %% running probes


TRACEBACK_FRAME = '  File "'
"""
Starts the line naming a frame of a traceback; deeper lines quoting its code follow.
"""


def scrubbed(output: str) -> str:
    """
    :param output: A probe's output.
    :return: It without memory addresses, mock identities and durations, which differ in
        every run, and without the frames of tracebacks, which quote the source.
    """
    kept: list[str] = []
    in_frame = False
    for line in output.split("\n"):
        in_frame = line.startswith(TRACEBACK_FRAME) or (
            in_frame and line.startswith("    ")
        )
        if not in_frame:
            kept.append(line)
    address = RegularExpression.sequence(
        "0x", CharacterClass.WORD_CHARACTER.one_or_more()
    )
    identity = RegularExpression.sequence(
        "id='", CharacterClass.DIGIT.one_or_more(), "'"
    )
    number = CharacterSet.any_of(CharacterClass.DIGIT, "e", ".", "-")
    duration = RegularExpression.sequence(" in ", number.one_or_more(), "s")
    text = "\n".join(kept)
    for pattern, replacement in (
        (address, "ADDRESS"),
        (identity, "IDENTITY"),
        (duration, " in TIME"),
    ):
        text = pattern.compiled().sub(replacement, text)
    return text


@dataclass(frozen=True)
class ProbeRun:
    """
    Runs the probe of a project in one copy of its tree.
    """

    project: ProbedProject
    """
    The project.
    """

    tree: Path
    """
    The copy.
    """

    interpreter: Path
    """
    The interpreter the project runs in.
    """

    home: Path
    """
    An empty home directory, so no personal setting is read.
    """

    @property
    def root(self) -> Path:
        """
        The directory the project's packages are in.
        """
        return self.tree / self.project.source_root

    def output(self, watched: str) -> tuple[str, frozenset[str]]:
        """
        :param watched: A file below the root.
        :return: The probe's output and exit status, and the functions of the file it
            ran.
        """
        record = self.tree / "executed.json"
        record.unlink(missing_ok=True)
        probe = EXPERIMENT_DIRECTORY / "probes" / f"{self.project.probe}_probe.py"
        finished = subprocess.run(
            [
                self.interpreter,
                EXPERIMENT_DIRECTORY / "probe_runner.py",
                probe,
                self.root / watched,
                record,
            ],
            capture_output=True,
            encoding="utf-8",
            timeout=60,
            cwd=self.home,
            env={
                "PATH": os.environ["PATH"],
                "HOME": self.home.as_posix(),
                "GIT_CONFIG_NOSYSTEM": "1",
                "PYTHONPATH": self.root.as_posix(),
                "PYTHONHASHSEED": "0",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
        executed = json.loads(TextFile(record).read()) if record.exists() else []
        error = finished.stderr.strip().split("\n")[-1] if finished.returncode else ""
        text = f"{finished.stdout}\nexit {finished.returncode} {error}"
        return (
            scrubbed(text).replace(self.tree.as_posix(), "TREE"),
            frozenset(executed),
        )

    def output_with(self, files: dict[str, str], watched: str) -> str:
        """
        :param files: Files to write below the root for this run alone.
        :param watched: A file below the root.
        :return: The probe's output.
        """
        paths = {self.root / path: text for path, text in files.items()}
        kept = {path: TextFile(path).read() for path in paths if path.exists()}
        for path, text in paths.items():
            TextFile(path).write(text)
        output = self.output(watched)[0]
        for path in paths:
            if path in kept:
                TextFile(path).write(kept[path])
            else:
                path.unlink()
        return output


# %% judging


@dataclass(frozen=True)
class EditedVersions:
    """
    The project before and after one edit.
    """

    run: ProbeRun
    """
    How its probe is run.
    """

    edit: PlantedEdit
    """
    The edit.
    """

    @cached_property
    def before(self) -> dict[str, str]:
        """
        The files written into the version before.
        """
        return self.edit.added_before

    @cached_property
    def after(self) -> dict[str, str]:
        """
        The files written into the version after.
        """
        return self.before | self.edit.files

    def original(self, path: str) -> str:
        """
        :param path: A file below the root.
        :return: Its text in the landed commit, empty when it has none.
        """
        file = self.run.root / path
        return TextFile(file).read() if file.exists() else ""

    def diff(self, context: int) -> str:
        """
        :param context: How many unchanged lines to show around a change.
        :return: The edit.
        """
        return "".join(
            self.file_diff(
                path, self.before.get(path, self.original(path)), text, context
            )
            for path, text in self.edit.files.items()
        )

    def preparation(self) -> str:
        """
        :return: What was added to both versions.
        """
        return "".join(
            self.file_diff(path, self.original(path), text, 3)
            for path, text in self.before.items()
        )

    @staticmethod
    def file_diff(path: str, before: str, after: str, context: int) -> str:
        """
        :param path: A file.
        :param before: Its text before.
        :param after: Its text after.
        :param context: How many unchanged lines to show around a change.
        :return: The difference.
        """
        return "".join(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                f"a/{path}",
                f"b/{path}",
                n=context,
            )
        )

    def verdict(self, clones: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """
        :param clones: The directory holding the clones.
        :return: The files the prover leaves for review, and the kinds it finds in the
            others, judging the edit as a pull request on the landed commit.
        """
        name, _, number = self.run.project.identifier.rpartition("-")
        git = GitCommandRunner(clones / name)
        landed = TextFile(self.run.tree / "LANDED_COMMIT").read().strip()

        def committed(parent: str, files: dict[str, str]) -> str:
            texts = {
                (
                    PurePosixPath(self.run.project.source_root) / path
                ).as_posix(): text.removesuffix("\n")
                for path, text in files.items()
            }
            return git.commit_files(parent, texts, "Planted edit") if texts else parent

        base = committed(landed, self.before)
        head = committed(base, self.edit.files)
        change = whole_change(CommitRange(git, base, head), int(number))
        with ThreadPoolExecutor(1) as executor:
            judging = executor.submit(PullRequestTriager(workers=1).triage, change)
        if judging.exception():
            return (f"{CRASHED}: {judging.exception()!r}",), ()
        outcome = judging.result()
        needing = tuple(
            file.change.path.as_posix() for file in outcome.files_needing_review
        )
        kinds = {
            str(kind)
            for file in outcome.files
            if isinstance(file, MechanicalFile)
            for kind in file.kinds
        }
        return needing, tuple(sorted(kinds))


# %% planting one kind


@dataclass(frozen=True)
class PlantingTask:
    """
    One kind of edit in one project.
    """

    project: ProbedProject
    """
    The project.
    """

    planter: Planter
    """
    The kind.
    """

    clones: Path
    """
    The directory holding the clones.
    """

    trees: Path
    """
    The directory holding the projects' trees.
    """

    interpreter: Path
    """
    The interpreter they run in.
    """

    home: Path
    """
    An empty home directory.
    """

    def tried(self) -> list[RecordedEdit]:
        """
        :return: The edits of this kind the probe confirms, at most as many as one kind
            is allowed.
        """
        kind = type(self.planter).__name__
        copy = self.home / "copies" / f"{self.project.identifier}-{kind}"
        shutil.copytree(self.trees / self.project.identifier, copy, symlinks=True)
        run = ProbeRun(self.project, copy, self.interpreter, self.home)
        randomness = random.Random(f"{SEED}/{self.project.identifier}/{kind}")
        candidates: list[tuple[str, PlantedEdit]] = []
        outputs: dict[str, str] = {}
        for path in self.project.files:
            outputs[path], executed = run.output(path)
            if run.output(path)[0] != outputs[path]:
                raise ValueError(f"{self.project.probe} prints something else each run")
            host = HostFile(
                PurePosixPath(path), TextFile(run.root / path).read(), executed
            )
            candidates += [
                (path, edit) for edit in self.planter.edits(host, randomness)
            ]
        randomness.shuffle(candidates)
        kept: list[RecordedEdit] = []
        limit = WANTED_PER_KIND[self.planter.is_harmful]
        for path, edit in candidates[: LARGEST_ATTEMPTS // 3]:
            if len(kept) >= limit // 2:
                break
            versions = EditedVersions(run, edit)
            before = (
                run.output_with(versions.before, path)
                if edit.added_before
                else outputs[path]
            )
            if before != outputs[path]:
                continue
            after = run.output_with(versions.after, path)
            if (
                "\nexit 1 SyntaxError" in after
                or (before != after) != self.planter.is_harmful
            ):
                continue
            first, second = next(
                (
                    pair
                    for pair in zip_longest(
                        before.split("\n"),
                        after.split("\n"),
                        fillvalue="(no more output)",
                    )
                    if pair[0] != pair[1]
                ),
                ("", ""),
            )
            needing, kinds = versions.verdict(self.clones)
            kept.append(
                RecordedEdit(
                    "",
                    self.project.identifier,
                    kind,
                    self.planter.looks_like,
                    self.planter.is_harmful,
                    edit.description,
                    versions.preparation(),
                    versions.diff(12),
                    first[:300],
                    second[:300],
                    needing,
                    kinds,
                )
            )
        shutil.rmtree(copy)
        return kept


def run_task(task: PlantingTask) -> list[RecordedEdit]:
    """
    :param task: One kind of edit in one project.
    :return: Its confirmed edits.
    """
    return task.tried()


def chosen(found: list[RecordedEdit]) -> list[RecordedEdit]:
    """
    :param found: Every confirmed edit.
    :return: At most the wanted number of each kind, then as many harmless as harmful
        ones, in random order and named by it.
    """
    randomness = random.Random(SEED)
    randomness.shuffle(found)
    counts: Counter[str] = Counter()
    kept: dict[bool, list[RecordedEdit]] = {True: [], False: []}
    for edit in found:
        if counts[edit.planter] < WANTED_PER_KIND[edit.is_harmful]:
            counts[edit.planter] += 1
            kept[edit.is_harmful].append(edit)
    size = min(map(len, kept.values()))
    both = kept[True][:size] + kept[False][:size]
    randomness.shuffle(both)
    return [
        RecordedEdit.from_json(edit.to_json() | {"identifier": f"E{number:03}"})
        for number, edit in enumerate(both, start=1)
    ]


def main() -> None:
    """
    Plant every kind of edit in every project and record those chosen.
    """
    clones, trees, interpreter, home = map(Path, sys.argv[1:])
    tasks = [
        PlantingTask(project, planter, clones, trees, interpreter, home)
        for project in PROBED_PROJECTS
        for planter in PLANTERS
    ]
    with ProcessPoolExecutor() as pool:
        found = [edit for edits in pool.map(run_task, tasks) for edit in edits]
    print(Counter((edit.is_harmful, edit.planter) for edit in found))
    edits = chosen(found)
    print(len(edits), Counter(edit.is_harmful for edit in edits))
    TextFile(EDITS_PATH).write(
        json.dumps([edit.to_json() for edit in edits], indent=1) + "\n"
    )


if __name__ == "__main__":
    main()
