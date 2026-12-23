"""
The run of a plan's items: which are chosen together, when an item is set aside, and
that the integration branch keeps an item only when its tests pass there.
"""

from __future__ import annotations

import shlex
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.plan.model import ItemStatus, PlanManifest
from basstler.plan.plan_run import (
    ASSISTANCE_LINE,
    FIXING_ROUND_LIMIT,
    ItemNotInRunError,
    PlanRun,
    RunCheckout,
    RunItem,
    Stage,
    WrongStageError,
    read_run,
    write_run,
)

# %% runs


def manifest_of(**status_by_identifier: ItemStatus) -> PlanManifest:
    """
    :return: A plan holding an item of each id at its status.
    """
    return PlanManifest(
        content={
            "id": "a-plan",
            "items": [
                {"id": identifier, "title": f"Do {identifier}", "status": status.value}
                for identifier, status in status_by_identifier.items()
            ],
        }
    )


@pytest.fixture
def run() -> PlanRun:
    """
    :return: A run of three items, whose tests pass while no file is called broken.
    """
    test = "import pathlib, sys; sys.exit(pathlib.Path('broken').exists())"
    return PlanRun.from_manifest(
        manifest=manifest_of(
            first=ItemStatus.NOT_STARTED,
            landed=ItemStatus.DONE,
            second=ItemStatus.NOT_STARTED,
            third=ItemStatus.NOT_STARTED,
        ),
        base_commit="main",
        test_command=shlex.join([Path(sys.executable).as_posix(), "-c", test]),
    )


def test_a_run_holds_the_items_nobody_started(run):
    """
    A finished item of the plan is not part of the run.
    """
    assert [item.identifier for item in run.items] == ["first", "second", "third"]


def test_an_item_the_run_does_not_hold_is_refused(run):
    """
    Naming an item outside the run is an error, not a silent new item.
    """
    with pytest.raises(ItemNotInRunError):
        run.item_named(identifier="landed")


def test_a_run_reads_back_as_it_was_written(run, tmp_path):
    """
    Another session finds the run as it was left.
    """
    state = tmp_path / "run.json"
    started = run.with_item(
        changed=run.items[1].after(stage=Stage.BUILDING, note="begun")
    )
    write_run(run=started, state=state)
    assert read_run(state=state) == started


# %% choosing


def test_items_expected_to_change_one_file_are_not_chosen_together(run):
    """
    The second item changing a file waits, and the next one takes its place.
    """
    first, second, third = run.items
    for item in (first, second):
        run = run.with_item(changed=replace(item, touched_paths=("shared.py",)))
    chosen = run.beside_each_other(count=3)
    assert [item.identifier for item in chosen] == [first.identifier, third.identifier]


def test_only_waiting_items_are_chosen(run):
    """
    An item somebody started is not started again.
    """
    first, second, third = run.items
    run = run.with_item(changed=first.after(stage=Stage.BUILDING))
    assert run.beside_each_other(count=3) == [second, third]


# %% judging


def test_an_unfit_item_is_set_aside_once_its_fixing_rounds_are_used_up(run):
    """
    The verdict after the last fixing round ends the item.
    """
    item = run.items[0]
    stages = []
    for _ in range(FIXING_ROUND_LIMIT + 1):
        item = item.after(stage=Stage.BUILT).judged(fit=False, note="wrong")
        stages.append(item.stage)
    assert stages == [Stage.UNFIT] * FIXING_ROUND_LIMIT + [Stage.SET_ASIDE]


def test_an_item_that_was_not_tested_is_not_judged(run):
    """
    A verdict needs an item whose own tests passed.
    """
    with pytest.raises(WrongStageError):
        run.items[0].judged(fit=True, note="")


# %% merging


@pytest.fixture
def git(tmp_path) -> GitCommandRunner:
    """
    :return: Git in a repository whose main branch holds one file and whose integration
        branch is checked out.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet", "--initial-branch=main")
    git.run("config", "user.name", "A Person")
    git.run("config", "user.email", "person@example.com")
    commit_file(git=git, name="start")
    git.run("branch", "integration")
    return git


def commit_file(*, git: GitCommandRunner, name: str) -> str:
    """
    Commit a new file of three lines.

    :return: The commit.
    """
    (git.working_directory / name).write_bytes(b"one\ntwo\nthree\n")
    git.run("add", name)
    git.run("commit", "--quiet", "--message", f"Add {name}")
    return git.commit_at(reference="HEAD")


def fit_item_adding(*, run: PlanRun, git: GitCommandRunner, name: str) -> RunItem:
    """
    :return: The run's first item, judged fit on a branch of its own that adds a file,
        with the integration branch checked out again.
    """
    git.run("checkout", "--quiet", "-b", "item", "main")
    commit = commit_file(git=git, name=name)
    git.run("checkout", "--quiet", "integration")
    return run.items[0].after(stage=Stage.FIT, commit=commit)


def test_an_item_whose_tests_pass_on_the_merged_tree_is_kept(run, git):
    """
    The item arrives as one merge commit, even where git could move the branch along.
    """
    item = fit_item_adding(run=run, git=git, name="sound")
    merged = RunCheckout(run=run, git=git).merge(item=item)
    assert merged.stage is Stage.MERGED
    assert git.parents_of(commit="integration") == (
        git.commit_at(reference="main"),
        item.steps[-1].commit,
    )


def test_the_merge_commit_says_the_work_was_assisted(run, git):
    """
    The repository's rules ask commits made with an assistant to say so.
    """
    item = fit_item_adding(run=run, git=git, name="sound")
    RunCheckout(run=run, git=git).merge(item=item)
    body = git.run("log", "-1", "--format=%b", "integration")
    assert ASSISTANCE_LINE in body.splitlines()


def test_an_item_whose_tests_fail_on_the_merged_tree_is_taken_out(run, git):
    """
    The integration branch is back where it was before the item.
    """
    item = fit_item_adding(run=run, git=git, name="broken")
    merged = RunCheckout(run=run, git=git).merge(item=item)
    assert merged.stage is Stage.TESTS_FAILED
    assert git.commit_at(reference="integration") == git.commit_at(reference="main")


def test_an_item_not_judged_fit_is_not_merged(run, git):
    """
    Nothing reaches the integration branch without a verdict.
    """
    with pytest.raises(WrongStageError):
        RunCheckout(run=run, git=git).merge(item=run.items[0])


# %% measuring


def test_lines_a_tool_generated_are_not_counted(run, git):
    """
    Only lines somebody has to review are counted.
    """
    git.run("checkout", "--quiet", "-b", "item", "main")
    for name in ("by_hand", "AGENTS.md"):
        commit_file(git=git, name=name)
    measured = RunCheckout(run=run, git=git).with_measured_change(item=run.items[0])
    assert set(measured.touched_paths) == {"by_hand", "AGENTS.md"}
    assert measured.changed_lines == 3
