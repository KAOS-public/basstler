"""
Tests for :mod:`basstler.setup.inspection`: running a clone's setup checks side by side.
"""

from __future__ import annotations

import dataclasses
import os
import shutil
from concurrent.futures import Future, wait
from dataclasses import dataclass
from pathlib import Path

import pytest

import basstler.setup.inspection
from basstler.class_property import classproperty
from basstler.exit_codes import SetupCheckExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import ClaudeCodeVariable
from basstler.playbook.session_start import NOT_CHECKED_PREFIX, SummaryRow
from basstler.plugin_root import PluginRoot
from basstler.setup.checks import SetupCheck
from basstler.setup.inspection import (
    SetupFinding,
    SetupInspection,
    check,
    print_report,
)
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    RepositoryCheck,
    SetupCheckName,
)

from basstler_testing.constants.paths import PlaybookSnippet
from basstler_testing.setup_checks import HangingCheck, RepositoriesCheck

# %% checks to inspect with


@dataclass(frozen=True, kw_only=True)
class PassingCheck(SetupCheck):
    """
    A check that passes.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.CLAUDE_LOCAL_MD

    def result(self, *, clone: InspectedClone) -> CheckResult:
        return CheckResult(status=CheckStatus.OK, detail="passed")


@dataclass(frozen=True, kw_only=True)
class RaisingCheck(SetupCheck):
    """
    A check that cannot read what it checks.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.TOOLING_FILES

    def result(self, *, clone: InspectedClone) -> CheckResult:
        raise LookupError("nothing\nto read")


@dataclass(frozen=True, kw_only=True)
class RaisingOptionalCheck(RaisingCheck):
    """
    :class:`RaisingCheck`, of something no clone needs.
    """

    @classproperty
    def status_when_unreadable(cls) -> CheckStatus:
        return CheckStatus.INFORMATIONAL


@dataclass(frozen=True, kw_only=True)
class MarkingCheck(PassingCheck):
    """
    A check that leaves a file where it ran.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.GIT_IDENTITY

    def result(self, *, clone: InspectedClone) -> CheckResult:
        (clone.project_root / self.check_name).touch()
        return super().result(clone=clone)


def inspection_with(
    *checks: SetupCheck,
    directory: Path,
    time_limit_seconds: float | None = SetupInspection.time_limit_seconds,
) -> SetupInspection:
    """
    :param checks: The checks the playbook holds, which are the ones requested.
    :param directory: The clone's root.
    :param time_limit_seconds: How long the checks are waited for.
    :return: The inspection running them.
    """
    return SetupInspection(
        checks=checks,
        clone=InspectedClone(
            project_root=directory, plugin_root=PluginRoot(directory=directory)
        ),
        requested_checks=frozenset(check.check_name for check in checks),
        time_limit_seconds=time_limit_seconds,
    )


# %% every requested check has one finding


def test_the_requested_checks_are_found_once_in_their_declared_order(tmp_path: Path):
    """
    The playbook may hold them in another.
    """
    checks = tuple(
        type(name.title(), (PassingCheck,), {"check_name": name})()
        for name in SetupCheckName
    )

    findings = inspection_with(*reversed(checks), directory=tmp_path).findings()

    assert findings == tuple(
        SetupFinding(subject=name, result=PassingCheck().result(clone=None))
        for name in SetupCheckName
    )


def test_a_check_that_is_not_requested_is_not_run(tmp_path: Path):
    """
    It would use up the time of those that are.
    """
    inspection = dataclasses.replace(
        inspection_with(PassingCheck(), MarkingCheck(), directory=tmp_path),
        requested_checks=frozenset({PassingCheck.check_name}),
    )

    assert inspection.findings() == (
        SetupFinding(
            subject=PassingCheck.check_name,
            result=PassingCheck().result(clone=None),
        ),
    )
    assert not (inspection.clone.project_root / MarkingCheck.check_name).exists()


def test_a_requested_check_the_playbook_leaves_out_is_not_said_to_pass(tmp_path: Path):
    """
    The project decided against it, so it is context rather than something to set up.
    """
    inspection = dataclasses.replace(
        inspection_with(directory=tmp_path),
        requested_checks=frozenset({SetupCheckName.PLAN_SITE}),
    )

    (left_out,) = inspection.findings()

    assert left_out.subject is SetupCheckName.PLAN_SITE
    assert left_out.result.status is CheckStatus.INFORMATIONAL
    assert left_out.result.detail.startswith(NOT_CHECKED_PREFIX)


def test_what_a_check_found_of_other_repositories_follows_its_own_finding(
    tmp_path: Path,
):
    """
    Each in a row of its own.
    """
    plan_site, *others, _ = inspection_with(
        PassingCheck(), RepositoriesCheck(), directory=tmp_path
    ).findings()

    assert plan_site.result == RepositoriesCheck().result(clone=None)
    assert [(other.subject, other.result) for other in others] == [
        (RepositoryCheck.PLAN_SITE_REPOSITORY, result)
        for result in plan_site.result.other_repositories
    ]


@pytest.mark.parametrize(
    ("requested_check", "repository_rows"),
    [(RepositoriesCheck.check_name, 2), (SetupCheckName.NOTES_FILE, 0)],
)
def test_other_repositories_have_rows_only_with_the_check_that_found_them(
    requested_check: SetupCheckName,
    repository_rows: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    None of them is this clone's to set up, so none fails the run.
    """
    shutil.copytree(
        PlaybookSnippet.SETUP_CHECK_OTHER_REPOSITORIES, tmp_path, dirs_exist_ok=True
    )
    GitCommandRunner(working_directory=tmp_path).run(
        GitSubcommand.INITIALIZE, GitOption.QUIET
    )
    monkeypatch.setenv(ClaudeCodeVariable.PROJECT_DIRECTORY, str(tmp_path))

    exit_code = print_report(
        requested_checks=frozenset({requested_check}),
        requires_upstream=False,
        time_limit_seconds=SetupInspection.time_limit_seconds,
    )

    subjects = [row.split("\t")[0] for row in capsys.readouterr().out.splitlines()]
    assert subjects == [
        requested_check,
        *[RepositoryCheck.PLAN_SITE_REPOSITORY] * repository_rows,
    ]
    assert exit_code is SetupCheckExitCode.SUCCESS


# %% what cannot be read


@pytest.mark.parametrize(
    ("check", "status"),
    [
        (RaisingCheck(), CheckStatus.UNVERIFIED),
        (RaisingOptionalCheck(), CheckStatus.INFORMATIONAL),
    ],
    ids=["needed", "optional"],
)
def test_a_check_that_raises_costs_its_own_finding_only(
    check: SetupCheck, status: CheckStatus, tmp_path: Path
):
    """
    Its finding says why, on one line; every other check is still answered.
    """
    raised, other = inspection_with(
        check, PassingCheck(), directory=tmp_path
    ).findings()

    assert raised == SetupFinding(
        subject=check.check_name,
        result=CheckResult(
            status=status, detail=f"{NOT_CHECKED_PREFIX}nothing to read"
        ),
    )
    assert other.result == PassingCheck().result(clone=None)


def test_a_check_that_hangs_costs_its_own_finding_only(tmp_path: Path):
    """
    Its finding says how long it was waited for; every other check is still answered.
    """
    time_limit_seconds = 0.5

    hanging, other = inspection_with(
        HangingCheck(seconds=2.0),
        PassingCheck(),
        directory=tmp_path,
        time_limit_seconds=time_limit_seconds,
    ).findings()

    late = SummaryRow.from_lateness(
        summary_label=HangingCheck.check_name, deadline_seconds=time_limit_seconds
    )
    assert hanging == SetupFinding(
        subject=HangingCheck.check_name,
        result=CheckResult(status=CheckStatus.UNVERIFIED, detail=late.line),
    )
    assert other.result == PassingCheck().result(clone=None)


def test_a_check_is_waited_for_until_it_answers_unless_there_is_a_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Whoever runs setup themselves has every check answered, however slow the network.
    """
    timeouts: list[float | None] = []

    def wait_and_note(answers: list[Future], timeout: float | None) -> object:
        """
        :param answers: The answers waited for.
        :param timeout: How long they are waited for, which is noted.
        :return: Which are done.
        """
        timeouts.append(timeout)
        return wait(answers, timeout=timeout)

    monkeypatch.setattr(basstler.setup.inspection, wait.__name__, wait_and_note)

    (slow,) = inspection_with(HangingCheck(seconds=0.2), directory=tmp_path).findings()

    assert slow.result == HangingCheck(seconds=0).result(clone=None)
    assert timeouts == [None]


def test_the_command_has_no_time_limit_unless_it_is_given_one(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A session's own check of the setup has one; somebody running the command waits.
    """
    reports: list[dict[str, object]] = []
    monkeypatch.setattr(
        basstler.setup.inspection,
        print_report.__name__,
        lambda **options: reports.append(options) or SetupCheckExitCode.SUCCESS,
    )
    monkeypatch.setattr(os, "_exit", lambda status: None)

    check()

    (options,) = reports
    assert options["time_limit_seconds"] is None


# %% how a finding is listed


@pytest.mark.parametrize(
    ("status", "listed"),
    [
        (CheckStatus.NEEDS_SETUP, "plan_site: why"),
        (CheckStatus.UNVERIFIED, "plan_site (unverified): why"),
        (CheckStatus.MISMATCHED, "plan_site (mismatched): why"),
    ],
)
def test_a_finding_is_listed_with_a_status_other_than_needing_setup(
    status: CheckStatus, listed: str
):
    """
    That a listed check needs setup goes without saying.
    """
    finding = SetupFinding(
        subject=SetupCheckName.PLAN_SITE,
        result=CheckResult(status=status, detail="why"),
    )

    assert finding.summary_line == listed
