"""
Running tests in throwaway copies of a commit, and reading what the probe wrote there.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import tomllib
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.claims import probe
from basstler.claims.probe import ContextMark, ProbeFile, ProbeVariable
from basstler.claims.source_change import TestDirectory
from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

DOCUMENTATION_GROUP = "docs"
"""
The dependency group no test needs.
"""

# %% what a probe wrote


class Failure(ValidatedJSONModel):
    """
    Why a test did not pass.
    """

    phase: str
    """
    Whether the file loading, the test's setup, its call or its teardown failed.
    """

    exception: str
    """
    The name of the exception's class.
    """

    message: str
    """
    The exception's text, holding the values an assertion compared.
    """

    is_own_expectation: bool
    """
    Whether an assertion of the tests, or an exception they expect, failed.
    """

    is_raised_in_test: bool
    """
    Whether the innermost call within the checkout belongs to the tests.
    """

    missing_name: str | None
    """
    The name found missing, when that is what failed.
    """

    test_line: int
    """
    The line of the tests reached.
    """

    test_path: str
    """
    The file of that line.
    """

    raised_in: str
    """
    The file and function of the innermost call within the checkout.
    """


class TestEnding(ValidatedJSONModel):
    """
    How one test, or a file that did not load, ended.
    """

    __test__ = False

    outcome: str
    """
    The way it ended, as pytest names it, or that the file did not load.
    """

    seconds: float
    """
    How long it took.
    """

    failure: Failure | None = None
    """
    Why it did not pass, when it failed.
    """

    @property
    def passed(self) -> bool:
        """
        Whether it ran and passed.
        """
        return self.outcome == "passed"

    @property
    def failed(self) -> bool:
        """
        Whether it failed or did not load.
        """
        return self.outcome not in ("passed", "skipped")


class RecordedLines(ValidatedJSONModel):
    """
    What one process ran of the recorded files.
    """

    lines: dict[str, tuple[tuple[str, int], ...]]
    """
    The file and number of each line, by what it ran for.
    """

    fixtures: dict[str, tuple[str, ...]]
    """
    The shared fixtures each test used.
    """


@dataclass(frozen=True, kw_only=True)
class CodeLine:
    """
    One line of a file of the code.
    """

    path: PurePosixPath
    """
    The file.
    """

    number: int
    """
    The line, counted from one.
    """


@dataclass(frozen=True, kw_only=True)
class SuiteResult:
    """
    What a set of test files ran and how its tests ended.
    """

    endings: Mapping[str, TestEnding]
    """
    How each test ended, by its identifier.
    """

    tests_by_line: Mapping[CodeLine, frozenset[str]] = field(default_factory=dict)
    """
    The tests that ran each recorded line.
    """

    loaded_lines: frozenset[CodeLine] = frozenset()
    """
    The recorded lines that ran while files loaded.
    """

    timed_out: bool = False
    """
    Whether it was stopped for taking too long.
    """

    seconds: float = 0.0
    """
    How long the run took.
    """

    files_left_out: tuple[PurePosixPath, ...] = ()
    """
    The files not run, as the time was up.
    """

    @classmethod
    def joined(cls, *, parts: Iterable[SuiteResult], seconds: float) -> SuiteResult:
        """
        :return: The results of *parts* as one.
        """
        endings: dict[str, TestEnding] = {}
        tests: dict[CodeLine, set[str]] = {}
        loaded: set[CodeLine] = set()
        timed_out = False
        left_out: tuple[PurePosixPath, ...] = ()
        for part in parts:
            left_out += part.files_left_out
            endings.update(part.endings)
            loaded |= part.loaded_lines
            timed_out |= part.timed_out
            for line, names in part.tests_by_line.items():
                tests.setdefault(line, set()).update(names)
        return cls(
            endings=endings,
            tests_by_line={line: frozenset(names) for line, names in tests.items()},
            loaded_lines=frozenset(loaded),
            timed_out=timed_out,
            seconds=seconds,
            files_left_out=left_out,
        )

    @classmethod
    def read(cls, *, directory: Path, timed_out: bool, seconds: float) -> SuiteResult:
        """
        :param directory: The directory the probe of one pytest run wrote into.
        :return: What it holds.
        """
        outcomes = directory / ProbeFile.OUTCOMES
        endings = (
            {
                name: TestEnding.from_json(data=ending)
                for name, ending in json.loads(TextFile(path=outcomes).read()).items()
            }
            if outcomes.exists()
            else {}
        )
        lines: dict[str, set[CodeLine]] = {}
        fixtures: dict[str, set[str]] = {}
        for path in directory.glob(f"*{ProbeFile.LINES}"):
            recorded = RecordedLines.from_json(
                data=json.loads(TextFile(path=path).read())
            )
            for context, places in recorded.lines.items():
                lines.setdefault(context, set()).update(
                    CodeLine(path=PurePosixPath(file), number=number)
                    for file, number in places
                )
            for test, contexts in recorded.fixtures.items():
                fixtures.setdefault(test, set()).update(contexts)
        tests: dict[CodeLine, set[str]] = {}
        for test in endings:
            for context in (test, *fixtures.get(test, ())):
                for line in lines.get(context, ()):
                    tests.setdefault(line, set()).add(test)
        return cls(
            endings=endings,
            tests_by_line={line: frozenset(names) for line, names in tests.items()},
            loaded_lines=frozenset(lines.get(ContextMark.LOADING, ())),
            timed_out=timed_out,
            seconds=seconds,
        )


# %% what is run


@dataclass(frozen=True, kw_only=True)
class TestFiles:
    """
    Test files of one suite, which one pytest process runs together.
    """

    __test__ = False

    paths: tuple[PurePosixPath, ...]
    """
    The files.
    """

    @staticmethod
    def suite_of(*, path: PurePosixPath) -> PurePosixPath:
        """
        :return: The directory of the suite holding the test file at *path*.
        """
        for count, part in enumerate(path.parts, start=1):
            if part in tuple(TestDirectory):
                return PurePosixPath(*path.parts[:count])
        return path.parent

    @staticmethod
    def file_of(*, test: str) -> PurePosixPath:
        """
        :return: The file of the test with this identifier.
        """
        return PurePosixPath(test.partition("::")[0])

    @classmethod
    def grouped(
        cls, *, paths: Iterable[PurePosixPath], size: int
    ) -> tuple[TestFiles, ...]:
        """
        :param size: The most files of one group.
        :return: The files in groups that each stay within a suite, in the given order.
        """
        open_groups: dict[PurePosixPath, list[PurePosixPath]] = {}
        groups = []
        for path in dict.fromkeys(paths):
            suite = cls.suite_of(path=path)
            if len(open_groups.get(suite, [])) in (0, size):
                open_groups[suite] = []
                groups.append(open_groups[suite])
            open_groups[suite].append(path)
        return tuple(cls(paths=tuple(files)) for files in groups)


@dataclass(frozen=True, kw_only=True)
class ProbeSettings:
    """
    What the probe of one run is told.
    """

    recorded_files: tuple[PurePosixPath, ...] = ()
    """
    The files whose lines are recorded.
    """

    selected_tests: frozenset[str] | None = None
    """
    The tests that run, each named with or without its parameters, ``None`` for all.
    """

    allows_missing_names: bool = False
    """
    Whether a test file importing a name the code lacks still loads.
    """

    seconds_per_test: int = 30
    """
    After how many seconds one test is stopped.
    """

    ends_at: float = 1e12
    """
    The time, in seconds since the epoch, after which no further test starts.
    """

    stops_at_failure: bool = False
    """
    Whether the first failure ends the run.
    """

    def to_json(self, *, root: Path) -> dict[str, object]:
        """
        :param root: The checkout's root.
        :return: The settings as the probe reads them.
        """
        return {
            "root": root.as_posix(),
            "recorded_files": [path.as_posix() for path in self.recorded_files],
            "selected_tests": None
            if self.selected_tests is None
            else sorted(self.selected_tests),
            "test_directories": list(TestDirectory),
            "allows_missing_names": self.allows_missing_names,
            "seconds_per_test": self.seconds_per_test,
            "ends_at": self.ends_at,
        }


# %% a copy of a commit


class EnvironmentWord(StrEnum):
    """
    The files put into an environment for the probe.
    """

    MODULE = "basstler_claims_probe"
    START = f"import {MODULE}; {MODULE}.PROBE.start()\n"


@dataclass(frozen=True, kw_only=True)
class SuiteCheckout:
    """
    A throwaway copy of a commit, with an environment of its own to run its tests in.
    """

    git: GitCommandRunner
    """
    The runner in the copy.
    """

    @property
    def root(self) -> Path:
        """
        The copy's root.
        """
        return self.git.working_directory

    @cached_property
    def interpreter(self) -> Path:
        """
        The interpreter of the copy's environment.
        """
        return self.root / ".venv" / "bin" / "python"

    @property
    def has_documentation(self) -> bool:
        """
        Whether a project of the copy has a dependency group for its documentation.
        """
        return any(
            DOCUMENTATION_GROUP
            in tomllib.loads(TextFile(path=path).read()).get("dependency-groups", {})
            for path in (
                self.root / "pyproject.toml",
                *self.root.glob("packages/*/pyproject.toml"),
            )
        )

    def install(self) -> None:
        """
        Install every distribution of the copy with what its tests need, and the probe.
        """
        workspace = (self.root / "packages").exists()
        subprocess.run(
            [
                "uv",
                "sync",
                "--quiet",
                *(["--all-packages"] if workspace else []),
                "--all-groups",
                *(
                    ["--no-group", DOCUMENTATION_GROUP]
                    if self.has_documentation
                    else []
                ),
            ]
            if workspace or (self.root / "uv.lock").exists()
            else ["uv", "sync", "--quiet", "--group", "dev"],
            cwd=self.root,
            env={
                name: value
                for name, value in os.environ.items()
                if name != "VIRTUAL_ENV"
            },
            check=True,
        )
        packages = next((self.root / ".venv" / "lib").glob("python*/site-packages"))
        TextFile(path=packages / f"{EnvironmentWord.MODULE}.py").write(
            text=TextFile(path=Path(probe.__file__)).read()
        )
        TextFile(path=packages / f"{EnvironmentWord.MODULE}.pth").write(
            text=EnvironmentWord.START
        )

    def run_group(
        self, *, files: TestFiles, settings: ProbeSettings, timeout: float
    ) -> SuiteResult:
        """
        Run one group of test files in one pytest process.

        :param timeout: The seconds after which it is stopped.
        :return: What it wrote.
        """
        present = [path for path in files.paths if (self.root / path).exists()]
        if not present:
            return SuiteResult(endings={})
        with tempfile.TemporaryDirectory(prefix="basstler-claims-") as directory:
            TextFile(path=Path(directory) / ProbeFile.SETTINGS).write(
                text=json.dumps(settings.to_json(root=self.root))
            )
            started = time.monotonic()
            status = subprocess.run(
                [
                    "timeout",
                    "--kill-after=5",
                    f"{timeout:.0f}",
                    self.interpreter.as_posix(),
                    "-m",
                    "pytest",
                    "-q",
                    "--rootdir",
                    self.root.as_posix(),
                    "-p",
                    EnvironmentWord.MODULE,
                    "-p",
                    "no:cacheprovider",
                    "--basetemp",
                    (Path(directory) / "tests").as_posix(),
                    "--continue-on-collection-errors",
                    *(["-x"] if settings.stops_at_failure else []),
                    *(path.as_posix() for path in present),
                ],
                cwd=self.root,
                env={
                    **{
                        name: value
                        for name, value in os.environ.items()
                        if name not in ("VIRTUAL_ENV", "PYTEST_ADDOPTS")
                    },
                    ProbeVariable.DIRECTORY: directory,
                    "PYTHONHASHSEED": "0",
                },
                stdin=subprocess.DEVNULL,
                capture_output=True,
            )
            result = SuiteResult.read(
                directory=Path(directory),
                timed_out=status.returncode in (124, 137),
                seconds=time.monotonic() - started,
            )
            if result.endings or result.timed_out or status.returncode in (0, 5):
                return result
            return SuiteResult(
                endings={
                    path.as_posix(): TestEnding(
                        outcome="not loaded",
                        seconds=0.0,
                        failure=Failure(
                            phase="load",
                            exception="",
                            message=status.stderr.decode("utf-8", "replace")[-4000:],
                            is_own_expectation=False,
                            is_raised_in_test=True,
                            missing_name=None,
                            test_line=0,
                            test_path=path.as_posix(),
                            raised_in="",
                        ),
                    )
                    for path in present
                },
                seconds=result.seconds,
            )

    def run(
        self,
        *,
        paths: Iterable[PurePosixPath],
        settings: ProbeSettings,
        processes: int,
        group_size: int = 4,
        timeout: float = 300,
        seconds_to_start: float = 600,
    ) -> SuiteResult:
        """
        Run test files side by side.

        :param processes: How many pytest processes run at once.
        :param group_size: How many files one process runs.
        :param timeout: The seconds after which one process is stopped.
        :param seconds_to_start: The seconds after which no further process starts.
        :return: What they wrote together.
        """
        started = time.monotonic()
        timed = replace(settings, ends_at=time.time() + seconds_to_start)

        def result_of(files: TestFiles) -> SuiteResult:
            """
            :return: What one process wrote, or that it was not started in time.
            """
            if time.monotonic() - started > seconds_to_start:
                return SuiteResult(endings={}, files_left_out=files.paths)
            result = self.run_group(files=files, settings=timed, timeout=timeout)
            if time.time() < timed.ends_at:
                return result
            begun = {TestFiles.file_of(test=test) for test in result.endings}
            return replace(
                result,
                files_left_out=tuple(set(files.paths) - begun),
            )

        with ThreadPoolExecutor(max_workers=processes) as pool:
            parts = list(
                pool.map(result_of, TestFiles.grouped(paths=paths, size=group_size))
            )
        return SuiteResult.joined(parts=parts, seconds=time.monotonic() - started)

    def take_tests_of(self, *, commit: str) -> None:
        """
        Replace every test file, their data and their helpers by those of *commit*.
        """
        directories = sorted(
            {
                TestFiles.suite_of(path=path)
                for reference in (commit, "HEAD")
                for path in map(PurePosixPath, self.paths_at(commit=reference))
                if TestDirectory.holds(path=path)
            }
        )
        present = {
            directory: any(
                PurePosixPath(path).is_relative_to(directory)
                for path in self.paths_at(commit=commit)
            )
            for directory in directories
        }
        for directory, is_held in present.items():
            self.git.run(
                "rm",
                "-r",
                "--quiet",
                "--force",
                "--ignore-unmatch",
                "--",
                directory.as_posix(),
            )
            if is_held:
                self.git.run("checkout", commit, "--", directory.as_posix())

    def paths_at(self, *, commit: str) -> tuple[str, ...]:
        """
        :return: Every file of *commit*.
        """
        return tuple(self.git.run("ls-tree", "-r", "--name-only", commit).splitlines())

    def restore(self) -> None:
        """
        Put every file back as the copy's own commit has it.
        """
        self.git.run("reset", "--hard", "--quiet", "HEAD")
