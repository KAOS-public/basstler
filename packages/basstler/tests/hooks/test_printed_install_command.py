"""
Tests for the command that installs the package, wherever a hook prints it for the user
to run: pasted into a shell, it installs the scratch checkout into its environment.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from basstler.bash import Bash
from basstler.locations import BasstlerVariable, PluginLocation
from basstler.plan.locations import PlanPluginLocation
from basstler.shell_configuration import ShellConfigurationFunction
from basstler.text_file import TextFile
from basstler_testing.constants.environment import SearchPathVariable
from basstler_testing.executable_stubs import ExecutableStubDirectory
from basstler_testing.hooks.session_start_summary import SummaryLine, summary_value
from basstler_testing.scratch_repository import ScratchRepository

from .test_basstler_entry_point import MODULE_WITH_HELP, installed_source_file
from .test_session_start import (
    PackageManager,
    StubVariable,
    publish_and_run,
    require_the_uninstallable,
)

# %% a layout whose every path a shell misreads unless it is quoted


@pytest.fixture(
    params=[
        "a user & (files)",
        pytest.param(
            "a user's files",
            marks=pytest.mark.skipif(
                sys.platform == "win32",
                reason="Git Bash hands git a path holding a quote untranslated",
            ),
        ),
    ]
)
def tmp_path(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """
    :param tmp_path: pytest's per-test temporary directory.
    :param request: Names the directory.
    :return: A directory in it whose name holds spaces and characters a shell gives a
        meaning.
    """
    directory = tmp_path / request.param
    directory.mkdir()
    return directory


@pytest.fixture
def installed_repository(
    scratch_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
) -> ScratchRepository:
    """
    A scratch repository with its package and every script that prints the command.

    :param scratch_repository: The initialized scratch repository.
    :param stub_bin: The stub directory, which gets the ``uv`` stub.
    :return: The same repository.
    """
    stub_bin.install(executable_name=PackageManager.UV)
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.SESSION_RULES.name,
        PluginLocation.ENTRY_POINT_SCRIPT.name,
        PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )
    scratch_repository.install_package()
    scratch_repository.install_package_environment()
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


# %% running what was printed


def assert_installs_the_checkout(
    line: str, *, repository: ScratchRepository, search_path: str
) -> None:
    """
    Run the command *line* ends with in a shell, as a user pasting it does.

    :param line: A line naming the command last.
    :param repository: The repository whose checkout it installs.
    :param search_path: The ``PATH`` finding the ``uv`` stub, which prints what it was
        told to install and where.
    """
    environment_directory = repository.configuration_value(
        variable_name=BasstlerVariable.ENVIRONMENT_DIRECTORY
    )
    checkout = repository.configuration_output(
        command=ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE
    ).strip()

    result = subprocess.run(
        # Read from the input, as Windows rewrites the backslashes of an argument.
        Bash.locate(environment=os.environ).command(),
        input=line.rpartition("run: ")[2].strip(),
        capture_output=True,
        encoding="utf-8",
        env=repository.runner_environment(
            **{SearchPathVariable.EXECUTABLE_SEARCH_PATH: search_path}
        ),
    )

    assert result.stdout == f"Installed {checkout} into {environment_directory}\n", (
        line,
        result.stderr,
    )


def test_the_printed_command_runs(
    installed_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
):
    """
    What :attr:`ShellConfigurationFunction.PRINT_BASSTLER_INSTALL_COMMAND` prints, which
    the setup checks and the plan site's workflow refresh name.
    """
    search_path = stub_bin.ahead_of_inherited_path()

    line = installed_repository.configuration_output(
        command=ShellConfigurationFunction.PRINT_BASSTLER_INSTALL_COMMAND,
        **{SearchPathVariable.EXECUTABLE_SEARCH_PATH: search_path},
    )

    assert_installs_the_checkout(
        line, repository=installed_repository, search_path=search_path
    )


def test_the_command_a_failed_install_names_runs(
    installed_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
):
    """
    A skill's command stops on an install that fails, naming the command.
    """
    installed_source_file(installed_repository).unlink()
    search_path = stub_bin.ahead_of_inherited_path()

    result = installed_repository.run_hook_script(
        MODULE_WITH_HELP,
        "--help",
        script_name=PluginLocation.ENTRY_POINT_SCRIPT.name,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: search_path,
            StubVariable.UV_STATUS: "1",
        },
    )

    assert_installs_the_checkout(
        result.stderr, repository=installed_repository, search_path=search_path
    )


def test_the_command_named_for_an_unreadable_declaration_runs(
    installed_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
):
    """
    A skill's command stops on requirements it cannot read, naming the command.
    """
    TextFile(path=installed_repository.package_declaration).write(
        text="this is not toml\n"
    )
    search_path = stub_bin.ahead_of_inherited_path()

    result = installed_repository.run_hook_script(
        "a_module_the_installed_package_lacks",
        script_name=PluginLocation.ENTRY_POINT_SCRIPT.name,
        **{SearchPathVariable.EXECUTABLE_SEARCH_PATH: search_path},
    )

    assert_installs_the_checkout(
        result.stderr, repository=installed_repository, search_path=search_path
    )


def test_the_command_a_refused_save_names_runs(
    installed_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
):
    """
    A plan save refuses while a requirement is not installed, naming the command.
    """
    require_the_uninstallable(installed_repository)
    search_path = stub_bin.ahead_of_inherited_path()

    result = installed_repository.run_hook_script(
        "any-plan",
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
        **{SearchPathVariable.EXECUTABLE_SEARCH_PATH: search_path},
    )

    assert_installs_the_checkout(
        result.stderr, repository=installed_repository, search_path=search_path
    )


def test_the_command_a_session_start_names_runs(
    installed_repository: ScratchRepository, stub_bin: ExecutableStubDirectory
):
    """
    A session start reports an install that failed, naming the command.
    """
    require_the_uninstallable(installed_repository)
    search_path = stub_bin.ahead_of_inherited_path()

    result = publish_and_run(
        installed_repository,
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: search_path,
            StubVariable.UV_STATUS: "1",
        },
    )

    assert_installs_the_checkout(
        summary_value(result.stdout, SummaryLine.DEPENDENCIES),
        repository=installed_repository,
        search_path=search_path,
    )
