"""
Tests for basstler.sh, the entry point every skill runs a module of the package through:

it runs the module once the package is ready, waits on or completes an install that is
not finished, and says in one line why when the package still cannot run.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from datetime import timedelta
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pytest

import basstler.playbook.session_start
from basstler import maintenance
from basstler.bash import Bash
from basstler.environment import PythonVariable
from basstler.exit_codes import ShellConfigurationExitCode
from basstler.playbook.plugin import PackageModuleCommand
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.playbook.playbook import PlaybookFile
from basstler.playbook.session_start import SummaryRow
from basstler.directory_tree import DirectoryTree
from basstler.locations import (
    BasstlerVariable,
    PackageLocation,
    PathEnumeration,
    PluginLocation,
)
from basstler.shell_configuration import ShellConfigurationFunction
from basstler.text_file import TextFile

from basstler_testing.constants.environment import (
    ConfigurationVariable,
    FileMode,
    InterpreterStubVariable,
    ScrubbedEnvironmentPrefix,
    SearchPathVariable,
)
from basstler_testing.constants.paths import (
    DatasetLocation,
    PlaybookSnippet,
    RepositoryLocation,
)
from basstler_testing.executable_stubs import (
    ExecutableStubDirectory,
    path_hiding_executables,
)
from basstler_testing.installed_release import InstalledMetadataFile
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.script_runner import BashScriptRunner
from .test_session_start import PackageManager, StubVariable, declare_playbook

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


@pytest.mark.parametrize(
    ("hook_flags", "total_limit"),
    [((PackageModuleCommand.hook_flag,), NETWORK_TIMEOUT), ((), None)],
)
def test_only_a_hook_s_git_network_commands_have_a_total_limit(
    entry_point_repository: ScratchRepository,
    hook_flags: tuple[str, ...],
    total_limit: timedelta | None,
):
    """
    The session waits for a hook; what a user runs may download for as long as it takes.
    """
    declare_playbook(entry_point_repository, PlaybookSnippet.GIT_NETWORK_LIMIT)

    result = run_entry_point(
        entry_point_repository,
        *hook_flags,
        basstler.playbook.session_start.__name__.removeprefix("basstler."),
    )

    (check,) = (
        PlaybookFile(project_root=entry_point_repository.project_root).read().components
    )
    assert result.stdout.splitlines() == [
        SummaryRow(summary_label=check.summary_label, line=str(total_limit)).rendered
    ]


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

    @property
    def environment(self) -> dict[str, str]:
        """
        The variables that make the ``uv`` stub install what the pull registers.
        """
        return {
            PythonVariable.IMPORT_PATH: str(self.installed_entry_points.parent.parent),
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: self.executable_search_path,
            StubVariable.UV_CALL_LOG: str(self.call_log),
            StubVariable.UV_WATCHED_FILE: str(
                InstalledRegistrations.AFTER_THE_PULL.value
            ),
            StubVariable.UV_WATCHED_FILE_COPY: str(self.installed_entry_points),
        }

    @property
    def failing_install(self) -> dict[str, str]:
        """
        The variables that make the ``uv`` stub fail, leaving what is installed as it is.
        """
        return {
            StubVariable.UV_STATUS: "1",
            StubVariable.UV_WATCHED_FILE: str(
                InstalledRegistrations.BEFORE_THE_PULL.value
            ),
        }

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
            **{**self.environment, **environment},
        )

    @property
    def environment_directory(self) -> str:
        """
        The package's environment, as the hooks name it.
        """
        return self.repository.configuration_value(
            variable_name=BasstlerVariable.ENVIRONMENT_DIRECTORY
        )

    @property
    def failure_record(self) -> Path:
        """
        The file a failed install leaves, until one succeeds.
        """
        return Path(
            self.repository.configuration_value(
                variable_name=ConfigurationVariable.FAILED_DECLARATIONS_FILE
            )
        )

    def start_session(self, **environment: str) -> None:
        """
        Install what the package is missing, as a session start does.

        :param environment: Variables to set for the run.
        """
        self.repository.configuration_output(
            command=ShellConfigurationFunction.ENSURE_BASSTLER_PACKAGE,
            **{**self.environment, **environment},
        )

    def wait_for_install(self, *, install_count: int = 1) -> None:
        """
        Wait until the install a hook leaves to a process of its own has ended.

        :param install_count: How many installs there are since the pull with that one.
        """
        lock = install_lock(self.repository)
        deadline = time.monotonic() + 120
        while self.install_count < install_count or lock.exists():
            assert time.monotonic() < deadline, "no install ended"
            time.sleep(0.1)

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
    clone.start_session()
    assert clone.install_count == 0
    declare_entry_points(entry_point_repository, workspace="added")
    return clone


def workspace_declaration(*, workspace: str) -> Path:
    """
    :param workspace: An example workspace.
    :return: The file declaring its entry points.
    """
    return (
        DatasetLocation.ENTRY_POINT_REGISTRATIONS
        / workspace
        / PackageLocation.META_PACKAGE_METADATA.relative_to(PackageLocation.SOURCE_TREE)
    )


def declare_entry_points(repository: ScratchRepository, *, workspace: str) -> None:
    """
    :param repository: The repository whose clone declares other entry points.
    :param workspace: The example workspace whose declaration it takes over.
    """
    shutil.copy(
        workspace_declaration(workspace=workspace),
        repository.package_declaration,
    )


def assert_ran(result: subprocess.CompletedProcess[str]) -> None:
    """
    :param result: A finished hook, which must have run its module.
    """
    assert result.returncode == 0, result.stderr
    assert f"basstler.{MODULE_WITH_HELP}" in result.stdout


def test_a_hook_after_a_pull_runs_and_has_what_the_pull_registers_installed_after_it(
    pulled_clone: PulledClone,
):
    """
    An entry point the clone declares since the install is installed without a session
    start, once, and the hook after that has nothing to say.
    """
    first = pulled_clone.run_hook()
    assert_ran(first)
    assert pulled_clone.environment_directory in first.stderr
    pulled_clone.wait_for_install()

    following = pulled_clone.run_hook()

    assert_ran(following)
    assert following.stderr == ""
    assert pulled_clone.install_count == 1


def test_two_hooks_started_together_after_a_pull_both_run_and_install_once(
    pulled_clone: PulledClone,
):
    """
    Neither hook waits for the install the other one asks for.
    """
    with ThreadPoolExecutor() as hooks:
        runs = [hooks.submit(pulled_clone.run_hook) for _ in range(2)]
        results = [run.result() for run in runs]

    for result in results:
        assert_ran(result)
    pulled_clone.wait_for_install()
    assert_ran(pulled_clone.run_hook())
    assert pulled_clone.install_count == 1


def test_a_hook_after_a_pull_does_not_wait_for_an_install_still_running(
    pulled_clone: PulledClone, running_shell_process_id: int
):
    """
    The process holding the lock never ends, so a hook that waited would give up.
    """
    hold_install_lock(pulled_clone.repository, running_shell_process_id)

    result = pulled_clone.run_hook(**{ConfigurationVariable.INSTALL_WAIT_SECONDS: "1"})

    assert_ran(result)
    assert pulled_clone.environment_directory in result.stderr
    assert pulled_clone.install_count == 0


def test_a_hook_after_a_pull_runs_where_the_install_lock_cannot_be_made(
    pulled_clone: PulledClone,
):
    """
    A file where the locks are kept refuses the lock as a read-only directory does, for
    whichever user runs the test.
    """
    lock = install_lock(pulled_clone.repository)
    DirectoryTree(root=lock.parent).remove()
    lock.parent.touch()

    result = pulled_clone.run_hook(**{ConfigurationVariable.INSTALL_WAIT_SECONDS: "1"})

    assert_ran(result)
    lock_text = pulled_clone.repository.configuration_value(
        variable_name=ConfigurationVariable.INSTALL_LOCK
    )
    assert lock_text in result.stderr
    assert pulled_clone.install_count == 0


def test_a_failed_install_after_a_pull_is_said_at_the_next_hook_and_not_repeated(
    pulled_clone: PulledClone,
):
    """
    Each hook runs the package as it is installed; the one after the failure says why.
    """
    assert_ran(pulled_clone.run_hook(**pulled_clone.failing_install))
    pulled_clone.wait_for_install()
    following = pulled_clone.run_hook(**pulled_clone.failing_install)

    assert_ran(following)
    assert following.stderr.startswith("could not install ")
    assert pulled_clone.install_count == 1


def test_a_hook_starts_no_install_whose_failure_could_not_be_recorded(
    pulled_clone: PulledClone,
):
    """
    A directory where the failure is recorded refuses the record as a read-only
    environment does; each hook would otherwise start the same install.
    """
    pulled_clone.failure_record.mkdir()

    result = pulled_clone.run_hook()

    assert_ran(result)
    assert result.stderr.startswith("basstler cannot be installed: ")
    assert pulled_clone.environment_directory in result.stderr
    assert pulled_clone.install_count == 0


def test_a_hook_whose_module_cannot_be_imported_waits_for_the_install(
    pulled_clone: PulledClone,
):
    """
    An install that broke halfway leaves a clone's own source importable, but not what
    it imports; the ``uv`` stub then puts the module right.
    """
    pulled_clone.run_hook(**pulled_clone.failing_install)
    pulled_clone.wait_for_install()
    pulled_clone.repository.replace_package_module(
        module=maintenance, stand_in=DatasetLocation.MODULE_MISSING_A_DEPENDENCY
    )

    result = pulled_clone.run_hook(
        **{
            StubVariable.UV_WATCHED_FILE: Path(maintenance.__file__).as_posix(),
            StubVariable.UV_WATCHED_FILE_COPY: str(
                pulled_clone.repository.checkout_root
                / Path(maintenance.__file__).relative_to(RepositoryLocation.ROOT)
            ),
        }
    )

    assert_ran(result)
    assert pulled_clone.install_count == 2


def test_an_install_failed_for_other_declarations_holds_back_no_install(
    pulled_clone: PulledClone,
):
    """
    Another pull may have repaired what the install failed for.
    """
    pulled_clone.run_hook(**pulled_clone.failing_install)
    pulled_clone.wait_for_install()
    declare_entry_points(pulled_clone.repository, workspace="removed")

    assert_ran(pulled_clone.run_hook())

    pulled_clone.wait_for_install(install_count=2)


def test_the_install_a_hook_leaves_starts_once_the_hook_has_ended(
    pulled_clone: PulledClone, tmp_path: Path
):
    """
    A process writes a file as it ends, and the ``uv`` stub copies what the file holds
    while it installs: nothing, had it not waited.
    """
    ended = "ended"
    written_at_the_end = tmp_path / "written-at-the-end"
    seen_during_the_install = tmp_path / "seen-during-the-install"

    pulled_clone.repository.configuration_output(
        command=f'true; {{ sleep 2; printf {ended} > "${StubVariable.UV_WATCHED_FILE}"; }} & '
        f'{ShellConfigurationFunction.INSTALL_PACKAGE_AFTER} "$!"',
        **{
            **pulled_clone.environment,
            StubVariable.UV_WATCHED_FILE: str(written_at_the_end),
            StubVariable.UV_WATCHED_FILE_COPY: str(seen_during_the_install),
        },
    )

    assert TextFile(path=seen_during_the_install).read() == ended


def test_a_session_start_tries_an_install_that_failed_after_a_hook_again(
    pulled_clone: PulledClone,
):
    """
    A failure is left to the next session start, not kept for good.
    """
    pulled_clone.run_hook(**pulled_clone.failing_install)
    pulled_clone.wait_for_install()

    pulled_clone.start_session()

    assert pulled_clone.install_count == 2
    assert pulled_clone.run_hook().stderr == ""


def test_a_hook_tries_an_install_that_failed_a_while_ago_again(
    pulled_clone: PulledClone,
):
    """
    A project whose notes cannot be reached installs nothing at session start, so its
    hooks alone recover once the network is back.
    """
    pulled_clone.run_hook(**pulled_clone.failing_install)
    pulled_clone.wait_for_install()
    failed = time.time() - 3600
    os.utime(pulled_clone.failure_record, (failed, failed))

    assert_ran(pulled_clone.run_hook())
    pulled_clone.wait_for_install(install_count=2)

    assert pulled_clone.run_hook().stderr == ""
    assert not pulled_clone.failure_record.exists()


def test_a_failed_install_repaired_by_hand_is_no_longer_said(
    pulled_clone: PulledClone,
):
    """
    Running the command the failure names installs the package without the hooks' help.
    """
    pulled_clone.run_hook(**pulled_clone.failing_install)
    pulled_clone.wait_for_install()
    shutil.copy(
        InstalledRegistrations.AFTER_THE_PULL.value, pulled_clone.installed_entry_points
    )

    assert pulled_clone.run_hook().stderr == ""

    assert not pulled_clone.failure_record.exists()
    assert pulled_clone.install_count == 1


def test_what_a_pull_during_an_install_declares_is_not_taken_for_installed(
    pulled_clone: PulledClone,
):
    """
    The ``uv`` stub changes the clone's declarations while it installs, as a pull does.
    """
    pulled_clone.start_session(
        **{
            StubVariable.UV_WATCHED_FILE: str(
                workspace_declaration(workspace="removed")
            ),
            StubVariable.UV_WATCHED_FILE_COPY: str(
                pulled_clone.repository.package_declaration
            ),
        }
    )

    result = pulled_clone.run_hook()

    assert_ran(result)
    assert pulled_clone.environment_directory in result.stderr


def test_an_install_that_kept_no_record_of_the_declarations_is_checked_again(
    pulled_clone: PulledClone,
):
    """
    A plugin older than the record installs an older commit's declarations, and the
    clone then returns to the commit the record names.
    """
    pulled_clone.start_session()
    shutil.copy(
        InstalledRegistrations.BEFORE_THE_PULL.value,
        pulled_clone.installed_entry_points,
    )
    installed = time.time() + 60
    os.utime(installed_source_file(pulled_clone.repository), (installed, installed))

    assert_ran(pulled_clone.run_hook())
    pulled_clone.wait_for_install(install_count=2)


def test_a_hook_outside_a_clone_installs_nothing_for_a_plugin_already_installed(
    entry_point_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    Outside a clone only another plugin declares something else, which the plugin's own
    digest shows, so no record of the declarations is asked for.
    """
    entry_point_repository.detach_plugin_from_checkout()
    entry_point_repository.release_plugin_as(version="1.0.0")
    entry_point_repository.install_package_environment()
    Path(
        entry_point_repository.configuration_value(
            variable_name=ConfigurationVariable.INSTALLED_DECLARATIONS_FILE
        )
    ).unlink()
    call_log = tmp_path / "uv-calls"

    result = run_entry_point(
        entry_point_repository,
        PackageModuleCommand.hook_flag,
        MODULE_WITH_HELP,
        "--help",
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path),
            StubVariable.UV_CALL_LOG: str(call_log),
        },
    )

    assert_ran(result)
    assert result.stderr == ""
    assert not call_log.exists()


@pytest.mark.parametrize(
    ("lock_age_in_seconds", "exit_status", "install_count"), [(0, 1, 0), (300, 0, 1)]
)
def test_a_lock_naming_no_holder_is_taken_over_once_it_is_old(
    entry_point_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
    lock_age_in_seconds: int,
    exit_status: int,
    install_count: int,
):
    """
    A new one is being taken just now; an old one is what a full disk leaves.
    """
    installed_source_file(entry_point_repository).unlink()
    lock = install_lock(entry_point_repository)
    lock.mkdir(parents=True)
    taken = time.time() - lock_age_in_seconds
    os.utime(lock, (taken, taken))
    call_log = tmp_path / "uv-calls"
    call_log.touch()

    result = run_entry_point(
        entry_point_repository,
        MODULE_WITH_HELP,
        "--help",
        **{
            ConfigurationVariable.INSTALL_WAIT_SECONDS: "0",
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path),
            StubVariable.UV_CALL_LOG: str(call_log),
        },
    )

    assert result.returncode == exit_status, result.stderr
    assert len(TextFile(path=call_log).read().splitlines()) == install_count


def test_a_lock_too_old_for_any_install_is_taken_over_from_a_running_process(
    pulled_clone: PulledClone, running_shell_process_id: int
):
    """
    The number of the process that took it may be another program's by now.
    """
    lock = hold_install_lock(pulled_clone.repository, running_shell_process_id)
    taken = time.time() - 7200
    os.utime(lock, (taken, taken))

    assert_ran(pulled_clone.run_hook())

    pulled_clone.wait_for_install()


def test_a_lock_its_holder_cannot_be_named_in_is_given_back(
    entry_point_repository: ScratchRepository, tmp_path: Path
):
    """
    A full disk still makes the lock's directory, but writes no process number.
    """
    unwritable = tmp_path / "no-such-directory" / "pid"

    state = entry_point_repository.configuration_output(
        command=f"{ConfigurationVariable.INSTALL_MARKER}='{unwritable.as_posix()}'; "
        f"{ShellConfigurationFunction.ACQUIRE_INSTALL_LOCK} "
        f"|| printf '%s' \"${{{ConfigurationVariable.PACKAGE_STATE}}}\""
    )

    assert state == "lock-unavailable"
    assert not install_lock(entry_point_repository).exists()


def test_a_shell_that_overwrites_no_file_takes_the_lock_and_names_itself(
    entry_point_repository: ScratchRepository,
):
    """
    Skills source the configuration in the session's shell, which may set ``noclobber``.
    """
    lock = install_lock(entry_point_repository)
    assert not lock.exists()

    process_identifier = entry_point_repository.configuration_output(
        command=f"set -o noclobber && {ShellConfigurationFunction.ACQUIRE_INSTALL_LOCK} "
        """&& printf '%s\\n' "$$\""""
    )

    assert TextFile(path=lock / "pid").read() == process_identifier


def test_a_lock_another_process_takes_at_the_same_moment_stays_its_own(
    entry_point_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    running_shell_process_id: int,
):
    """
    The ``mkdir`` stub says it made the lock the other process had just made, so two
    installs would run at once.
    """
    stub_bin.install(executable_name="mkdir", stub_name="mkdir_of_ubuntu")
    lock = hold_install_lock(entry_point_repository, running_shell_process_id)
    holder_record = TextFile(path=lock / "pid")
    holder = holder_record.read()

    state = entry_point_repository.configuration_output(
        command=f"{ShellConfigurationFunction.ACQUIRE_INSTALL_LOCK} "
        f"|| printf '%s' \"${{{ConfigurationVariable.PACKAGE_STATE}}}\"",
        **{
            ConfigurationVariable.INSTALL_WAIT_SECONDS: "0",
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
        },
    )

    assert state == "locked"
    assert holder_record.read() == holder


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


def test_a_failed_install_shows_no_credential_of_the_package_s_repository(
    entry_point_repository: ScratchRepository, tmp_path: Path
):
    """
    The line names where the package comes from, which may hold a credential.
    """
    entry_point_repository.detach_plugin_from_checkout()
    entry_point_repository.release_plugin_as(version="0.2.0")

    result = run_entry_point(
        entry_point_repository,
        MODULE_WITH_HELP,
        "--help",
        **{
            ConfigurationVariable.REPOSITORY_URL: "https://user:secret@example.com/fork",
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: path_hiding_executables(
                tmp_path, PackageManager.PIP, PackageManager.UV
            ),
        },
    )

    assert result.returncode == 1
    assert "secret" not in result.stderr
    assert result.stderr.startswith(
        "could not install basstler @ git+https://***@example.com/fork@v0.2.0: "
    )


def test_a_failed_install_names_the_error_and_its_cause_rather_than_a_hint(
    entry_point_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    The ``uv`` stub ends its error with a hint, as uv does.
    """
    installed_source_file(entry_point_repository).unlink()

    result = run_entry_point(
        entry_point_repository,
        MODULE_WITH_HELP,
        "--help",
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: uv_stub_path(stub_bin, tmp_path),
            StubVariable.UV_STATUS: "1",
        },
    )

    source = entry_point_repository.configuration_output(
        command=ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE
    ).strip()
    assert (
        f"error: stub uv refused to install {source}"
        " Caused by: stub uv was told to fail - run: "
    ) in result.stderr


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
