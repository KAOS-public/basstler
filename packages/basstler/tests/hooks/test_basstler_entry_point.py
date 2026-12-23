"""
Tests for basstler.sh, the entry point every skill runs a module of the package through:

it runs the module once the package is ready, waits on or completes an install that is
not finished, and says in one line why when the package still cannot run.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pytest

from basstler.bash import Bash
from basstler.environment import PythonVariable
from basstler.exit_codes import ShellConfigurationExitCode
from basstler.playbook.plugin import PackageModuleCommand
from basstler.directory_tree import DirectoryTree
from basstler.locations import PackageLocation, PathEnumeration, PluginLocation
from basstler.shell_configuration import ShellConfigurationFunction
from basstler.text_file import TextFile

from basstler_testing.constants.environment import (
    ConfigurationVariable,
    FileMode,
    InterpreterStubVariable,
    ScrubbedEnvironmentPrefix,
    SearchPathVariable,
)
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.executable_stubs import (
    ExecutableStubDirectory,
    path_hiding_executables,
)
from basstler_testing.installed_release import InstalledMetadataFile
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.script_runner import BashScriptRunner
from .test_session_start import PackageManager, StubVariable

MODULE_WITH_HELP = "maintenance"
"""
A module of the package whose ``--help`` succeeds without a board or a credential.
"""

# %% the scratch layout


@pytest.fixture
def entry_point_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository whose plugin carries basstler.sh and whose package environment
    is installed and current.

    :param scratch_repository: The initialized scratch repository.
    :return: The same repository.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.ENTRY_POINT_SCRIPT.name,
    )
    scratch_repository.install_package()
    scratch_repository.install_package_environment()
    return scratch_repository


def run_entry_point(
    repository: ScratchRepository, *arguments: str, **environment: str
) -> subprocess.CompletedProcess[str]:
    """
    :param repository: The fixture-built scratch repository.
    :param arguments: The module and its arguments.
    :param environment: Variables to set for the run.
    :return: The finished basstler.sh.
    """
    return repository.run_hook_script(
        *arguments, **environment, script_name=PluginLocation.ENTRY_POINT_SCRIPT.name
    )


def installed_source_file(repository: ScratchRepository) -> Path:
    """
    :param repository: The fixture-built scratch repository.
    :return: The file recording what the environment's package was installed from.
    """
    return Path(
        repository.configuration_value(
            variable_name=ConfigurationVariable.INSTALLED_SOURCE_FILE
        )
    )


def install_lock(repository: ScratchRepository) -> Path:
    """
    :param repository: The fixture-built scratch repository.
    :return: The directory held while the package is installed.
    """
    return Path(
        repository.configuration_value(variable_name=ConfigurationVariable.INSTALL_LOCK)
    )


def hold_install_lock(repository: ScratchRepository, holder: int) -> Path:
    """
    :param repository: The fixture-built scratch repository.
    :param holder: The process id to record as holding it.
    :return: The lock, now held.
    """
    lock = install_lock(repository)
    lock.mkdir(parents=True)
    (lock / "pid").write_text(f"{holder}\n", encoding="utf-8")
    return lock


def a_process_that_has_exited() -> int:
    """
    :return: The id of a process that has already exited.
    """
    finished = subprocess.Popen(["true"])
    finished.wait()
    return finished.pid


def uv_stub_path(stub_bin: ExecutableStubDirectory, tmp_path: Path) -> str:
    """
    :param stub_bin: The stub directory, holding the ``uv`` stub.
    :param tmp_path: pytest's per-test temporary directory.
    :return: A ``PATH`` finding the ``uv`` stub ahead of any real ``uv``.
    """
    stub_bin.install(executable_name=PackageManager.UV)
    return stub_bin.ahead_of(
        search_path=path_hiding_executables(tmp_path, PackageManager.UV)
    )


# %% a ready package


def test_a_ready_package_runs_the_module(entry_point_repository: ScratchRepository):
    """
    A ready package runs the module.
    """
    result = run_entry_point(entry_point_repository, MODULE_WITH_HELP, "--help")

    assert result.returncode == 0, result.stderr
    assert f"basstler.{MODULE_WITH_HELP}" in result.stdout


# %% outside a git work tree


@pytest.fixture
def outside_any_repository(tmp_path: Path) -> Path:
    """
    :return: A directory no git work tree contains.
    """
    outside = tmp_path / "outside-any-repository"
    outside.mkdir()
    return outside


def run_entry_point_outside(
    repository: ScratchRepository, outside: Path, *arguments: str
) -> subprocess.CompletedProcess[str]:
    """
    :param repository: The repository whose plugin and home are used.
    :param outside: The directory to run in.
    :param arguments: The entry point's arguments.
    :return: The finished basstler.sh run.
    """
    runner = BashScriptRunner(
        project_root=outside,
        removed_variable_prefixes=tuple(ScrubbedEnvironmentPrefix),
        script_path=repository.plugin_root
        / PluginLocation.HOOKS.value.name
        / PluginLocation.ENTRY_POINT_SCRIPT.name,
    )
    return runner.run(
        *arguments, **{ConfigurationVariable.HOME: str(repository.basstler_home)}
    )


def test_run_outside_a_work_tree_exits_with_the_configuration_status(
    entry_point_repository: ScratchRepository, outside_any_repository: Path
):
    """
    Run outside a work tree exits with the configuration status.
    """
    result = run_entry_point_outside(
        entry_point_repository, outside_any_repository, MODULE_WITH_HELP, "--help"
    )

    assert result.returncode == ShellConfigurationExitCode.NOT_IN_REPOSITORY


def test_a_hook_run_outside_a_work_tree_does_nothing_and_says_nothing(
    entry_point_repository: ScratchRepository, outside_any_repository: Path
):
    """
    A hook run outside a work tree does nothing and says nothing.
    """
    result = run_entry_point_outside(
        entry_point_repository,
        outside_any_repository,
        PackageModuleCommand.hook_flag,
        MODULE_WITH_HELP,
        "--help",
    )

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_a_hook_run_inside_a_work_tree_runs_the_module(
    entry_point_repository: ScratchRepository,
):
    """
    A hook run inside a work tree runs the module.
    """
    result = run_entry_point(
        entry_point_repository,
        PackageModuleCommand.hook_flag,
        MODULE_WITH_HELP,
        "--help",
    )

    assert f"basstler.{MODULE_WITH_HELP}" in result.stdout


# %% an install that is not finished


def test_an_install_that_never_finished_is_completed_before_the_module_runs(
    entry_point_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The session start died holding the lock, mid-install: the lock is taken over and the
    install run again.
    """
    installed_source_file(entry_point_repository).unlink()
    hold_install_lock(entry_point_repository, a_process_that_has_exited())
    call_log = tmp_path / "uv-calls"

    result = run_entry_point(
        entry_point_repository,
        MODULE_WITH_HELP,
        "--help",
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path),
            StubVariable.UV_CALL_LOG: str(call_log),
        },
    )

    assert result.returncode == 0, result.stderr
    assert len(call_log.read_text(encoding="utf-8").splitlines()) == 1
    assert not install_lock(entry_point_repository).exists()


def test_an_install_still_running_is_waited_for_rather_than_repeated(
    entry_point_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    An install another live process holds the lock for is waited for, not run twice.
    """
    source_file = installed_source_file(entry_point_repository)
    source = source_file.read_text(encoding="utf-8")
    source_file.unlink()
    lock = install_lock(entry_point_repository)
    running_install = subprocess.Popen(
        Bash.locate(environment=os.environ).command(
            "-c",
            'printf "%s\n" "$$"; sleep 5; printf "%s" "$1" > "$2"; rm -rf "$3"',
            "running-install",
            source,
            str(source_file),
            str(lock),
        ),
        stdout=subprocess.PIPE,
        encoding="utf-8",
    )
    assert running_install.stdout is not None
    hold_install_lock(entry_point_repository, int(running_install.stdout.readline()))
    call_log = tmp_path / "uv-calls"

    result = run_entry_point(
        entry_point_repository,
        MODULE_WITH_HELP,
        "--help",
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path),
            StubVariable.UV_CALL_LOG: str(call_log),
        },
    )
    running_install.wait()

    assert result.returncode == 0, result.stderr
    assert not call_log.exists()


# %% a clone whose declarations changed since the install


@dataclass(frozen=True, kw_only=True)
class PulledClone:
    """
    A clone the plugin runs from, installed and then pulled to a commit that declares an
    entry point more.
    """

    repository: ScratchRepository
    """
    The scratch repository whose plugin runs from the clone.
    """

    installed_entry_points: Path
    """
    The entry points the environment has installed, which the ``uv`` stub brings up to
    date.
    """

    call_log: Path
    """
    The file the ``uv`` stub logs its invocations to.
    """

    executable_search_path: str
    """
    A ``PATH`` finding the ``uv`` stub.
    """

    def run_hook(self, **environment: str) -> subprocess.CompletedProcess[str]:
        """
        :param environment: Variables to set for the run.
        :return: The finished hook.
        """
        return run_entry_point(
            self.repository,
            PackageModuleCommand.hook_flag,
            MODULE_WITH_HELP,
            "--help",
            **{
                PythonVariable.IMPORT_PATH: str(
                    self.installed_entry_points.parent.parent
                ),
                SearchPathVariable.EXECUTABLE_SEARCH_PATH: self.executable_search_path,
                StubVariable.UV_CALL_LOG: str(self.call_log),
                StubVariable.UV_WATCHED_FILE: str(
                    InstalledRegistrations.AFTER_THE_PULL.value
                ),
                StubVariable.UV_WATCHED_FILE_COPY: str(self.installed_entry_points),
                **environment,
            },
        )

    @property
    def install_count(self) -> int:
        """
        How often the package was installed since the pull.
        """
        return len(TextFile(path=self.call_log).read().splitlines())


class InstalledRegistrations(PathEnumeration):
    """
    The entry points an environment has installed for the example distribution.
    """

    BEFORE_THE_PULL = (
        DatasetLocation.ENTRY_POINT_REGISTRATIONS
        / "installed"
        / "basstler-1.0.dist-info"
        / InstalledMetadataFile.ENTRY_POINTS
    )
    """
    Those of the clone as it was installed.
    """

    AFTER_THE_PULL = (
        DatasetLocation.ENTRY_POINT_REGISTRATIONS
        / "installed-again"
        / "basstler-1.0.dist-info"
        / InstalledMetadataFile.ENTRY_POINTS
    )
    """
    Those of the clone as it is after the pull.
    """


@pytest.fixture
def pulled_clone(
    entry_point_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
) -> PulledClone:
    """
    :return: A clone pulled since a hook last found its package complete.
    """
    metadata_directory = tmp_path / "installed" / "basstler-1.0.dist-info"
    shutil.copytree(
        InstalledRegistrations.BEFORE_THE_PULL.value.parent, metadata_directory
    )
    call_log = tmp_path / "uv-calls"
    call_log.touch()
    clone = PulledClone(
        repository=entry_point_repository,
        installed_entry_points=metadata_directory / InstalledMetadataFile.ENTRY_POINTS,
        call_log=call_log,
        executable_search_path=uv_stub_path(stub_bin, tmp_path),
    )
    declare_entry_points(entry_point_repository, workspace="as-installed")
    assert clone.run_hook().returncode == 0
    assert clone.install_count == 0
    declare_entry_points(entry_point_repository, workspace="added")
    return clone


def declare_entry_points(repository: ScratchRepository, *, workspace: str) -> None:
    """
    :param repository: The repository whose clone declares other entry points.
    :param workspace: The example workspace whose declaration it takes over.
    """
    declaration = PackageLocation.META_PACKAGE_METADATA.relative_to(
        PackageLocation.SOURCE_TREE
    )
    TextFile(path=repository.package_declaration).write(
        text=TextFile(
            path=DatasetLocation.ENTRY_POINT_REGISTRATIONS / workspace / declaration
        ).read()
    )


def test_a_hook_installs_once_what_a_pull_registers(pulled_clone: PulledClone):
    """
    An entry point the clone declares since the install takes effect at the next hook,
    without a session start between them, and the hook after it installs nothing.
    """
    installs_after_each_hook = []

    for _ in range(2):
        result = pulled_clone.run_hook()
        assert f"basstler.{MODULE_WITH_HELP}" in result.stdout, result.stderr
        installs_after_each_hook.append(pulled_clone.install_count)

    assert installs_after_each_hook == [1, 1]


def test_two_hooks_started_together_after_a_pull_install_once_and_both_run(
    pulled_clone: PulledClone, running_shell_process_id: int
):
    """
    Both hooks find the clone changed and wait for the install lock; the second to get
    it finds the package installed by the first.
    """
    lock = hold_install_lock(pulled_clone.repository, running_shell_process_id)

    with ThreadPoolExecutor() as hooks:
        runs = [hooks.submit(pulled_clone.run_hook) for _ in range(2)]
        # Long enough for both to reach the lock; the outcome is the same if not.
        time.sleep(2)
        DirectoryTree(root=lock).remove()
        results = [run.result() for run in runs]

    for result in results:
        assert result.returncode == 0, result.stderr
        assert f"basstler.{MODULE_WITH_HELP}" in result.stdout
    assert pulled_clone.install_count == 1


def test_a_failed_install_after_a_pull_is_said_at_each_hook_and_tried_at_the_first(
    pulled_clone: PulledClone,
):
    """
    The first hook stops with the reason; the next ones repeat it and run the package as
    it is installed, without installing again.
    """
    failing = {StubVariable.UV_STATUS: "1"}

    first = pulled_clone.run_hook(**failing)
    second = pulled_clone.run_hook(**failing)

    assert (first.returncode, first.stdout) == (1, "")
    assert second.returncode == 0
    assert f"basstler.{MODULE_WITH_HELP}" in second.stdout
    assert first.stderr.startswith("could not install ")
    assert second.stderr == first.stderr
    assert pulled_clone.install_count == 1


def test_a_session_start_tries_an_install_that_failed_at_a_hook_again(
    pulled_clone: PulledClone,
):
    """
    A failure is left to the next session start, not kept for good.
    """
    pulled_clone.run_hook(**{StubVariable.UV_STATUS: "1"})

    pulled_clone.repository.configuration_output(
        command=ShellConfigurationFunction.ENSURE_BASSTLER_PACKAGE,
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: (
                pulled_clone.executable_search_path
            ),
            StubVariable.UV_CALL_LOG: str(pulled_clone.call_log),
        },
    )

    assert pulled_clone.install_count == 2
    assert pulled_clone.run_hook().stderr == ""


HOOK_PYTHON_STARTS = 2
"""
How many times a hook of an unchanged clone runs Python: to see that the package can be
imported, and to run the module.
"""


def test_a_hook_of_an_unchanged_clone_starts_python_exactly_as_often_as_budgeted(
    entry_point_repository: ScratchRepository, tmp_path: Path
):
    """
    Each start-up costs every hook a few tenths of a second, so a new one fails here
    rather than slowing them unnoticed.
    """
    run_entry_point(entry_point_repository, MODULE_WITH_HELP, "--help")
    interpreter = Path(
        entry_point_repository.configuration_value(
            variable_name=ConfigurationVariable.ENVIRONMENT_INTERPRETER
        )
    )
    shutil.copy(DatasetLocation.INTERPRETER_LOGGING_ITS_RUNS_STUB, interpreter)
    interpreter.chmod(FileMode.EXECUTABLE)
    run_log = tmp_path / "interpreter-runs"

    result = run_entry_point(
        entry_point_repository,
        PackageModuleCommand.hook_flag,
        MODULE_WITH_HELP,
        "--help",
        **{
            InterpreterStubVariable.RUN_LOG: str(run_log),
            InterpreterStubVariable.INTERPRETER: sys.executable,
        },
    )

    assert result.returncode == 0, result.stderr
    runs = TextFile(path=run_log).read().splitlines()
    assert len(runs) == HOOK_PYTHON_STARTS, runs


# %% a package that cannot run


def test_a_failed_install_is_one_line_naming_what_to_run(
    entry_point_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A failed install ends the hook with one line naming the command that installs it.
    """
    installed_source_file(entry_point_repository).unlink()
    search_path = {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path)
    }

    result = run_entry_point(
        entry_point_repository,
        MODULE_WITH_HELP,
        "--help",
        **search_path,
        **{StubVariable.UV_STATUS: "1"},
    )

    source = entry_point_repository.configuration_output(
        command=ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE
    ).strip()
    assert result.returncode == 1
    assert result.stdout == ""
    (line,) = result.stderr.splitlines()
    assert line.startswith(f"could not install {source}: ")
    assert line.endswith(
        f" - run: {entry_point_repository.install_command(**search_path)}"
    )


def test_an_install_held_by_a_live_process_past_the_wait_is_one_line_naming_the_lock(
    entry_point_repository: ScratchRepository, running_shell_process_id: int
):
    """
    An install held by a live process past the wait is one line naming the lock.
    """
    installed_source_file(entry_point_repository).unlink()
    hold_install_lock(entry_point_repository, running_shell_process_id)

    result = run_entry_point(
        entry_point_repository,
        MODULE_WITH_HELP,
        "--help",
        **{ConfigurationVariable.INSTALL_WAIT_SECONDS: "0"},
    )

    assert result.returncode == 1
    (line,) = result.stderr.splitlines()
    assert (
        entry_point_repository.configuration_value(
            variable_name=ConfigurationVariable.INSTALL_LOCK
        )
        in line
    )
