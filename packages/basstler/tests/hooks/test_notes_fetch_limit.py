"""
Tests for how long the hooks wait for a personal-notes remote, and what they say when it
stayed silent.
"""

from __future__ import annotations

import random
import shutil
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from time import monotonic

import pytest

from basstler.bash import LocatedProgram
from basstler.git.environment import GitVariable
from basstler.git_configuration import NamedConfigurationKey
from basstler.git_option import GitOption
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.locations import PluginLocation, ProjectLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.personal_notes import session_notes
from basstler.shell_configuration import (
    PersonalNotesSetting,
    ShellConfigurationFunction,
)
from basstler.text_file import TextFile
from basstler_testing.constants.environment import (
    ConfigurationVariable,
    TemporaryDirectoryVariable,
    LingeringRemoteStubVariable,
    SearchPathVariable,
    SilentRemoteStubVariable,
)
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation, PersonalNotesPath
from basstler_testing.constants.stack import RemoteName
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
    PreparedUploadPack,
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


@pytest.fixture(params=["package", "shell"])
def either_fetch(
    published_notes: ScratchRepository, request: pytest.FixtureRequest
) -> ScratchRepository:
    """
    :return: The same repository, where the package fetches the notes or, where it cannot,
        the shell.
    """
    published_notes.install_package()
    if request.param == "shell":
        published_notes.replace_package_module(
            module=session_notes, stand_in=DatasetLocation.MODULE_FAILING_TO_IMPORT_STUB
        )
    return published_notes


def configure_notes_remote(repository: ScratchRepository, *, address: str) -> None:
    """
    :param repository: The clone whose personal notes are fetched.
    :param address: The remote they are fetched from.
    """
    repository.run_git(
        GitSubcommand.CONFIGURATION, PersonalNotesSetting.REMOTE.git_config_key, address
    )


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
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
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
        published_notes.run_git(
            GitSubcommand.CONFIGURATION,
            NamedConfigurationKey.LOW_SPEED_LIMIT.key(name=address),
            "0",
        )

        outcome = published_notes.configuration_output(command=LIMITED_FETCH_OUTCOME)

    assert outcome == "missed\n"


def test_a_session_start_waits_for_a_silent_origin_once(
    either_fetch: ScratchRepository,
):
    """
    Origin holds the pointer and the notes, and is not waited for twice, whether the
    package fetches them or, where it cannot, the shell; the summary says the notes were
    not checked.
    """
    either_fetch.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    with silent_server_counting_connections() as server:
        either_fetch.add_remote(
            name="origin", url=f"http://127.0.0.1:{server.port}/notes"
        )

        result = either_fetch.run_hook_script(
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
    Git ends that wait at a limit of its own, which the summary gives. The package stops
    git before that, so the shell fetches here.
    """
    published_notes.install_package()
    published_notes.replace_package_module(
        module=session_notes, stand_in=DatasetLocation.MODULE_FAILING_TO_IMPORT_STUB
    )
    published_notes.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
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
    either_fetch: ScratchRepository,
):
    """
    For origin, which is asked for the pointer and as the branch's upstream, and for the
    notes repository an earlier session start recorded.
    """
    with silent_server_counting_connections() as server:
        ask_silent_origin_first(
            either_fetch,
            server=server,
            notes_repository=f"http://127.0.0.1:{server.port}/other",
        )
        either_fetch.run_git(
            GitSubcommand.UPDATE_REFERENCE,
            f"{ReferenceNamespace.REMOTE_BRANCHES}/origin/feature",
            SymbolicReference.HEAD,
        )
        either_fetch.run_git(
            GitSubcommand.BRANCH,
            GitOption.QUIET,
            GitOption.TRACKED_BRANCH,
            "origin/feature",
        )

        result = either_fetch.run_hook_script(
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
    either_fetch: ScratchRepository,
):
    """
    By its address in a setting, and by the name of the remote the branch tracks.
    """
    with silent_server_counting_connections() as server:
        address = f"http://127.0.0.1:{server.port}/notes"
        either_fetch.track_notes_on_fork()
        either_fetch.run_git(
            GitSubcommand.REMOTE, RemoteAction.SET_URL, "fork", address
        )
        configure_notes_remote(either_fetch, address=address)

        result = either_fetch.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        connections = server.count_new_connections()

    assert result.returncode == 0, result.stderr
    assert connections == 1


def test_a_session_start_says_origin_was_silent_where_a_fork_served_the_notes(
    either_fetch: ScratchRepository,
):
    """
    Origin's notes could be newer, and its pointer was not read.
    """
    either_fetch.track_notes_on_fork()
    either_fetch.install_package_environment()
    with silent_server_counting_connections() as server:
        ask_silent_origin_first(either_fetch, server=server)

        result = either_fetch.run_hook_script(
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
    either_fetch: ScratchRepository,
):
    """
    Where origin was the silent one.
    """
    with (
        silent_server_counting_connections() as server,
        empty_web_server() as notes_repository,
    ):
        ask_silent_origin_first(
            either_fetch, server=server, notes_repository=notes_repository
        )

        result = either_fetch.run_hook_script(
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
    either_fetch: ScratchRepository,
):
    """
    The notes may be on the fork.
    """
    either_fetch.publish_origin_notes_branch(files={"README.md": "none\n"})
    either_fetch.run_git(
        *(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            RemoteName.ORIGIN,
            GitOption.DELETE,
            ScratchBranch.PERSONAL_NOTES,
        )
    )
    either_fetch.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    either_fetch.track_notes_on_fork()
    with silent_server() as port:
        either_fetch.run_git(
            GitSubcommand.REMOTE,
            RemoteAction.SET_URL,
            "fork",
            f"http://127.0.0.1:{port}/notes",
        )

        result = either_fetch.run_hook_script(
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


@pytest.mark.parametrize("scheme", [LocatedProgram.GIT, "https"])
def test_the_package_gives_up_on_a_silent_server_git_would_wait_for(
    scheme: str, published_notes: ScratchRepository
):
    """
    For ever, or five minutes where no encrypted connection comes about.
    """
    published_notes.install_package()
    with silent_server_counting_connections() as server:
        configure_notes_remote(
            published_notes, address=f"{scheme}://127.0.0.1:{server.port}/notes"
        )

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        connections = server.count_new_connections()

    assert connections == 1
    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NO_ANSWER, SECONDS_WAITED
    )


# %% the file git's error output goes to


@pytest.mark.parametrize(
    ("address", "outcome"), [(None, "fetched\n"), ("no-such-remote", "missed\n")]
)
def test_a_limited_fetch_leaves_no_file_behind(
    published_notes: ScratchRepository,
    tmp_path: Path,
    address: str | None,
    outcome: str,
):
    """
    Whether it brings the notes or fails.
    """
    if address is not None:
        configure_notes_remote(published_notes, address=address)
    temporary_directory = tmp_path / "temporary"
    temporary_directory.mkdir()

    assert (
        published_notes.configuration_output(
            command=LIMITED_FETCH_OUTCOME,
            **{
                TemporaryDirectoryVariable.TEMPORARY_DIRECTORY: temporary_directory.as_posix(),
            },
        )
        == outcome
    )
    assert list(temporary_directory.iterdir()) == []


def test_the_notes_are_fetched_where_no_file_can_be_made(
    published_notes: ScratchRepository, tmp_path: Path
):
    """
    Git needs no such file, so the fetch does not fail for want of one.
    """
    outcome = published_notes.configuration_output(
        command=LIMITED_FETCH_OUTCOME,
        **{
            TemporaryDirectoryVariable.TEMPORARY_DIRECTORY: (
                tmp_path / "missing"
            ).as_posix(),
        },
    )

    assert outcome == "fetched\n"


def test_a_session_start_that_can_make_no_file_fails(
    either_fetch: ScratchRepository, tmp_path: Path
):
    """
    Rather than end as one that found no notes, and say nothing.
    """
    result = either_fetch.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name,
        **{
            TemporaryDirectoryVariable.TEMPORARY_DIRECTORY: (
                tmp_path / "missing"
            ).as_posix(),
        },
    )

    assert result.returncode == 1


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


def test_the_package_does_not_wait_for_a_process_left_behind(
    published_notes: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Its session start ends while that process still runs.
    """
    published_notes.install_package()
    configure_notes_remote(published_notes, address="lingering::host.invalid")
    stub_bin.install(executable_name="git-remote-lingering")
    process_ended = tmp_path / "ended"

    result = published_notes.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            LingeringRemoteStubVariable.PROCESS_ENDED: process_ended.as_posix(),
        },
    )

    assert result.returncode == 0, result.stderr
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
    upload_pack = PreparedUploadPack(
        repository=published_notes.notes_remote_path, bytes_before_silence=sys.maxsize
    )
    rehearsal = replace(
        published_notes,
        project_root=published_notes.project_root.with_name("rehearsal"),
    )

    with SlowTransport.HTTP.serve(
        upload_pack=upload_pack, reader=published_notes.git
    ) as address:
        configure_notes_remote(published_notes, address=address)
        shutil.copytree(published_notes.project_root, rehearsal.project_root)
        rehearsal.configuration_output(
            command=ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH
        )
        prepared = dict(upload_pack.answers)
        started = monotonic()
        outcome = published_notes.configuration_output(
            command=LIMITED_FETCH_OUTCOME,
            **{GitVariable.HTTP_LOW_SPEED_LIMIT: "10000000"},
        )
        elapsed = monotonic() - started

    assert outcome == "fetched\n"
    assert any(request for _, request in prepared), "no answer to a POST was prepared"
    assert upload_pack.answers == prepared
    assert elapsed > 1


def test_a_session_start_waits_for_notes_that_keep_arriving(
    published_notes: ScratchRepository,
):
    """
    The limit on a whole command, which holds for what else a session start reads, does
    not hold for its notes.
    """
    published_notes.install_package()
    published_notes.install_package_environment()
    upload_pack = SlowUploadPack(
        repository=published_notes.notes_remote_path,
        bytes_before_silence=sys.maxsize,
        pause=timedelta(seconds=0.7),
    )

    with SlowTransport.HTTP.serve(
        upload_pack=upload_pack, reader=published_notes.git
    ) as address:
        configure_notes_remote(published_notes, address=address)
        started = monotonic()
        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        elapsed = monotonic() - started

    assert result.returncode == 0, result.stderr
    assert elapsed > NETWORK_TIMEOUT.seconds
    local_instructions = (
        published_notes.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    assert "- a rule\n" in TextFile(path=local_instructions).read()
