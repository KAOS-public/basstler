"""
Tests for what a change does to the debt.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basstler.code_rules.command_line import CodeRulesExitCode, report_debt
from basstler.code_rules.debt.baseline import BaselineFile, CountedPlace
from basstler.code_rules.debt.comparison import CommitScan, DebtComparison
from basstler.code_rules.debt.history import DebtHistory
from basstler.code_rules.debt.page import DebtHistoryPage
from basstler.code_rules.debt.record import DebtRecordFile
from basstler.code_rules.debt.report import TouchedDefinitions
from basstler.code_rules.debt.scan import PlacedViolation, RuleChecks
from basstler.git.commands import GitCommandRunner

from basstler_testing.constants.paths import DebtExample, DebtExampleSide

# %% a repository holding an example


@pytest.fixture
def git(tmp_path: Path) -> GitCommandRunner:
    """
    An empty repository to commit in.
    """
    runner = GitCommandRunner(working_directory=tmp_path)
    runner.run("init", "--quiet")
    runner.run("config", "user.name", "Tester")
    runner.run("config", "user.email", "tester@example.com")
    return runner


@pytest.fixture(scope="module")
def checks(tmp_path_factory: pytest.TempPathFactory) -> RuleChecks:
    """
    The rules of the default playbook.
    """
    return RuleChecks.from_project(project_root=tmp_path_factory.mktemp("project"))


def commit_example(*, git: GitCommandRunner, example: Path) -> tuple[str, str]:
    """
    A ``.txt`` file, which linters of this repository leave alone, becomes a module.

    :return: The commits holding the example before and after its change.
    """
    commits = []
    for side in DebtExampleSide:
        for old in git.working_directory.glob("*.py"):
            old.unlink()
        shutil.copytree(example / side, git.working_directory, dirs_exist_ok=True)
        for text in git.working_directory.glob("*.txt"):
            text.rename(text.with_suffix(".py"))
        git.run("add", "--all")
        git.run("commit", "--quiet", "-m", side)
        commits.append(git.commit_at(reference="HEAD"))
    base, head = commits
    return base, head


def places(violations: tuple[PlacedViolation, ...]) -> list[tuple[str, str]]:
    """
    :return: The rule and the definition of each violation.
    """
    return [
        (violation.rule.rule_name, violation.qualified_name) for violation in violations
    ]


# %% matching


@pytest.mark.parametrize(
    ("example", "added", "removed", "left"),
    [
        (DebtExample.REFORMATTED, [], [], []),
        (DebtExample.MOVED, [], [], []),
        (
            DebtExample.RENAMED_AND_EDITED,
            [],
            [],
            [("getattr", "AttributeReader.read_attribute")],
        ),
        (DebtExample.RESTRUCTURED, [], [], [("try-except", "main")]),
        (DebtExample.ADDED, [("getattr", "Reader.read_twice")], [], []),
        (DebtExample.FIXED, [], [("getattr", "Reader.read")], []),
        (DebtExample.EDITED_AROUND, [], [], [("getattr", "Reader.read")]),
        (DebtExample.UNREADABLE, [], [], []),
    ],
    ids=lambda value: value.name if isinstance(value, Path) else None,
)
def test_a_change_is_charged_only_for_what_it_adds(
    git, checks, example, added, removed, left
):
    """
    Code moved, renamed or laid out differently adds nothing.
    """
    base, head = commit_example(git=git, example=example)

    comparison = DebtComparison.from_commits(
        git=git, base=base, head=head, checks=checks, worker_count=1
    )

    assert places(comparison.added) == added
    assert places(comparison.removed) == removed
    assert places(comparison.left_in_touched_definitions) == left


# %% the command


@pytest.mark.parametrize(
    ("example", "touched", "exit_code"),
    [
        (
            DebtExample.ADDED,
            TouchedDefinitions.ADVICE,
            CodeRulesExitCode.CHANGES_NEEDED,
        ),
        (
            DebtExample.EDITED_AROUND,
            TouchedDefinitions.ADVICE,
            CodeRulesExitCode.SUCCESS,
        ),
        (
            DebtExample.EDITED_AROUND,
            TouchedDefinitions.GATE,
            CodeRulesExitCode.CHANGES_NEEDED,
        ),
        (DebtExample.FIXED, TouchedDefinitions.GATE, CodeRulesExitCode.SUCCESS),
    ],
)
def test_the_command_fails_on_added_debt_and_on_left_debt_when_it_is_a_gate(
    git, monkeypatch, example, touched, exit_code
):
    """
    What is left in a modified definition fails only when asked to.
    """
    base, head = commit_example(git=git, example=example)
    monkeypatch.chdir(git.working_directory)

    assert report_debt(base, head, touched=touched) == exit_code


# %% the baseline file


def test_a_baseline_file_refuses_a_rise_and_asks_for_a_fall(git, checks):
    """
    The file of one commit judges the other: a rise fails, a fall must be written.
    """
    base, head = commit_example(git=git, example=DebtExample.ADDED)
    before, after = (
        BaselineFile.from_violations(
            violations=CommitScan(git=git, commit=commit, checks=checks).violations()
        )
        for commit in (base, head)
    )
    getattr_at_root = CountedPlace(rule_name="getattr", package=".")

    assert before.verdict_on(counted=after).raised == (getattr_at_root,)
    assert after.verdict_on(counted=before).to_lower == (getattr_at_root,)
    assert before.verdict_on(counted=before).passes


# %% the history


def test_the_history_adds_up_to_the_debt_of_the_newest_commit(git, checks, tmp_path):
    """
    The page's last count is the count of the whole newest commit, and the page names the
    rule; records already kept are not compared again.
    """
    _, head = commit_example(git=git, example=DebtExample.ADDED)
    record_file = DebtRecordFile(path=tmp_path / "records.jsonl")
    history = DebtHistory(git=git, checks=checks, worker_count=1)

    records = history.extend(record_file=record_file, branch=head)
    page = DebtHistoryPage(records=records)

    whole = CommitScan(git=git, commit=head, checks=checks).violations()
    assert sum(curve.count_now for curve in page.curves) == len(whole)
    assert [curve.rule_name for curve in page.curves] == ["getattr"]
    assert "getattr" in page.render()
    assert record_file.read() == records
    assert history.extend(record_file=record_file, branch=head) == records
