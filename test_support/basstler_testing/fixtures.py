"""
Fixtures every distribution's tests use: the package's environment as CI has it, and
directories of stubbed executables.

basstler is imported from the workspace's editable installs, as CI and a session start
install it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

# A session running the plugin exports BASSTLER_PLUGIN_ROOT as its synced copy, which
# basstler.locations reads on import; pinned before anything imports it, so the suite
# tests this checkout's plugin rather than whichever release that session synced.
os.environ["BASSTLER_PLUGIN_ROOT"] = str(Path(__file__).resolve().parents[2] / "plugin")

from basstler.bash import Bash, LocatedProgram
from basstler.environment import UserDirectoryVariable

from basstler_testing.constants.environment import (
    ConfigurationVariable,
    GitStubVariable,
    InterpreterName,
    ScrubbedEnvironmentPrefix,
    SearchPathVariable,
)
from basstler_testing.executable_stubs import ExecutableStubDirectory

# Removed on import, before any fixture runs: a script a test starts would otherwise work
# on the project and the notes of the session running the suite, and push to them.
for variable_name in list(os.environ):
    if variable_name.startswith(ScrubbedEnvironmentPrefix.claude_code_session):
        del os.environ[variable_name]

# %% the package's environment, as CI has it


@pytest.fixture(scope="session")
def python3_directory(tmp_path_factory: pytest.TempPathFactory) -> Path | None:
    """
    :param tmp_path_factory: Makes the directory outside every test's own ``tmp_path``.
    :return: A directory holding a ``python3`` running the suite's interpreter, or
        ``None`` where the interpreter's directory has one, as everywhere but Windows.
    """
    interpreter_directory = Path(sys.executable).parent
    if shutil.which(InterpreterName.PYTHON3, path=str(interpreter_directory)):
        return None
    stubs = ExecutableStubDirectory.create(
        parent=tmp_path_factory.mktemp("suite-interpreter")
    )
    stubs.install(executable_name=InterpreterName.PYTHON3)
    return stubs.path


@pytest.fixture(autouse=True)
def package_environment_of_the_suite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, python3_directory: Path | None
) -> None:
    """
    Give every test an empty package home, user directories of its own and the suite's
    interpreter as ``python3``, so a hook never touches the machine's own.

    :param tmp_path: pytest's per-test temporary directory.
    :param monkeypatch: Sets the variables for this test only.
    :param python3_directory: Where ``python3`` is, when the interpreter's own directory
        has none.
    """
    monkeypatch.setenv(ConfigurationVariable.HOME, str(tmp_path / "basstler-home"))
    for variable in UserDirectoryVariable:
        monkeypatch.setenv(
            variable.variable, str(tmp_path / "user" / variable.default_under_home)
        )
    search_path = [os.fspath(Path(sys.executable).parent)]
    if python3_directory is not None:
        search_path.append(str(python3_directory))
    monkeypatch.setenv(
        SearchPathVariable.EXECUTABLE_SEARCH_PATH,
        os.pathsep.join(
            [*search_path, os.environ[SearchPathVariable.EXECUTABLE_SEARCH_PATH]]
        ),
    )


# %% a live process the hooks can see


@pytest.fixture
def running_shell_process_id() -> Iterator[int]:
    """
    The id of a running process as the hooks' ``kill -0`` knows it.

    On Windows that is the id bash gives its own process, which is not the one Python
    gets for a process it starts, and a Python process has none.

    :return: The id of a bash process that stays alive until the test ends.
    """
    process = subprocess.Popen(
        Bash.locate(environment=os.environ).command(
            "-c", 'printf "%s\n" "$$"; exec sleep 600'
        ),
        stdout=subprocess.PIPE,
        encoding="utf-8",
    )
    if process.stdout is None:
        pytest.fail("the sleeping shell has no standard output to read its id from")
    yield int(process.stdout.readline())
    process.kill()
    process.wait()
    process.stdout.close()


# %% stubbed executables


@pytest.fixture
def stub_bin(tmp_path: Path) -> ExecutableStubDirectory:
    """
    An empty directory meant to be placed first on a test subprocess's PATH, into which
    a test installs whichever stubbed executable it needs.

    :param tmp_path: pytest's per-test temporary directory.
    :return: The stub directory.
    """
    return ExecutableStubDirectory.create(parent=tmp_path)


@pytest.fixture
def old_git(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Make the git this process and the ones it starts find answer as git 2.30 does.

    :param tmp_path_factory: Makes the directory the stub is in.
    :param monkeypatch: What sets the environment.
    """
    git = shutil.which(LocatedProgram.GIT)
    if git is None:
        pytest.fail("there is no git on PATH for the stub to hand its runs to")
    stubs = ExecutableStubDirectory.create(parent=tmp_path_factory.mktemp("old-git"))
    stubs.install(executable_name=LocatedProgram.GIT, stub_name="old_git")
    monkeypatch.setenv(GitStubVariable.GIT, git)
    monkeypatch.setenv(
        SearchPathVariable.EXECUTABLE_SEARCH_PATH, stubs.ahead_of_inherited_path()
    )
