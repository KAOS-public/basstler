"""
Running tests of a throwaway copy of a commit while their calls are recorded.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sysconfig
import uuid
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from itertools import batched
from pathlib import Path, PurePosixPath

from basstler.affected_tests import (
    AffectedDistributions,
    PytestWord,
    PythonWord,
    UvWord,
)
from basstler.directory_tree import DirectoryTree
from basstler.environment import OperatingSystemVariable, PythonVariable
from basstler.flows_from_tests import call_recorder
from basstler.flows_from_tests.call_recorder import (
    PlainProgram,
    RecorderVariable,
    RecordingFile,
    SourcePart,
)
from basstler.flows_from_tests.call_tree import RecordedTest, RecordingDirectory
from basstler.flows_from_tests.exceptions import EnvironmentDoesNotInstall
from basstler.json_model import ValidatedJSONModel
from basstler.locations import WorkspaceLocation
from basstler.package_map import Workspace
from basstler.text_file import TextFile

# %% what the recorder is told


class RecorderSettings(ValidatedJSONModel):
    """
    What the recorder reads as it starts.
    """

    root: str
    """
    The copy's root.
    """

    sampled_files: tuple[str, ...] = ()
    """
    The test files of which only the first tests run.
    """

    sample_size: int = 0
    """
    How many test functions run of each of them.
    """


class InstalledRecorder(StrEnum):
    """
    What the recorder is installed as in the copy's environment.
    """

    MODULE = "basstler_flows_recorder"
    """
    The module's name there, apart from the packages under test.
    """

    START = f"import {MODULE}; {MODULE}.RECORDER.start()\n"
    """
    The line that starts it in every process of the environment.
    """


class RunnerWord(StrEnum):
    """
    The words uv and pytest are called with.
    """

    ALL_PACKAGES = "--all-packages"
    ALL_GROUPS = "--all-groups"
    FROZEN = "--frozen"
    QUIET = "--quiet"
    PLUGIN = "-p"
    NO_CACHE = "no:cacheprovider"
    ROOT_DIRECTORY = "--rootdir=."
    KEEP_COLLECTING = "--continue-on-collection-errors"


# %% the tests run first


@dataclass(frozen=True, kw_only=True)
class SurveyPlan:
    """
    Which tests are run to find the ones worth drawing.
    """

    workspace: Workspace
    """
    The copy's packages.
    """

    changed_paths: tuple[PurePosixPath, ...]
    """
    The source files holding a changed function.
    """

    sample_size: int = 2
    """
    How many test functions run of each file outside the changed packages.
    """

    whole: bool = False
    """
    Whether every test that can reach the changed files runs, however long that takes.
    """

    @cached_property
    def owning_suites(self) -> tuple[Path, ...]:
        """
        The test directory of each package holding a changed function.
        """
        packages = sorted({PurePosixPath(*path.parts[:2]) for path in self.changed_paths})
        return tuple(package / WorkspaceLocation.TESTS for package in map(Path, packages))

    @cached_property
    def depending_suites(self) -> tuple[Path, ...]:
        """
        The test directory of every other package that can import a changed file.
        """
        affected = AffectedDistributions(workspace=self.workspace)
        directories = affected.find_affected_directories(paths=self.changed_paths)
        return tuple(
            suite
            for directory in directories
            if (suite := directory / WorkspaceLocation.TESTS)
            not in self.owning_suites
        )

    def files_of(self, *, suites: Iterable[Path]) -> dict[Path, list[str]]:
        """
        :return: The test files of each of *suites*, from the copy's root.
        """
        root = self.workspace.root
        return {
            suite: sorted(
                path.relative_to(root).as_posix()
                for path in (root / suite).rglob("test_*.py")
            )
            for suite in suites
        }

    @cached_property
    def sampled_files(self) -> tuple[str, ...]:
        """
        The test files of which only the first tests run.
        """
        if self.whole:
            return ()
        files = self.files_of(suites=self.depending_suites)
        return tuple(name for names in files.values() for name in names)

    def batches(self, *, files_per_run: int = 6) -> tuple[tuple[str, ...], ...]:
        """
        :param files_per_run: How many files one pytest process runs.
        :return: The test files of each pytest process; always the same ones together,
            as a test can depend on what an earlier one of its process cached.
        """
        suites = (*self.owning_suites, *self.depending_suites)
        return tuple(
            batch
            for files in self.files_of(suites=suites).values()
            for batch in batched(files, files_per_run)
        )


# %% the copy


@dataclass(frozen=True, kw_only=True)
class RecordedCopy:
    """
    A copy of one commit with an environment of its own whose processes record their
    calls.
    """

    root: Path
    """
    The copy's root.
    """

    recordings: Path
    """
    The directory recordings are written into, outside the copy.
    """

    parallel_runs: int = field(default_factory=lambda: os.cpu_count() or 1)
    """
    How many pytest processes run at once.
    """

    @property
    def environment(self) -> Path:
        """
        The directory of the copy's own Python environment.
        """
        return self.root / ".venv"

    @property
    def workspace(self) -> Workspace:
        """
        The copy's packages.
        """
        return Workspace(root=self.root)

    @property
    def python(self) -> Path:
        """
        The environment's interpreter.
        """
        return self.executables / PlainProgram.PYTHON

    @property
    def executables(self) -> Path:
        """
        The directory of the environment's programs.
        """
        return self.environment_path(kind="scripts")

    def environment_path(self, *, kind: str) -> Path:
        """
        :param kind: The kind of path, as :mod:`sysconfig` names it.
        :return: Where the environment has it.
        """
        base = str(self.environment)
        return Path(sysconfig.get_path(kind, vars={"base": base, "platbase": base}))

    def install(self) -> None:
        """
        Install every package of the copy, and the recorder beside them.

        :raises EnvironmentDoesNotInstall: If uv cannot.
        """
        variables = {
            name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"
        }
        installation = subprocess.run(
            (
                UvWord.PROGRAM,
                UvWord.SYNC,
                RunnerWord.ALL_PACKAGES,
                RunnerWord.ALL_GROUPS,
                RunnerWord.FROZEN,
                RunnerWord.QUIET,
            ),
            cwd=self.root,
            env=variables,
            capture_output=True,
            encoding="utf-8",
        )
        if installation.returncode:
            raise EnvironmentDoesNotInstall(
                directory=self.root, output=installation.stderr
            )
        packages = self.environment_path(kind="purelib")
        shutil.copyfile(
            Path(call_recorder.__file__), packages / f"{InstalledRecorder.MODULE}.py"
        )
        TextFile(path=packages / f"{InstalledRecorder.MODULE}.pth").write(
            text=InstalledRecorder.START
        )

    def run(
        self,
        *,
        batches: Sequence[tuple[str, ...]],
        sampled_files: tuple[str, ...] = (),
        sample_size: int = 0,
    ) -> dict[str, RecordedTest]:
        """
        Run each of *batches* in a pytest process of its own, several at once.

        :param batches: The files or tests of each process.
        :param sampled_files: The files of which only the first tests run.
        :param sample_size: How many test functions run of each of them.
        :return: Each test that ran, by its identifier.
        """
        settings = RecorderSettings(
            root=str(self.root), sampled_files=sampled_files, sample_size=sample_size
        )
        with ThreadPoolExecutor(max_workers=self.parallel_runs) as pool:
            runs = pool.map(
                lambda batch: self.run_batch(batch=batch, settings=settings), batches
            )
            return {test.identifier: test for run in runs for test in run}

    def run_batch(
        self, *, batch: tuple[str, ...], settings: RecorderSettings
    ) -> tuple[RecordedTest, ...]:
        """
        :return: Each test of one pytest process, none when it could not run.
        """
        directory = self.recordings / uuid.uuid4().hex
        directory.mkdir(parents=True)
        TextFile(path=directory / RecordingFile.SETTINGS).write(
            text=json.dumps(settings.to_json())
        )
        subprocess.run(
            (
                str(self.python),
                PythonWord.MODULE,
                PytestWord.MODULE,
                *batch,
                RunnerWord.PLUGIN,
                InstalledRecorder.MODULE,
                RunnerWord.PLUGIN,
                RunnerWord.NO_CACHE,
                RunnerWord.ROOT_DIRECTORY,
                RunnerWord.KEEP_COLLECTING,
                "-q",
            ),
            cwd=self.root,
            env=self.variables(recording=directory),
            capture_output=True,
            check=False,
        )
        tests = RecordingDirectory(directory=directory).tests()
        DirectoryTree(root=directory).remove()
        return tests

    def variables(self, *, recording: Path) -> dict[str, str]:
        """
        :param recording: The directory the processes write into.
        :return: The variables a pytest process is run with.
        """
        search_path = OperatingSystemVariable.EXECUTABLE_SEARCH_PATH
        return {
            **os.environ,
            RecorderVariable.DIRECTORY: str(recording),
            RecorderVariable.TEST: "",
            PythonVariable.IMPORT_PATH: str(self.root / WorkspaceLocation.TEST_SUPPORT),
            PythonVariable.HASH_SEED: "0",
            search_path: os.pathsep.join(
                (str(self.executables), os.environ[search_path])
            ),
        }

    def source_texts(self) -> dict[str, str]:
        """
        :return: Every Python source file of the copy's packages, by its path from the
            root.
        """
        packages = self.root / SourcePart.PACKAGES
        return {
            path.relative_to(self.root).as_posix(): TextFile(path=path).read()
            for path in sorted(packages.glob(f"*/{SourcePart.SOURCE}/**/*.py"))
        }
