"""
The record of which functions each test of a workspace runs, and the probed run of the
suites it is read from.
"""

from __future__ import annotations

import json
import sysconfig
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Self

from basstler.affected_tests import PytestSuite, SuiteRun
from basstler.change_impact import run_recorder
from basstler.change_impact.run_recorder import ContextMark, ProbeFile, ProbeVariable
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

# %% what the probe's processes read and write


class ProbeSettings(ValidatedJSONModel):
    """
    What a probed suite's processes are told.
    """

    root: str
    """
    The workspace's root.
    """

    records_runs: bool
    """
    Whether what each test runs is recorded, rather than only how it ended.
    """

    known_tests: frozenset[str] = frozenset()
    """
    The tests that may be left out; any other always runs.
    """

    selected_tests: frozenset[str] = frozenset()
    """
    Those of :attr:`known_tests` that run.
    """


class StartedProcess(ValidatedJSONModel):
    """
    What a process writes as it starts.
    """

    parent: int
    """
    The process that started it.
    """

    context: str
    """
    What that process was running.
    """


class ContextRun(ValidatedJSONModel):
    """
    What one process ran for one test, one shared fixture or the loading of the suite.
    """

    functions: frozenset[str] = frozenset()
    """
    Each function, as its file and qualified name.
    """

    files: frozenset[PurePosixPath] = frozenset()
    """
    Each workspace file opened other than to import it.
    """

    programs: tuple[tuple[str, bool], ...] = ()
    """
    The name of each program started, and whether it was handed the probe's variables.
    """

    fixtures: frozenset[str] = frozenset()
    """
    The shared fixtures used.
    """


class RecordedProcess(ValidatedJSONModel):
    """
    What a process writes as it ends.
    """

    process: int
    """
    The process.
    """

    contexts: dict[str, ContextRun]
    """
    What it ran, by what it ran it for.
    """


class SuiteEnding(ValidatedJSONModel):
    """
    What the process gathering a suite's results writes.
    """

    outcomes: dict[str, str] = field(default_factory=dict)
    """
    How each test ended, by its identifier.
    """

    seconds: dict[str, float] = field(default_factory=dict)
    """
    How long each test took, by its identifier.
    """


# %% programs a test starts


class ProgramName(StrEnum):
    """
    The programs told apart from the others a test starts.
    """

    PYTHON = "python"
    """
    The start of an interpreter's name, whose process is recorded itself.
    """

    GIT = "git"
    """
    Git, which runs none of the workspace's functions.
    """


@dataclass(frozen=True)
class ProbeOutput:
    """
    What the processes of one probed suite wrote.
    """

    directory: Path
    """
    The directory they wrote into.
    """

    @property
    def ran(self) -> bool:
        """
        Whether the suite ran to its end.
        """
        return (self.directory / ProbeFile.OUTCOMES).exists()

    @cached_property
    def ending(self) -> SuiteEnding:
        """
        How each test ended; of no test when the suite could not run.
        """
        if not self.ran:
            return SuiteEnding()
        return SuiteEnding.from_json(
            json.loads(TextFile(self.directory / ProbeFile.OUTCOMES).read())
        )

    @cached_property
    def started(self) -> dict[str, StartedProcess]:
        """
        Each process started, by the stem of its files.
        """
        return {
            path.stem: StartedProcess.from_json(json.loads(TextFile(path).read()))
            for path in self.directory.glob(f"*{ProbeFile.STARTED}")
        }

    @cached_property
    def recorded(self) -> dict[str, RecordedProcess]:
        """
        Each process that ended by itself, by the stem of its files.
        """
        return {
            path.stem: RecordedProcess.from_json(json.loads(TextFile(path).read()))
            for path in self.directory.glob(f"*{ProbeFile.RECORDED}")
        }

    @cached_property
    def contexts(self) -> dict[str, ContextRun]:
        """
        What every process together ran, by what it ran it for.
        """
        runs: dict[str, list[ContextRun]] = {}
        for process in self.recorded.values():
            for context, run in process.contexts.items():
                runs.setdefault(context, []).append(run)
        return {
            context: ContextRun(
                frozenset().union(*(run.functions for run in parts)),
                frozenset().union(*(run.files for run in parts)),
                tuple(program for run in parts for program in run.programs),
                frozenset().union(*(run.fixtures for run in parts)),
            )
            for context, parts in runs.items()
        }

    @cached_property
    def incomplete_contexts(self) -> frozenset[str]:
        """
        Each context that started a process whose functions may be missing: one that left
        no record, or a program other than git that cannot tell the processes it starts
        to record themselves.

        .. note:: An interpreter outside the suite's environment goes unseen when such a
            program was told.
        """
        seen = Counter((start.parent, start.context) for start in self.started.values())
        incomplete = {
            start.context
            for stem, start in self.started.items()
            if stem not in self.recorded
        }
        for process in self.recorded.values():
            for context, run in process.contexts.items():
                programs = [
                    (name, followed)
                    for name, followed in run.programs
                    if name != ProgramName.GIT
                ]
                interpreters = [
                    name for name, _ in programs if name.startswith(ProgramName.PYTHON)
                ]
                if (
                    not all(followed for _, followed in programs)
                    or len(interpreters) > seen[process.process, context]
                ):
                    incomplete.add(context)
        return frozenset(incomplete)


# %% the record


class TestRun(ValidatedJSONModel):
    """
    What one test ran, and how it ended.
    """

    __test__ = False

    outcome: str
    """
    How it ended, as pytest names it.
    """

    seconds: float
    """
    How long it took while it was recorded.
    """

    functions: frozenset[int]
    """
    The functions it ran, as positions in :attr:`RunRecord.functions`.
    """

    files: frozenset[int]
    """
    The files it read, as positions in :attr:`RunRecord.files`.
    """

    programs: frozenset[str]
    """
    The name of each program it started itself.
    """

    is_complete: bool
    """
    Whether every process it started that can run the workspace's functions is recorded.
    """


class SuiteRunRecord(ValidatedJSONModel):
    """
    What the tests of one suite ran.
    """

    directory: PurePosixPath
    """
    The suite's directory, from the workspace's root.
    """

    ran: bool
    """
    Whether the suite could run.
    """

    loading_functions: frozenset[int]
    """
    The functions loading the suite ran, on which its every test depends, as positions
    in :attr:`RunRecord.functions`.
    """

    tests: dict[str, TestRun]
    """
    What each test ran, by its identifier.
    """


class RunRecord(ValidatedJSONModel):
    """
    Which functions of a workspace each test ran at one commit.
    """

    commit: str
    """
    The commit recorded.
    """

    functions: tuple[str, ...]
    """
    Every function run, as its file and qualified name.
    """

    files: tuple[PurePosixPath, ...]
    """
    Every file read other than to import it.
    """

    suites: tuple[SuiteRunRecord, ...]
    """
    What each suite's tests ran.
    """

    @classmethod
    def from_outputs(
        cls, commit: str, outputs: Mapping[PurePosixPath, ProbeOutput]
    ) -> Self:
        """
        :param commit: The commit the suites ran at.
        :param outputs: What each suite's processes wrote, by its directory.
        :return: The record they make.
        """
        runs = [run for output in outputs.values() for run in output.contexts.values()]
        functions = sorted(frozenset().union(*(run.functions for run in runs)))
        files = sorted(frozenset().union(*(run.files for run in runs)))
        function_positions = {name: index for index, name in enumerate(functions)}
        file_positions = {path: index for index, path in enumerate(files)}
        suites = []
        for directory, output in outputs.items():
            loading = output.contexts.get(ContextMark.LOADING, ContextRun())
            tests = {}
            for test, outcome in output.ending.outcomes.items():
                own = output.contexts.get(test, ContextRun())
                parts = {test, *own.fixtures}
                used = [output.contexts.get(part, ContextRun()) for part in parts]
                tests[test] = TestRun(
                    outcome,
                    output.ending.seconds.get(test, 0),
                    frozenset(
                        function_positions[name]
                        for run in used
                        for name in run.functions
                    ),
                    frozenset(
                        file_positions[path] for run in used for path in run.files
                    ),
                    frozenset(name for run in used for name, _ in run.programs),
                    not parts & output.incomplete_contexts,
                )
            suites.append(
                SuiteRunRecord(
                    directory,
                    output.ran,
                    frozenset(function_positions[name] for name in loading.functions),
                    tests,
                )
            )
        return cls(commit, tuple(functions), tuple(files), tuple(suites))

    @classmethod
    def read(cls, path: Path) -> Self:
        """
        :return: The record :meth:`write` wrote at *path*.
        """
        return cls.from_json(json.loads(TextFile(path).read()))

    def write(self, path: Path) -> None:
        """
        Write the record at *path*.
        """
        TextFile(path).write(json.dumps(self.to_json(), separators=(",", ":")))

    @cached_property
    def outcomes(self) -> dict[str, str]:
        """
        How each test of every suite ended, by its identifier.
        """
        return {
            test: run.outcome
            for suite in self.suites
            for test, run in suite.tests.items()
        }

    @cached_property
    def tests_by_function(self) -> dict[str, frozenset[str]]:
        """
        The tests that ran each function, every test of a suite for one its loading ran.
        """
        tests: dict[int, set[str]] = {}
        for suite in self.suites:
            for function in suite.loading_functions:
                tests.setdefault(function, set()).update(suite.tests)
            for test, run in suite.tests.items():
                for function in run.functions:
                    tests.setdefault(function, set()).add(test)
        return {
            self.functions[function]: frozenset(names)
            for function, names in tests.items()
        }

    @cached_property
    def incomplete_tests(self) -> frozenset[str]:
        """
        The tests that started a process the record may miss functions of.
        """
        return frozenset(
            test
            for suite in self.suites
            for test, run in suite.tests.items()
            if not run.is_complete
        )

    @cached_property
    def tests_starting_programs(self) -> frozenset[str]:
        """
        The tests that started a program.
        """
        return frozenset(
            test
            for suite in self.suites
            for test, run in suite.tests.items()
            if run.programs
        )

    def readers_of(self, paths: Iterable[PurePosixPath]) -> frozenset[str]:
        """
        :return: The tests that opened one of *paths* other than to import it.
        """
        wanted = set(paths)
        positions = {index for index, path in enumerate(self.files) if path in wanted}
        return frozenset(
            test
            for suite in self.suites
            for test, run in suite.tests.items()
            if run.files & positions
        )


# %% the probed run


class InstalledRecorder(StrEnum):
    """
    What the recorder is installed as in a suite's environment.
    """

    MODULE = "basstler_run_recorder"
    """
    The module's name there, apart from the package the suite tests.
    """

    START = f"import {MODULE}; {MODULE}.RECORDER.start()\n"
    """
    The line that starts it in every process of the environment.
    """

    @classmethod
    def install_into(cls, packages: Path) -> None:
        """
        :param packages: The directory of an environment's installed packages.
        """
        source = TextFile(Path(run_recorder.__file__)).read()
        TextFile(packages / f"{cls.MODULE}.py").write(source)
        TextFile(packages / f"{cls.MODULE}.pth").write(cls.START)


class PytestOption(StrEnum):
    """
    The options a probed suite's pytest is called with.
    """

    PLUGIN = "-p"
    QUIET = "-q"
    KEEP_COLLECTING = "--continue-on-collection-errors"


@dataclass(frozen=True, kw_only=True)
class ProbedSuiteRun(SuiteRun):
    """
    A run of suites that writes how each test ended and, when asked, what it ran.
    """

    probe_directory: Path
    """
    The directory each suite's processes write into, in one of its own.
    """

    settings: ProbeSettings
    """
    What the processes are told.
    """

    pytest_arguments: tuple[str, ...] = (
        PytestOption.PLUGIN,
        InstalledRecorder.MODULE,
        PytestOption.QUIET,
        PytestOption.KEEP_COLLECTING,
    )

    def output_of(self, suite: PytestSuite) -> ProbeOutput:
        """
        :return: What *suite*'s processes wrote.
        """
        name = "-".join(self.suite_directory(suite).parts)
        return ProbeOutput(self.probe_directory / name)

    def pytest_status(self, suite: PytestSuite, variables: Mapping[str, str]) -> int:
        directory = self.output_of(suite).directory
        directory.mkdir(parents=True)
        TextFile(directory / ProbeFile.SETTINGS).write(
            json.dumps(self.settings.to_json())
        )
        environment = self.environment_of(suite.distribution)
        packages = Path(
            sysconfig.get_path(
                "purelib",
                vars={"base": environment.directory, "platbase": environment.directory},
            )
        )
        InstalledRecorder.install_into(packages)
        return super().pytest_status(
            suite, {**variables, ProbeVariable.DIRECTORY: str(directory)}
        )

    def outputs(
        self, suites: Iterable[PytestSuite]
    ) -> dict[PurePosixPath, ProbeOutput]:
        """
        Run *suites*, one after another.

        :return: What each one's processes wrote, by its directory.
        """
        written = {}
        for suite in suites:
            self.passes(suite)
            written[self.suite_directory(suite)] = self.output_of(suite)
        return written
