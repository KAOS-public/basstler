"""
Tests for :mod:`basstler.setup.inspection`: the checks answered in this process put
together with those check-setup.sh answers.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

from basstler.class_property import classproperty
from basstler.playbook.session_start import NOT_CHECKED_PREFIX
from basstler.plugin_root import PluginRoot
from basstler.setup.checks import SetupCheck
from basstler.setup.inspection import SetupFinding, SetupInspection
from basstler.setup.locations import SetupPluginLocation
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    RepositoryCheck,
    SetupCheckName,
    SetupCheckScript,
)

from basstler_testing.constants.paths import DatasetLocation

# %% checks and a script to inspect with

SCRIPTED_RESULT = CheckResult(status=CheckStatus.NEEDS_SETUP, detail="the update")
"""
What the stand-in script reports for every check it is asked about.
"""


@dataclass(frozen=True, kw_only=True)
class PassingCheck(SetupCheck):
    """
    A check that passes.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.CLAUDE_LOCAL_MD

    def result(self, *, clone: InspectedClone) -> CheckResult | None:
        return CheckResult(status=CheckStatus.OK, detail="passed")


@dataclass(frozen=True, kw_only=True)
class RepositoriesCheck(SetupCheck):
    """
    A check that also looks at two other repositories.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PLAN_SITE

    def result(self, *, clone: InspectedClone) -> CheckResult | None:
        return CheckResult(
            status=CheckStatus.OK,
            detail="passed",
            other_repositories=tuple(
                CheckResult(status=CheckStatus.INFORMATIONAL, detail=detail)
                for detail in ("one", "another")
            ),
        )


@dataclass(frozen=True, kw_only=True)
class RaisingCheck(SetupCheck):
    """
    A check that cannot read what it checks.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.TOOLING_FILES

    def result(self, *, clone: InspectedClone) -> CheckResult | None:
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
class DeferringCheck(SetupCheck):
    """
    A check only the script can answer this time.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PACKAGE_DEPENDENCIES

    def result(self, *, clone: InspectedClone) -> CheckResult | None:
        return None


def findings_of(
    *checks: SetupCheck, directory: Path, script: Path
) -> tuple[SetupFinding, ...]:
    """
    :param checks: The checks to answer in this process.
    :param directory: Where to put the plugin and the project.
    :param script: What stands in for the plugin's check-setup.sh.
    :return: What inspecting the clone finds.
    """
    plugin_root = PluginRoot(directory=directory / "plugin")
    installed_script = plugin_root.path_of(
        location=SetupPluginLocation.SETUP_CHECK_SCRIPT
    )
    installed_script.parent.mkdir(parents=True)
    shutil.copy(script, installed_script)
    return SetupInspection(
        checks=checks,
        script=SetupCheckScript(
            clone=InspectedClone(project_root=directory, plugin_root=plugin_root),
            environment=os.environ,
        ),
    ).findings()


# %% every check has one finding


def test_every_check_is_found_once_in_its_declared_order(tmp_path: Path):
    """
    The script answers exactly what this process does not, and where a check leaves its
    answer to it.
    """
    findings = findings_of(
        PassingCheck(),
        DeferringCheck(),
        directory=tmp_path,
        script=DatasetLocation.SETUP_CHECK_READING_THE_UPDATE_STUB,
    )

    assert findings == tuple(
        SetupFinding(
            subject=name,
            result=(
                CheckResult(status=CheckStatus.OK, detail="passed")
                if name is PassingCheck.check_name
                else SCRIPTED_RESULT
            ),
        )
        for name in SetupCheckName
    )


def test_a_script_with_nothing_left_to_answer_is_not_run(tmp_path: Path):
    """
    Asked about no check, it would report on every one.
    """
    checks = tuple(
        type(name.title(), (PassingCheck,), {"check_name": name})()
        for name in SetupCheckName
    )

    findings = findings_of(
        *checks, directory=tmp_path, script=DatasetLocation.SETUP_CHECK_FAILING_STUB
    )

    assert [finding.subject for finding in findings] == list(SetupCheckName)


def test_what_a_check_found_of_other_repositories_follows_its_own_finding(
    tmp_path: Path,
):
    """
    Each in a row of its own.
    """
    plan_site, *others = [
        finding
        for finding in findings_of(
            RepositoriesCheck(),
            directory=tmp_path,
            script=DatasetLocation.SETUP_CHECK_READING_THE_UPDATE_STUB,
        )
        if finding.subject in {SetupCheckName.PLAN_SITE, *RepositoryCheck}
    ]

    assert plan_site.result == RepositoriesCheck().result(clone=None)
    assert [(other.subject, other.result) for other in others] == [
        (RepositoryCheck.PLAN_SITE_REPOSITORY, result)
        for result in plan_site.result.other_repositories
    ]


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
    raised, *others = findings_of(
        check,
        directory=tmp_path,
        script=DatasetLocation.SETUP_CHECK_READING_THE_UPDATE_STUB,
    )

    assert raised == SetupFinding(
        subject=check.check_name,
        result=CheckResult(
            status=status, detail=f"{NOT_CHECKED_PREFIX}nothing to read"
        ),
    )
    assert [finding.result for finding in others] == (
        [SCRIPTED_RESULT] * (len(SetupCheckName) - 1)
    )


def test_a_script_that_fails_leaves_what_this_process_found(tmp_path: Path):
    """
    One finding says why the script's checks were not answered.
    """
    found, failure = findings_of(
        PassingCheck(),
        directory=tmp_path,
        script=DatasetLocation.SETUP_CHECK_FAILING_STUB,
    )

    assert found.subject is PassingCheck.check_name
    assert (failure.subject, failure.result.status) == (
        SetupPluginLocation.SETUP_CHECK_SCRIPT.name,
        CheckStatus.UNVERIFIED,
    )
    assert "the plugin is broken" in failure.result.detail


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
