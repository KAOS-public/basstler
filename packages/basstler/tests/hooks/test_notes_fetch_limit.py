"""
Tests for how long the hooks wait for a personal-notes remote, what they say when it
stayed silent, and what a fetch stopped for it leaves behind.
"""

from __future__ import annotations

import random
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from time import monotonic

import pytest

from basstler.locations import PluginLocation, ProjectLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.personal_notes import session_notes
from basstler.shell_configuration import (
    PersonalNotesSetting,
    ShellConfigurationFunction,
)
from basstler.text_file import TextFile
from basstler_testing.constants.environment import (
    SearchPathVariable,
    TemporaryDirectoryVariable,
)
from basstler_testing.constants.paths import DatasetLocation, PersonalNotesPath
from basstler_testing.executable_stubs import path_hiding_executables
from basstler_testing.hooks.session_start_summary import (
    SummaryLine,
    SummaryMessage,
    summary_message,
    summary_value,
)
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.silent_server import silent_server
from basstler_testing.slow_remote import SlowTransport, SlowUploadPack
from basstler_testing.waiting import wait_until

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
    # Git otherwise unpacks so few objects one by one, without a pack.
    scratch_repository.run_git("config", "fetch.unpackLimit", "1")
    return scratch_repository


def configure_notes_remote(repository: ScratchRepository, *, address: str) -> None:
    """
    :param repository: The clone whose personal notes are fetched.
    :param address: The remote they are fetched from.
    """
    repository.run_git("config", PersonalNotesSetting.REMOTE.git_config_key, address)


# %% a remote that never answers


def test_a_limited_fetch_gives_up_on_a_remote_that_never_answers(
    published_notes: ScratchRepository, tmp_path: Path
):
    """
    The fetch ends as one that failed, also where there is no ``timeout`` command.
    """
    with silent_server() as port:
        configure_notes_remote(published_notes, address=f"git://127.0.0.1:{port}/notes")

        outcome = published_notes.configuration_output(
            command=LIMITED_FETCH_OUTCOME,
            **{
                SearchPathVariable.EXECUTABLE_SEARCH_PATH: path_hiding_executables(
                    tmp_path, "timeout"
                )
            },
        )

    assert outcome == "missed\n"


@pytest.mark.parametrize("package_fetches", [True, False])
def test_a_session_start_waits_for_a_silent_origin_once(
    published_notes: ScratchRepository, package_fetches: bool
):
    """
    Origin holds the pointer and the notes, and is not waited for twice, whether the
    package fetches them or, where it cannot, the shell; the summary says the notes were
    not checked.
    """
    published_notes.install_package()
    if not package_fetches:
        published_notes.replace_package_module(
            module=session_notes, stand_in=DatasetLocation.MODULE_FAILING_TO_IMPORT_STUB
        )
    published_notes.run_git(
        "config", "--unset", PersonalNotesSetting.REMOTE.git_config_key
    )
    with silent_server() as port:
        published_notes.add_remote(name="origin", url=f"git://127.0.0.1:{port}/notes")
        started = monotonic()

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )
        waited = monotonic() - started

    assert result.returncode == 0, result.stderr
    assert NETWORK_TIMEOUT.seconds <= waited < 2 * NETWORK_TIMEOUT.seconds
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
        configure_notes_remote(published_notes, address=f"git://127.0.0.1:{port}/notes")

        result = published_notes.run_hook_script(
            script_name=PluginLocation.SESSION_START_SCRIPT.name
        )

    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NO_ANSWER_EARLIER_NOTES, SECONDS_WAITED
    )
    assert local_instructions.read() == instructions_before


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


# %% what a stopped fetch leaves behind


def test_a_shell_that_ends_in_the_middle_of_a_fetch_leaves_no_file_behind(
    published_notes: ScratchRepository, tmp_path: Path
):
    """
    What git notes there holds the contents of the notes repository.
    """
    temporary_directory = tmp_path / "temporary"
    temporary_directory.mkdir()
    upload_pack = SlowUploadPack(
        repository=published_notes.notes_remote_path, bytes_before_silence=sys.maxsize
    )

    with SlowTransport.LOCAL.serve(
        upload_pack=upload_pack, reader=published_notes.git
    ) as address:
        configure_notes_remote(published_notes, address=address)
        with pytest.raises(subprocess.CalledProcessError):
            published_notes.configuration_output(
                command='{ { sleep 2; kill "$$"; } & ' + LIMITED_FETCH_OUTCOME + "; }",
                **{
                    TemporaryDirectoryVariable.TEMPORARY_DIRECTORY: (
                        temporary_directory.as_posix()
                    )
                },
            )
        wait_until(lambda: list(temporary_directory.iterdir()) == [])


@pytest.mark.parametrize("transport", SlowTransport)
def test_a_stopped_fetch_leaves_no_unfinished_pack_of_its_own(
    transport: SlowTransport, published_notes: ScratchRepository
):
    """
    A pack another fetch is still writing stays.
    """
    packs = published_notes.project_root / ".git" / "objects" / "pack"
    pack_of_another_fetch = packs / "tmp_pack_other1"
    pack_of_another_fetch.touch()
    upload_pack = SlowUploadPack(
        repository=published_notes.notes_remote_path, bytes_before_silence=200_000
    )

    with transport.serve(
        upload_pack=upload_pack, reader=published_notes.git
    ) as address:
        configure_notes_remote(published_notes, address=address)
        outcome = published_notes.configuration_output(command=LIMITED_FETCH_OUTCOME)

    assert outcome == "missed\n"
    assert list(packs.glob("tmp_pack_*")) == [pack_of_another_fetch]
