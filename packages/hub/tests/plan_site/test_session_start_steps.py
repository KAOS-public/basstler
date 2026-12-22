"""
Tests for :mod:`basstler.plan_site.session_start_steps`: a session start moving the local
site's service onto the release it runs.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

import pytest

import basstler.playbook.session_start
from basstler.environment import PythonVariable, UserDirectoryVariable
from basstler.git.commands import GitCommandRunner
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.github.release_version import ReleaseVersion
from basstler.github.repository import Repository
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.package_map import Distribution
from basstler.plan_site import local_commands, session_start_steps
from basstler.plan_site.build_start import SiteAccess
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.contribution import HubContribution
from basstler.plan_site.local_commands import Desktop, LocalSiteCommand, ServeSettings
from basstler.plan_site.local_server import LocalSiteServer
from basstler.plan_site.session_start_steps import (
    LocalServiceUpdate,
    MergeWorkflowCleanup,
    SiteAccessCheck,
    SiteWorkflowUpdate,
)
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.user_service import SystemctlWord, UserService
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import (
    Deadline,
    SessionStart,
    SessionStartPhase,
    StepReport,
    SummaryRow,
)
from basstler.program_call import ProgramCall
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.environment import ServiceControllerStubVariable
from basstler_testing.constants.paths import PlaybookSnippet
from basstler_testing.constants.stack import RemoteName
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.installed_release import write_installed_release

from .site_answering_client import SiteAnsweringClient

SESSION_RELEASE = ReleaseVersion(4, 8, 0)
"""
The release the session runs.
"""

OLDER_RELEASE = ReleaseVersion(4, 7, 0)
"""
The release the installed service serves.
"""


@pytest.fixture
def service_kind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> type[UserService]:
    """
    :return: The kind of service of this computer, none of which is installed for a user
        whose directories are the test's own, in a session of :data:`SESSION_RELEASE`.
    """
    installed = tmp_path / "installed"
    write_installed_release(installed, Distribution.HUB, SESSION_RELEASE)
    monkeypatch.syspath_prepend(installed)
    monkeypatch.setenv(
        PythonVariable.IMPORT_PATH,
        os.pathsep.join(
            (str(installed), os.environ.get(PythonVariable.IMPORT_PATH, ""))
        ),
    )
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, str(tmp_path / "config")
    )
    return Desktop.of_this_computer().service_kind


def write_service(kind: type[UserService], release: ReleaseVersion) -> None:
    """
    Install the service as far as its files go, without starting anything.

    :param kind: The kind of service.
    :param release: The release it serves.
    """
    kind.for_current_user(ServeSettings().service_command(), release).write_definition()


def printing(text: str, exit_code: int) -> ProgramCall:
    """
    :param text: What the command writes, to standard error where it fails.
    :param exit_code: What it exits with.
    :return: A command standing in for the one that moves the service.
    """
    stream = "stderr" if exit_code else "stdout"
    return ProgramCall(
        sys.executable,
        (
            "-c",
            f"import sys; print({text!r}, file=sys.{stream}); sys.exit({exit_code})",
        ),
    )


# %% the row


def test_says_when_the_local_sites_service_moved_onto_this_release(
    service_kind: type[UserService], tmp_path: Path
):
    """
    A service moved onto this release is said as the move says it.
    """
    write_service(service_kind, OLDER_RELEASE)
    moved = "moved the local site's service from 4.7.0 to 4.8.0"

    report = LocalServiceUpdate(printing(moved, 0)).run(tmp_path)

    assert report == StepReport(moved)


def test_says_how_to_move_the_local_sites_service_by_hand_when_it_fails(
    service_kind: type[UserService], tmp_path: Path
):
    """
    A move systemd refused names the error and the command that retries it.
    """
    write_service(service_kind, OLDER_RELEASE)
    failure = "systemd refused the restart"

    report = LocalServiceUpdate(printing(failure, 1)).run(tmp_path)

    assert report == StepReport(
        f"could not move the local site's service onto this release ({failure}) - run: "
        f'"${{BASSTLER_PYTHON}}" -m {local_commands.__name__} '
        f"{LocalSiteCommand.UPDATE_SERVICE}"
    )


def test_says_nothing_where_no_service_is_installed(
    service_kind: type[UserService], tmp_path: Path
):
    """
    Following the release never installs a service nobody asked for.
    """
    assert LocalServiceUpdate(printing("moved", 0)).run(tmp_path) is None


def test_says_nothing_of_a_service_already_on_this_release(
    service_kind: type[UserService], tmp_path: Path
):
    """
    A current service is left running.
    """
    write_service(service_kind, SESSION_RELEASE)

    assert LocalServiceUpdate(printing("moved", 0)).run(tmp_path) is None


def test_says_nothing_where_another_session_finished_the_move_meanwhile(
    service_kind: type[UserService], tmp_path: Path
):
    """
    The command then finds nothing to move, and prints nothing.
    """
    write_service(service_kind, OLDER_RELEASE)

    assert LocalServiceUpdate(printing("", 0)).run(tmp_path) is None


# %% a move held on its way


@dataclass(frozen=True)
class HeldMove:
    """
    A session start's move of the service, held at one call of the service's controller.
    """

    session_start: subprocess.Popen[str]
    """
    The runner of the session-start steps, in a process group of its own.
    """

    controller_log: Path
    """
    The calls the service's controller was given.
    """

    let_go: Path
    """
    The file whose existence lets the move go on.
    """

    @classmethod
    def begin(
        cls, project_root: Path, controller_log: Path, let_go: Path, held_call: str
    ) -> HeldMove:
        """
        Start a session that only moves the service, and wait until its move is held.

        :param project_root: The project the session works in.
        :param controller_log: The calls the service's controller is given.
        :param let_go: The file whose existence lets the move go on.
        :param held_call: The word of the call the move is held at.
        :return: The held move.
        """
        TextFile(project_root / ProjectLocation.PLAYBOOK).write(
            TextFile(
                PlaybookSnippet.LOCAL_SERVICE_UPDATE / ProjectLocation.PLAYBOOK
            ).read()
        )
        session_start = subprocess.Popen(
            (
                sys.executable,
                "-m",
                basstler.playbook.session_start.__name__,
                "--deadline-seconds",
                str(PATIENCE_SECONDS),
            ),
            stdout=subprocess.PIPE,
            encoding="utf-8",
            env={
                **os.environ,
                ClaudeCodeVariable.PROJECT_DIRECTORY: str(project_root),
                ServiceControllerStubVariable.HELD_CALL: held_call,
                ServiceControllerStubVariable.LET_GO: str(let_go),
            },
            start_new_session=True,
        )
        wait_until(
            lambda: (
                controller_log.exists() and held_call in calls_in(controller_log)[-1]
            )
        )
        return cls(session_start, controller_log, let_go)

    def finish(self) -> list[str]:
        """
        Let the move go on, and wait for its last call.

        :return: Every call the service's controller was given.
        """
        self.let_go.touch()
        wait_until(lambda: SystemctlWord.RESTART in calls_in(self.controller_log)[-1])
        return calls_in(self.controller_log)


PATIENCE_SECONDS = 120
"""
How long a test waits for what is certain to happen, so a slow computer fails none.
"""


def wait_until(condition: Callable[[], bool]) -> None:
    """
    :param condition: What to wait for, for at most :data:`PATIENCE_SECONDS`.
    """
    give_up = time.monotonic() + PATIENCE_SECONDS
    while not condition():
        assert time.monotonic() < give_up
        time.sleep(0.05)


def calls_in(controller_log: Path) -> list[str]:
    """
    :param controller_log: The calls the service's controller was given.
    :return: Each call's arguments, at least one line.
    """
    return TextFile(controller_log).read().splitlines() or [""]


def starting_calls(kind: type[UserService]) -> list[str]:
    """
    :param kind: The kind of service.
    :return: The calls that start the installed service once.
    """
    steps = kind.installed_for_current_user().starting_steps()
    return [" ".join(step.arguments) for step in steps]


@pytest.fixture
def let_go(tmp_path: Path) -> Iterator[Path]:
    """
    :return: The file that lets held calls go on, written once the test is over at the
        latest.
    """
    file = tmp_path / "let-go"
    yield file
    file.touch()


# %% a move the session start does not wait for


@dataclass(frozen=True)
class DeadlineOnceHeld(Deadline):
    """
    A deadline that passes when the service's controller is given its first call.
    """

    controller_log: Path
    """
    The calls the service's controller was given.
    """

    def wait_for(self, *answers: Future) -> None:
        """
        :meth:`Deadline.wait_for`, until the first call.
        """
        wait_until(self.controller_log.exists)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_move_that_outlasts_the_deadline_still_ends(
    service_kind: type[UserService],
    systemctl_log: Path,
    let_go: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The session goes on at the deadline, and the service is started all the same.
    """
    write_service(service_kind, OLDER_RELEASE)
    monkeypatch.setenv(ServiceControllerStubVariable.HELD_CALL, SystemctlWord.USER)
    monkeypatch.setenv(ServiceControllerStubVariable.LET_GO, str(let_go))

    with ThreadPoolExecutor() as executor:
        answer = LocalServiceUpdate().answer_by(
            DeadlineOnceHeld(0.0, systemctl_log), executor, tmp_path
        )
        answered_by_the_deadline = answer.done()
        let_go.touch()

    assert not answered_by_the_deadline
    assert answer.exception() is None
    assert service_kind.installed_for_current_user().release == SESSION_RELEASE
    assert calls_in(systemctl_log) == starting_calls(service_kind)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_move_survives_the_session_start_that_began_it(
    service_kind: type[UserService], systemctl_log: Path, let_go: Path, tmp_path: Path
):
    """
    A session start killed with every process of its group leaves no service stopped.
    """
    write_service(service_kind, OLDER_RELEASE)
    move = HeldMove.begin(
        tmp_path, systemctl_log, let_go, held_call=SystemctlWord.DAEMON_RELOAD
    )

    os.killpg(move.session_start.pid, signal.SIGKILL)

    assert move.session_start.wait() == -signal.SIGKILL
    assert move.finish() == starting_calls(service_kind)
    assert service_kind.installed_for_current_user().release == SESSION_RELEASE


# %% a session that starts while another one moves the service


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.parametrize(
    "later_session_release",
    [ReleaseVersion(4, 7, 5), SESSION_RELEASE],
    ids=["older-release", "same-release"],
)
def test_a_session_starting_during_a_move_leaves_the_service_to_it(
    service_kind: type[UserService],
    systemctl_log: Path,
    let_go: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    later_session_release: ReleaseVersion,
):
    """
    A second move would restart the service twice, or end on the older release.
    """
    write_service(service_kind, OLDER_RELEASE)
    move = HeldMove.begin(
        tmp_path, systemctl_log, let_go, held_call=SystemctlWord.DAEMON_RELOAD
    )
    monkeypatch.setattr(
        ReleaseVersion, "installed", lambda distribution: later_session_release
    )

    report = LocalServiceUpdate(printing("moved again", 0)).run(tmp_path)

    assert report is None
    assert move.finish() == starting_calls(service_kind)
    assert service_kind.installed_for_current_user().release == SESSION_RELEASE


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_session_starting_while_the_old_server_stops_does_not_find_its_port_taken(
    service_kind: type[UserService],
    systemctl_log: Path,
    let_go: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The server on the port is the user's own site, which the first move is replacing.
    """
    with socket.socket() as old_server:
        old_server.bind((LocalSiteServer.loopback_address, 0))
        service_kind.for_current_user(
            ServeSettings(port=old_server.getsockname()[1]).service_command(),
            OLDER_RELEASE,
        ).write_definition()
        move = HeldMove.begin(
            tmp_path, systemctl_log, let_go, held_call=SystemctlWord.RESTART
        )
        old_server.listen()
        # The controller no longer calls the stopping service active.
        monkeypatch.setenv(ServiceControllerStubVariable.EXIT_CODE, "3")

        report = LocalServiceUpdate().run(tmp_path)

    assert report is None
    assert move.finish() == starting_calls(service_kind)


# %% the access to the repository the site is built in


SITE = SiteRepository(Repository("an-owner", "a-site"))
"""
The site repository the notes of :func:`site_recording_clone` record.
"""


@pytest.fixture
def site_recording_clone(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """
    :return: A clone whose session start fetched notes listing a plan site.
    """
    project_root = fork_checkout.project_root
    monkeypatch.setenv(ClaudeCodeVariable.PROJECT_DIRECTORY, str(project_root))
    git = GitCommandRunner(project_root)
    notes = RemoteBranch(
        Remote(git, RemoteName.ORIGIN), PersonalNotesSetting.BRANCH.default
    ).write(
        {
            SiteProjectLocation.PLAN_HUB.as_posix(): (
                f"registry: {SITE.repository.owner}/notes\nsite_url: {SITE.site_url}"
            )
        },
        "List the plan site",
    )
    git.run("update-ref", FetchedBranchReference.PERSONAL_NOTES.value, notes)
    return project_root


@pytest.mark.parametrize("in_cloud_session", [True, False], ids=["cloud", "local"])
def test_a_session_that_cannot_read_the_site_repository_is_told_how_to(
    site_recording_clone: Path, monkeypatch: pytest.MonkeyPatch, in_cloud_session: bool
):
    """
    Each line of the instruction stands on a line of its own.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, str(in_cloud_session).lower())
    client = SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)

    report = SiteAccessCheck(client).run(site_recording_clone)

    missing = SiteAccess(SITE).missing_access(client, in_cloud_session)
    assert "\n".join((report.line, *report.details)) == missing


def test_a_session_that_can_read_the_site_repository_is_told_nothing(
    site_recording_clone: Path,
):
    assert SiteAccessCheck(SiteAnsweringClient()).run(site_recording_clone) is None


def test_nothing_is_asked_of_a_remote_where_the_notes_list_no_plan_site(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    Most repositories have no plan site, and wait for none.
    """
    monkeypatch.setattr(
        session_start_steps, "recorded_site", lambda: pytest.fail("a remote was asked")
    )
    for step in (
        SiteAccessCheck(SiteAnsweringClient(refusal=HTTPStatus.FORBIDDEN)),
        SiteWorkflowUpdate(),
        MergeWorkflowCleanup(),
    ):
        assert step.run(fork_checkout.project_root) is None


def test_a_site_workflow_not_read_in_time_is_said_with_how_to_check_it_by_hand(
    tmp_path: Path,
):
    """
    The deadline has passed before the step could begin.
    """
    (row,) = SessionStart(Playbook((SiteWorkflowUpdate(),))).run(tmp_path, 0.0)

    assert row == SummaryRow.from_lateness(
        SiteWorkflowUpdate.summary_label, 0.0, SiteWorkflowUpdate.retry_command
    )
    assert row.line.endswith(SiteWorkflowUpdate.retry_command)


# %% the default playbook


def test_the_steps_about_the_site_repository_are_in_the_default_playbook():
    """
    Every session start without a playbook of its own checks the access and keeps
    the workflows current.
    """
    for step in (SiteAccessCheck(), SiteWorkflowUpdate(), MergeWorkflowCleanup()):
        assert step in HubContribution.playbook_components
    assert SiteAccessCheck.phase is SessionStartPhase.CHECK


def test_the_move_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own keeps the service current.
    """
    assert HubContribution in PackageContribution.installed_package_contributions()
    assert LocalServiceUpdate() in HubContribution.playbook_components
