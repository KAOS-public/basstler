"""
Setup checks a stand-in playbook declares to see how the checks are run.
"""

from __future__ import annotations

from dataclasses import dataclass
from time import sleep

from basstler.class_property import classproperty
from basstler.setup.checks import SetupCheck
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
)
from basstler.text_file import TextFile

from basstler_testing.session_start_steps import SlowUpdate


@dataclass(frozen=True, kw_only=True)
class HangingCheck(SetupCheck):
    """
    A check of what does not answer in time.
    """

    seconds: float = 3600.0
    """
    How long it takes to answer.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PLUGIN_UPDATES

    def result(self, *, clone: InspectedClone) -> CheckResult:
        sleep(self.seconds)
        return CheckResult(status=CheckStatus.OK, detail="answered after all")


@dataclass(frozen=True, kw_only=True)
class AnnouncedHangingCheck(HangingCheck):
    """
    A check that hangs, and shows from outside its process that it does.
    """

    announcement_file: str = "hanging-check.txt"
    """
    The file it writes before it hangs, relative to the clone's root.
    """

    seconds_before_announcement: float = 1.0
    """
    How long it waits before it writes the file, by when the main thread has started
    every check: Python notices a Ctrl-C late that arrives while it starts a thread.
    """

    def result(self, *, clone: InspectedClone) -> CheckResult:
        """
        :meth:`HangingCheck.result`, after writing :attr:`announcement_file`.
        """
        sleep(self.seconds_before_announcement)
        TextFile(path=clone.project_root / self.announcement_file).write(text="")
        return super().result(clone=clone)


@dataclass(frozen=True, kw_only=True)
class RepositoriesCheck(SetupCheck):
    """
    A check that also looks at two other repositories.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PLAN_SITE

    def result(self, *, clone: InspectedClone) -> CheckResult:
        return CheckResult(
            status=CheckStatus.OK,
            detail="passed",
            other_repositories=tuple(
                CheckResult(status=CheckStatus.INFORMATIONAL, detail=detail)
                for detail in ("one", "another")
            ),
        )


@dataclass(frozen=True, kw_only=True)
class WrittenUpdateCheck(SetupCheck):
    """
    A check that the file of :class:`SlowUpdate` is written.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.UPSTREAM_REVIEWS_ACTION

    def result(self, *, clone: InspectedClone) -> CheckResult:
        is_written = (clone.project_root / SlowUpdate.written_file).is_file()
        return CheckResult(
            status=CheckStatus.OK if is_written else CheckStatus.NEEDS_SETUP,
            detail="the update",
        )
