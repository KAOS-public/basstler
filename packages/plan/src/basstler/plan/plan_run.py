"""
Carries a plan's items onto one integration branch and keeps the run's state in a file,
so another session can go on where one stopped.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.plan.plan_run <command> --help
"""

from __future__ import annotations

import shlex
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.plan.model import ItemStatus, ManifestKey, PlanManifest
from basstler.json_model import ValidatedJSONModel
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile
from cyclopts import App
from krrood.exceptions import DataclassException
from pydantic import TypeAdapter

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which prints the commands' answers.
"""

FIXING_ROUND_LIMIT = 2
"""
How often an item a judge found unfit is fixed before it is set aside.
"""

ASSISTANCE_LINE = "Made with AI assistance"
"""
What a merge commit says of the help it was made with.
"""

GENERATED_FILES = ("AGENTS.md", "uv.lock", "plugin/hooks/hooks.json")
"""
The files a tool writes, whose lines nobody reviews.
"""

# %% errors


@dataclass(kw_only=True)
class ItemNotInRunError(DataclassException, LookupError):
    """
    Raised when a command names an item the run does not hold.
    """

    item_identifier: str
    """
    The id that was asked for.
    """

    def error_message(self) -> str:
        return f"the run holds no item {self.item_identifier!r}"

    def suggest_correction(self) -> str:
        return "take an id from the first column the table command prints"


@dataclass(kw_only=True)
class WrongStageError(DataclassException, ValueError):
    """
    Raised when an item is not where a command needs it to be.
    """

    item_identifier: str
    """
    The item.
    """

    stage: Stage
    """
    Where the item is.
    """

    needed: Stage
    """
    Where it has to be.
    """

    def error_message(self) -> str:
        return f"{self.item_identifier} is {self.stage}, not {self.needed}"

    def suggest_correction(self) -> str:
        return "take the steps between the two first; the table command shows them"


# %% the state


class Stage(StrEnum):
    """
    Where an item stands, in the order an item without trouble takes them.
    """

    WAITING = "waiting"
    """
    Nobody has started it.
    """

    BUILDING = "being built"
    """
    Its branch is open and changes.
    """

    TESTS_FAILED = "tests failed"
    """
    Its affected tests failed, on its own branch or on the merged tree.
    """

    BUILT = "waits for its judge"
    """
    Its affected tests pass on its own branch.
    """

    UNFIT = "to be fixed"
    """
    A judge found something to fix.
    """

    FIT = "fit to be merged"
    """
    A judge found nothing to fix.
    """

    MERGED = "merged"
    """
    It is on the integration branch, whose affected tests pass with it.
    """

    SET_ASIDE = "set aside"
    """
    It is not carried on in this run.
    """


class Step(ValidatedJSONModel):
    """
    One thing that happened to an item.
    """

    stage: Stage
    """
    The stage the item reached by it.
    """

    at: datetime
    """
    When it happened.
    """

    commit: str | None = None
    """
    The commit it was about.
    """

    note: str = ""
    """
    What a reader has to know about it, such as what a judge found.
    """


class RunItem(ValidatedJSONModel):
    """
    One item of the plan, with everything that happened to it.
    """

    identifier: str
    """
    The item's id in its plan.
    """

    title: str
    """
    What the item is, in one line.
    """

    touched_paths: tuple[str, ...] = ()
    """
    The files it is expected to change, and once it is built those it changed.
    """

    changed_lines: int | None = None
    """
    The lines its branch adds and removes, :data:`GENERATED_FILES` left out.
    """

    steps: tuple[Step, ...] = ()
    """
    What happened to it, oldest first.
    """

    @property
    def stage(self) -> Stage:
        """
        Where the item stands.
        """
        return self.steps[-1].stage if self.steps else Stage.WAITING

    @property
    def fixing_rounds(self) -> int:
        """
        How often a judge sent it back.
        """
        return sum(step.stage is Stage.UNFIT for step in self.steps)

    @property
    def duration(self) -> timedelta | None:
        """
        The time from its first step to its last, ``None`` before the first.
        """
        return self.steps[-1].at - self.steps[0].at if self.steps else None

    def after(
        self, *, stage: Stage, commit: str | None = None, note: str = ""
    ) -> RunItem:
        """
        :param stage: The stage the item reaches now.
        :param commit: The commit the step is about.
        :param note: What a reader has to know about the step.
        :return: The item with the step added.
        """
        step = Step(stage=stage, at=datetime.now(UTC), commit=commit, note=note)
        return replace(self, steps=(*self.steps, step))

    def judged(self, *, fit: bool, note: str) -> RunItem:
        """
        :param fit: Whether the judge found nothing to fix.
        :param note: What the judge found.
        :raises WrongStageError: If the item is not waiting for its judge.
        :return: The item after the verdict, set aside when its fixing rounds are used
            up.
        """
        self.require(stage=Stage.BUILT)
        if fit:
            stage = Stage.FIT
        elif self.fixing_rounds < FIXING_ROUND_LIMIT:
            stage = Stage.UNFIT
        else:
            stage = Stage.SET_ASIDE
        return self.after(stage=stage, commit=self.steps[-1].commit, note=note)

    def require(self, *, stage: Stage) -> None:
        """
        :raises WrongStageError: If the item is not at *stage*.
        """
        if self.stage is not stage:
            raise WrongStageError(
                item_identifier=self.identifier, stage=self.stage, needed=stage
            )

    @property
    def table_row(self) -> str:
        """
        The item as a row of the run's table.
        """
        minutes = (
            "" if self.duration is None else f"{self.duration // timedelta(minutes=1)}"
        )
        lines = "" if self.changed_lines is None else f"{self.changed_lines}"
        note = self.steps[-1].note.partition("\n")[0] if self.steps else ""
        return (
            f"| {self.identifier} | {self.stage} | {self.fixing_rounds} | {lines} | "
            f"{minutes} | {note} |"
        )


class PlanRun(ValidatedJSONModel):
    """
    One run of a plan's items onto an integration branch.
    """

    plan_identifier: str
    """
    The plan's id.
    """

    base_commit: str
    """
    The commit every item's branch starts from.
    """

    test_command: str
    """
    The command testing what changed since the revision put in place of ``{base}``.
    """

    items: tuple[RunItem, ...]
    """
    The plan's items, in its order.
    """

    @classmethod
    def from_manifest(
        cls, *, manifest: PlanManifest, base_commit: str, test_command: str
    ) -> PlanRun:
        """
        :param manifest: The plan to carry out.
        :param base_commit: The commit every item's branch starts from.
        :param test_command: The run's :attr:`test_command`.
        :return: A run of the items nobody started.
        """
        return cls(
            plan_identifier=manifest.identifier,
            base_commit=base_commit,
            test_command=test_command,
            items=tuple(
                RunItem(
                    identifier=item.identifier,
                    title=str(item.content[ManifestKey.TITLE.key]),
                )
                for item in manifest.items
                if item.status is ItemStatus.NOT_STARTED
            ),
        )

    def item_named(self, *, identifier: str) -> RunItem:
        """
        :raises ItemNotInRunError: If the run holds no such item.
        :return: The item with that id.
        """
        for item in self.items:
            if item.identifier == identifier:
                return item
        raise ItemNotInRunError(item_identifier=identifier)

    def with_item(self, *, changed: RunItem) -> PlanRun:
        """
        :return: The run with *changed* in the place of the item of its id.
        """
        return replace(
            self,
            items=tuple(
                changed if item.identifier == changed.identifier else item
                for item in self.items
            ),
        )

    def beside_each_other(self, *, count: int) -> list[RunItem]:
        """
        :param count: How many items to choose at most.
        :return: The first waiting items no two of which are expected to change one
            file.
        """
        chosen: list[RunItem] = []
        taken: set[str] = set()
        for item in self.items:
            if item.stage is Stage.WAITING and taken.isdisjoint(item.touched_paths):
                chosen.append(item)
                taken.update(item.touched_paths)
        return chosen[:count]

    @property
    def table(self) -> str:
        """
        Where every item stands, as a Markdown table.
        """
        heading = "| Item | Stage | Fixing rounds | Lines | Minutes | Last note |"
        rows = [item.table_row for item in self.items]
        return "\n".join([heading, "|---|---|---|---|---|---|", *rows])


# %% the checkout a step is taken in


@dataclass(frozen=True, kw_only=True)
class RunCheckout:
    """
    A checkout an item is built or merged in.
    """

    run: PlanRun
    """
    The run the item belongs to.
    """

    git: GitCommandRunner
    """
    Runs git in the checkout.
    """

    def tests_pass(self, *, since: str) -> bool:
        """
        :param since: The revision whose later changes are tested.
        :return: Whether the tests those changes can affect pass, their output shown as
            they run.
        """
        words = shlex.split(self.run.test_command.replace("{base}", since))
        return subprocess.run(words, cwd=self.git.working_directory).returncode == 0

    def with_measured_change(self, *, item: RunItem) -> RunItem:
        """
        :return: *item* with the files and lines the checked out branch changes.
        """
        measured = self.git.run(
            "diff", "--numstat", "--no-renames", f"{self.run.base_commit}...HEAD"
        )
        rows = [line.split("\t") for line in measured.splitlines()]
        return replace(
            item,
            touched_paths=tuple(path for _, _, path in rows),
            changed_lines=sum(
                int(added) + int(removed)
                for added, removed, path in rows
                if added.isdecimal() and path not in GENERATED_FILES
            ),
        )

    def merge(self, *, item: RunItem) -> RunItem:
        """
        Merge a fit item into the checked out integration branch, going back to where
        the branch was when the merged tree's tests fail.

        A merge that conflicts stays open: resolve it, commit it and merge again.

        :raises WrongStageError: If the item is not fit to be merged.
        :raises GitCommandFailed: If the merge conflicts.
        :return: The item after the merge.
        """
        item.require(stage=Stage.FIT)
        commit = item.steps[-1].commit
        if not self.git.contains(candidate=commit, descendant="HEAD"):
            self.git.run(
                *("merge", "--no-ff", "--signoff"),
                *("--message", f"Merge {item.identifier}: {item.title}"),
                *("--message", ASSISTANCE_LINE),
                commit,
            )
        merged = self.git.commit_at(reference="HEAD")
        if self.tests_pass(since="HEAD^1"):
            return item.after(stage=Stage.MERGED, commit=merged)
        self.git.run("reset", "--keep", "HEAD^1")
        return item.after(
            stage=Stage.TESTS_FAILED, commit=commit, note="on the merged tree"
        )


# %% the commands


app = App(help=__doc__)
"""
The command.
"""


def read_run(*, state: Path) -> PlanRun:
    """
    :param state: The file holding a run.
    :return: The run.
    """
    return TypeAdapter(PlanRun).validate_json(TextFile(path=state).read())


def write_run(*, run: PlanRun, state: Path) -> None:
    """
    Write *run* to its file and print where it stands.
    """
    text = TypeAdapter(PlanRun).dump_json(run, indent=2).decode()
    TextFile(path=state).write(text=f"{text}\n")
    logger.info(run.table)


@app.command
def start(
    manifest: Path,
    *,
    base_commit: str,
    test_command: str,
    state: Path,
) -> None:
    """
    Start a run of the plan's items nobody has started.

    :param manifest: The plan's ``plan.yaml``.
    :param base_commit: The commit every item's branch starts from.
    :param test_command: The command testing what changed since ``{base}``.
    :param state: The file to hold the run.
    """
    run = PlanRun.from_manifest(
        manifest=PlanManifest.from_file(path=manifest),
        base_commit=base_commit,
        test_command=test_command,
    )
    write_run(run=run, state=state)


@app.command
def expect(item: str, *touched_paths: str, state: Path) -> None:
    """
    Say which files an item is expected to change, which decides what is built beside
    it.
    """
    run = read_run(state=state)
    changed = replace(run.item_named(identifier=item), touched_paths=touched_paths)
    write_run(run=run.with_item(changed=changed), state=state)


@app.command
def choose(*, state: Path, count: int = 4) -> None:
    """
    Print the items to build next, beside each other.
    """
    for item in read_run(state=state).beside_each_other(count=count):
        logger.info(f"{item.identifier}: {item.title}")


@app.command
def record(item: str, stage: Stage, *, state: Path, note: str = "") -> None:
    """
    Record that an item is being built, or is set aside and why.
    """
    run = read_run(state=state)
    changed = run.item_named(identifier=item).after(stage=stage, note=note)
    write_run(run=run.with_item(changed=changed), state=state)


@app.command
def test(item: str, *, checkout: Path, state: Path) -> None:
    """
    Run the affected tests on an item's branch alone, and hand it to its judge when they
    pass.

    :param item: The item.
    :param checkout: The checkout its branch is checked out in, every change committed.
    :param state: The file holding the run.
    """
    run = read_run(state=state)
    git = GitCommandRunner(working_directory=checkout)
    built = RunCheckout(run=run, git=git)
    stage = (
        Stage.BUILT if built.tests_pass(since=run.base_commit) else Stage.TESTS_FAILED
    )
    changed = built.with_measured_change(item=run.item_named(identifier=item)).after(
        stage=stage, commit=git.commit_at(reference="HEAD")
    )
    # Read again: another item may have been recorded while the tests ran.
    write_run(run=read_run(state=state).with_item(changed=changed), state=state)
    sys.exit(stage is Stage.TESTS_FAILED)


@app.command
def judge(item: str, *, fit: bool, note: str, state: Path) -> None:
    """
    Record a judge's verdict.

    :param item: The item judged.
    :param fit: Whether nothing has to be fixed; ``--no-fit`` when something has to.
    :param note: What the judge found.
    :param state: The file holding the run.
    """
    run = read_run(state=state)
    changed = run.item_named(identifier=item).judged(fit=fit, note=note)
    write_run(run=run.with_item(changed=changed), state=state)


@app.command
def merge(item: str, *, state: Path, checkout: Path = Path()) -> None:
    """
    Merge a fit item into the integration branch and keep it only when the affected
    tests pass there.

    :param item: The item.
    :param checkout: The checkout the integration branch is checked out in.
    :param state: The file holding the run.
    """
    run = read_run(state=state)
    integration = RunCheckout(run=run, git=GitCommandRunner(working_directory=checkout))
    changed = integration.merge(item=run.item_named(identifier=item))
    write_run(run=run.with_item(changed=changed), state=state)
    sys.exit(changed.stage is Stage.TESTS_FAILED)


@app.command
def table(*, state: Path) -> None:
    """
    Print where every item stands.
    """
    logger.info(read_run(state=state).table)


if __name__ == "__main__":
    app()
