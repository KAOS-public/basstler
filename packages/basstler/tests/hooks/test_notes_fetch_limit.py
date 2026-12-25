"""
Tests for how long the hooks wait for a personal-notes remote, and what they say when it
stayed silent.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path
from time import monotonic

import pytest

from basstler.git.environment import GitVariable
from basstler.locations import PluginLocation, ProjectLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.shell_configuration import (
    PersonalNotesSetting,
    ShellConfigurationFunction,
)
from basstler.text_file import TextFile
from basstler_testing.constants.environment import (
    ConfigurationVariable,
    LingeringRemoteStubVariable,
    SearchPathVariable,
    SilentRemoteStubVariable,
)
from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.empty_web_server import empty_web_server
from basstler_testing.executable_stubs import ExecutableStubDirectory
from basstler_testing.hooks.session_start_summary import (
    SummaryLine,
    SummaryMessage,
    summary_message,
    summary_value,
)
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.silent_server import (
    SilentServer,
    silent_server,
    silent_server_counting_connections,
)
from basstler_testing.slow_remote import (
    SILENCE_PATIENCE,
    SlowTransport,
    SlowUploadPack,
)

LIMITED_FETCH_OUTCOME = (
    f"NETWORK_LIMIT_SECONDS=1 && {{ {ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH} "
    "&& echo fetched || echo missed; }"
)
"""
Fetches the notes, waiting a second for a silent remote, and prints whether that worked.
"""

SECONDS_WAITED = str(int(NETWORK_TIMEOUT.total_seconds()))
"""
How long a session start waits for a silent remote, as its summary gives it.
"""


@pytest.fixture
def published_notes(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A scratch repository, ready to run session-start.sh, whose notes branch takes
        the slow remote longer to send than :data:`LIMITED_FETCH_OUTCOME` waits.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
    )
    scratch_repository.write(relative_path="README.md", content="scratch\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "- a rule\n"}
    )
    scratch_repository.update_notes_branch_file(
        relative_path="incompressible.txt",
        content=random.Random(0).randbytes(500_000).hex(),
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def configure_notes_remote(repository: ScratchRepository, *, address: str) -> None:
    """
    :param repository: The clone whose personal notes are fetched.
    :param address: The remote they are fetched from.
    """
    repository.run_git("config", PersonalNotesSetting.REMOTE.git_config_key, address)


def ask_silent_origin_first(
    repository: ScratchRepository,
    *,
    server: SilentServer,
    notes_repository: str | None = None,
) -> None:
    """
    Make ``origin`` a silent web server, and let nothing but its pointer name where the
    notes are.

    :param repository: The clone a session starts in.
    :param server: The silent server.
    :param notes_repository: The repository an earlier session start read the pointer to
        name.
    """
    repository.run_git("config", "--unset", PersonalNotesSetting.REMOTE.git_config_key)
    repository.add_remote(name="origin", url=f"http://127.0.0.1:{server.port}/notes")
    if notes_repository is not None:
        record = Path(
            repository.configuration_value(
                variable_name=ConfigurationVariable.NOTES_REPOSITORY_RECORD
            )
        )
        record.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=record).write(text=f"{notes_repository}\n")


# %% a remote that never answers


def test_a_limited_fetch_gives_up_on_a_web_server_that_never_answers(
    published_notes: ScratchRepository,
):
    """
    The fetch ends as one that failed.
    """
    with silent_server() as port:
        configure_notes_remote(
            published_notes, address=f"http://127.0.0.1:{port}/notes"
        )

        outcome = published_notes.configuration_output(command=LIMITED_FETCH_OUTCOME)

    assert outcome == "missed\n"


def test_a_limited_fetch_gives_up_on_a_web_server_that_falls_silent(
    published_notes: ScratchRepository,
):
    """
    In the middle of the notes.
    """
    upload_pack = SlowUploadPack(
        repository=published_notes.notes_remote_path, bytes_before_silence=200_000
    )

    with SlowTransport.HTTP.serve(
        upload_pack=upload_pack, reader=published_notes.git
    ) as address:
        configure_notes_remote(published_notes, address=address)
        started = monotonic()
        outcome = published_notes.configuration_output(command=LIMITED_FETCH_OUTCOME)
        elapsed = monotonic() - started

    assert outcome == "missed\n"
    assert elapsed < SILENCE_PATIENCE.total_seconds()


@pytest.mark.parametrize(
    "personal_limit",
    [
        {GitVariable.HTTP_LOW_SPEED_LIMIT: "0"},
        {GitVariable.HTTP_LOW_SPEED_TIME: "600"},
    ],
)
def test_a_personal_limit_does_not_lengthen_the_wait(
    personal_limit: dict[GitVariable, str], published_notes: ScratchRepository
):
    """
    Neither one switched off nor a longer one.
    """
    with silent_server() as port:
        configure_notes_remote(
            published_notes, address=f"http://127.0.0.1:{port}/notes"
        )

        outcome = published_notes.configuration_output(
            command=LIMITED_FETCH_OUTCOME, **personal_limit
        )

    assert outcome == "missed\n"


def test_a_limit_switched_off_for_one_address_does_not_lengthen_the_wait(
    published_notes: ScratchRepository,
):
    """
    Git prefers a setting for one address to a general one.
    """
    with silent_server() as port:
        address = f"http://127.0.0.1:{port}/notes"
        configure_notes_remote(published_notes, address=address)
        published_notes.run_git("config", f"http.{address}.lowSpeedLimit", "0")

        outcome = published_notes.configuration_output(command=LIMITED_FETCH_OUTCOME)

    assert outcome == "missed\n"


def test_a_session_start_waits_for_a_silent_origin_once(
    published_notes: ScratchRepository,
):
    """
    Origin is asked for the pointer and for the notes, and is not waited for twice; the
    summary says the notes were not checked.
    """
    published_notes.run_git(
        "config", "--unset", PersonalNotesSetting.REMOTE.git_config_key
    )
    with silent_server_counting_connections() as server:
        published_notes.add_remote(
            name="origin", url=f"http://127.0.0.1:{server.port}/notes"
        )

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        connections = server.count_new_connections()

    assert result.returncode == 0, result.stderr
    assert connections == 1
    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NO_ANSWER, SECONDS_WAITED
    )


def test_a_session_start_waits_for_a_silent_notes_repository_once(
    published_notes: ScratchRepository,
):
    """
    The repository a setting names is not asked again why it did not serve the notes.
    """
    with silent_server_counting_connections() as server:
        configure_notes_remote(
            published_notes, address=f"http://127.0.0.1:{server.port}/notes"
        )

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        connections = server.count_new_connections()

    assert result.returncode == 0, result.stderr
    assert connections == 1
    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NO_ANSWER, SECONDS_WAITED
    )


@pytest.mark.parametrize(
    "reason",
    [
        "SSL connection timeout",
        "Proxy CONNECT aborted due to timeout",
        "Failed to connect to host.invalid port 443 after 300000 ms: Timeout was reached",
        "Failed to connect to host.invalid port 443: Connection timed out",
    ],
)
def test_a_session_start_does_not_ask_again_where_no_connection_came_about(
    reason: str,
    published_notes: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Git ends that wait at a limit of its own, which the summary gives.
    """
    published_notes.run_git(
        "config", "--unset", PersonalNotesSetting.REMOTE.git_config_key
    )
    published_notes.add_remote(name="origin", url="silent::https://host.invalid/notes")
    stub_bin.install(executable_name="git-remote-silent")
    calls = TextFile(path=tmp_path / "calls")
    started = monotonic()

    result = published_notes.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            SilentRemoteStubVariable.CALL_LOG: calls.path.as_posix(),
            SilentRemoteStubVariable.REASON: reason,
        },
    )
    most_seconds_waited = int(monotonic() - started) + 1

    assert calls.read() == f"{SECONDS_WAITED}\n"
    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) in [
        summary_message(SummaryMessage.NOTES_NO_ANSWER, str(seconds))
        for seconds in range(most_seconds_waited + 1)
    ]


def test_a_session_start_waits_for_each_of_two_silent_remotes_once(
    published_notes: ScratchRepository,
):
    """
    For origin, which is asked for the pointer and as the branch's upstream, and for the
    notes repository an earlier session start recorded.
    """
    with silent_server_counting_connections() as server:
        ask_silent_origin_first(
            published_notes,
            server=server,
            notes_repository=f"http://127.0.0.1:{server.port}/other",
        )
        published_notes.run_git("update-ref", "refs/remotes/origin/feature", "HEAD")
        published_notes.run_git(
            "branch", "--quiet", "--set-upstream-to", "origin/feature"
        )

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        connections = server.count_new_connections()

    assert result.returncode == 0, result.stderr
    assert connections == 2
    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NO_ANSWER, SECONDS_WAITED
    )
    assert summary_value(
        result.stdout, SummaryLine.NOTES_REPOSITORY
    ) == summary_message(
        SummaryMessage.NOTES_REPOSITORY_POINTER_NOT_CHECKED, SECONDS_WAITED
    )


def test_one_silent_repository_under_two_names_is_waited_for_once(
    published_notes: ScratchRepository,
):
    """
    By its address in a setting, and by the name of the remote the branch tracks.
    """
    with silent_server_counting_connections() as server:
        address = f"http://127.0.0.1:{server.port}/notes"
        published_notes.track_notes_on_fork()
        published_notes.run_git("remote", "set-url", "fork", address)
        configure_notes_remote(published_notes, address=address)

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        connections = server.count_new_connections()

    assert result.returncode == 0, result.stderr
    assert connections == 1


def test_a_session_start_says_origin_was_silent_where_a_fork_served_the_notes(
    published_notes: ScratchRepository,
):
    """
    Origin's notes could be newer, and its pointer was not read.
    """
    published_notes.track_notes_on_fork()
    with silent_server_counting_connections() as server:
        ask_silent_origin_first(published_notes, server=server)

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )

    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES).endswith(
        "on 'fork'"
    )
    assert summary_value(
        result.stdout, SummaryLine.NOTES_REPOSITORY
    ) == summary_message(
        SummaryMessage.NOTES_REPOSITORY_POINTER_NOT_CHECKED, SECONDS_WAITED
    )


def test_a_notes_repository_that_is_not_found_is_not_called_silent(
    published_notes: ScratchRepository,
):
    """
    Where origin was the silent one.
    """
    with (
        silent_server_counting_connections() as server,
        empty_web_server() as notes_repository,
    ):
        ask_silent_origin_first(
            published_notes, server=server, notes_repository=notes_repository
        )

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )

    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NOT_REACHED
    )
    assert summary_value(
        result.stdout, SummaryLine.NOTES_REPOSITORY
    ) == summary_message(
        SummaryMessage.NOTES_REPOSITORY_POINTER_NOT_CHECKED, SECONDS_WAITED
    )


def test_a_silent_fork_is_named_silent_where_origin_has_no_notes(
    published_notes: ScratchRepository,
):
    """
    The notes may be on the fork.
    """
    published_notes.publish_origin_notes_branch(files={"README.md": "none\n"})
    published_notes.run_git(
        *("push", "--quiet", "origin", "--delete", ScratchBranch.PERSONAL_NOTES)
    )
    published_notes.run_git(
        "config", "--unset", PersonalNotesSetting.REMOTE.git_config_key
    )
    published_notes.track_notes_on_fork()
    with silent_server() as port:
        published_notes.run_git(
            "remote", "set-url", "fork", f"http://127.0.0.1:{port}/notes"
        )

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )

    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NO_ANSWER, SECONDS_WAITED
    )


def test_a_session_start_names_the_notes_it_could_not_check_as_earlier_ones(
    published_notes: ScratchRepository,
):
    """
    The local instructions of the session start before stay, and are said to be old.
    """
    earlier = published_notes.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )
    assert earlier.returncode == 0, earlier.stderr
    local_instructions = TextFile(
        path=published_notes.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    instructions_before = local_instructions.read()
    with silent_server() as port:
        configure_notes_remote(
            published_notes, address=f"http://127.0.0.1:{port}/notes"
        )

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )

    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NO_ANSWER_EARLIER_NOTES, SECONDS_WAITED
    )
    assert local_instructions.read() == instructions_before


# %% scripts a person runs


def test_only_a_session_start_limits_the_wait(
    published_notes: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Any other script, which only sources the configuration, sets git no limit.
    """
    configure_notes_remote(published_notes, address="silent::https://host.invalid/n")
    stub_bin.install(executable_name="git-remote-silent")
    calls = TextFile(path=tmp_path / "calls")

    published_notes.configuration_output(
        command=f"{{ {ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH} || true; }}",
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            SilentRemoteStubVariable.CALL_LOG: calls.path.as_posix(),
            SilentRemoteStubVariable.REASON: "Operation too slow",
        },
    )

    assert calls.read() == "without a limit\n"


# %% a process the remote's program leaves behind


def test_a_process_left_behind_is_not_waited_for(
    published_notes: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Though it keeps git's error output open, as one ``ssh`` started can.
    """
    configure_notes_remote(published_notes, address="lingering::host.invalid")
    stub_bin.install(executable_name="git-remote-lingering")
    process_ended = tmp_path / "ended"

    outcome = published_notes.configuration_output(
        command=LIMITED_FETCH_OUTCOME,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            LingeringRemoteStubVariable.PROCESS_ENDED: process_ended.as_posix(),
        },
    )

    assert outcome == "missed\n"
    assert not process_ended.exists()


# %% a remote that is slow


@pytest.mark.parametrize("transport", SlowTransport)
def test_a_remote_that_keeps_sending_is_waited_for_beyond_the_limit(
    transport: SlowTransport, published_notes: ScratchRepository
):
    """
    The notes arrive, however long that takes.
    """
    upload_pack = SlowUploadPack(
        repository=published_notes.notes_remote_path, bytes_before_silence=sys.maxsize
    )

    with transport.serve(
        upload_pack=upload_pack, reader=published_notes.git
    ) as address:
        configure_notes_remote(published_notes, address=address)
        started = monotonic()
        outcome = published_notes.configuration_output(command=LIMITED_FETCH_OUTCOME)
        elapsed = monotonic() - started

    assert outcome == "fetched\n"
    assert elapsed > 2


def test_a_personal_limit_does_not_stop_a_remote_that_keeps_sending(
    published_notes: ScratchRepository,
):
    """
    Not even one the remote stays below.
    """
    upload_pack = SlowUploadPack(
        repository=published_notes.notes_remote_path, bytes_before_silence=sys.maxsize
    )

    with SlowTransport.HTTP.serve(
        upload_pack=upload_pack, reader=published_notes.git
    ) as address:
        configure_notes_remote(published_notes, address=address)
        outcome = published_notes.configuration_output(
            command=LIMITED_FETCH_OUTCOME,
            **{GitVariable.HTTP_LOW_SPEED_LIMIT: "10000000"},
        )

    assert outcome == "fetched\n"
