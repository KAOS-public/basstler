"""
A throwaway copy of the code before or after a change, and running tests in it.

.. note:: Shortened from the experiment ``claims-from-runs`` at ``439f33d5f``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cache, cached_property
from pathlib import Path, PurePosixPath

from pydantic import Field

from basstler.git.commands import GitCommandRunner
from basstler.json_model import ValidatedJSONModel
from basstler.own_tests import probe, value_recorder
from basstler.own_tests.change import TestDirectory
from basstler.own_tests.probe import SETTINGS_FILE, ProbeVariable
from basstler.regular_expression import Anchor, CharacterClass, RegularExpression
from basstler.text_file import TextFile

# %% what a run wrote down


class Frame(ValidatedJSONModel):
    """
    One call of the checkout's own code an error passed through.
    """

    path: str
    """
    The file, within the checkout.
    """

    line: int
    """
    The line running.
    """

    function: str
    """
    The function's qualified name.
    """

    is_test: bool
    """
    Whether the file belongs to the tests.
    """


class TestError(ValidatedJSONModel):
    """
    Why a case did not pass or a file did not load.
    """

    __test__ = False

    phase: str
    """
    Pytest's name of the phase that failed, empty while loading.
    """

    type: str
    """
    The name of the error's class.
    """

    message: str
    """
    Its text.
    """

    file_name: str
    """
    The file that was not found, when that is the error.
    """

    raised_by: str
    """
    The file whose code raised it, of whatever package.
    """

    frames: tuple[Frame, ...]
    """
    The calls of the checkout's own code it passed through, outermost first.
    """

    missing: str
    """
    The attribute or name that was not there, when that is the error.
    """

    is_missing_in_tests: bool
    """
    Whether what lacks the attribute is a class or module of the tests.
    """

    is_missing_in_code: bool
    """
    Whether what lacks the attribute is a class or module of the code under test.
    """

    compared: tuple[str, ...]
    """
    The operator and both sides of the comparison that did not hold.
    """


@dataclass(frozen=True, kw_only=True)
class RecordedText:
    """
    Text of a run with what differs between any two runs replaced by what it is.
    """

    directories: Mapping[str, str]
    """
    What stands for each directory of the run, the innermost directory first.
    """

    @staticmethod
    @cache
    def memory_address() -> re.Pattern[str]:
        """
        :return: The pattern of an object's place in memory.
        """
        digit = CharacterClass.WORD_CHARACTER
        return RegularExpression.sequence(
            Anchor.WORD_BOUNDARY, "0x", digit.repeated(minimum=6, maximum=16)
        ).compiled()

    def cleaned(self, *, text: str) -> str:
        """
        :return: *text*, comparable with that of another run.
        """
        for directory, name in self.directories.items():
            text = text.replace(directory, name)
        return self.memory_address().sub("0x…", text)


class ProbeEvent(ValidatedJSONModel):
    """
    One line a process of a run wrote; which fields are filled depends on its kind.
    """

    kind: str
    case: str
    path: str = ""
    function: str = ""
    text: str = ""
    command: tuple[str, ...] = ()
    status: int = 0
    names: tuple[str, ...] = ()
    parameters: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    line: int = 0
    check: str = ""
    values: str = ""
    compared: tuple[str, ...] = ()
    arguments: str = ""
    changed_arguments: str = ""
    left_out: str = ""
    not_its_own: str = ""
    outcome: str = ""
    seconds: float = 0
    error: TestError | None = None


@dataclass(kw_only=True)
class CaseRecord:
    """
    Everything one run wrote down about one case.
    """

    outcome: str = ""
    """
    How it ended, in pytest's word, empty when it did not.
    """

    error: TestError | None = None
    """
    Why it did not pass.
    """

    needs: tuple[str, ...] = ()
    """
    What it needs that this side lacks.
    """

    parameters: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    """
    What the functions of the code it names take by position.
    """

    held: list[ProbeEvent] = field(default_factory=list)
    """
    The checks that held, in order.
    """

    said: list[str] = field(default_factory=list)
    """
    What it and its failed child processes printed.
    """

    failed_children: list[ProbeEvent] = field(default_factory=list)
    """
    The child processes that failed.
    """


@dataclass(kw_only=True)
class RunRecord:
    """
    Everything one run of the tests on one side wrote down.
    """

    tests: tuple[str, ...]
    """
    The tests it was asked for.
    """

    cases: dict[str, CaseRecord] = field(default_factory=dict)
    """
    The cases by pytest's name for them.
    """

    not_loaded: dict[str, TestError] = field(default_factory=dict)
    """
    Why files did not load, by path.
    """

    called: set[tuple[str, str]] = field(default_factory=set)
    """
    The path and name of every changed function that ran.
    """

    returned: list[ProbeEvent] = field(default_factory=list)
    """
    What the calls of the recorded functions gave back, in order.
    """

    unfinished: dict[str, str] = field(default_factory=dict)
    """
    Why pytest did not come to its end, by the directory of tests it ran.
    """

    def add(self, *, event: ProbeEvent) -> None:
        """
        Take in one event.
        """
        if event.kind == "called":
            self.called.add((event.path, event.function))
        elif event.kind == "gave back":
            self.returned.append(event)
        elif event.kind == "not loaded":
            self.not_loaded[event.path] = event.error
        if not event.case:
            return
        case = self.cases.setdefault(event.case, CaseRecord())
        if event.kind == "needs":
            case.needs = event.names
            case.parameters = event.parameters
        elif event.kind == "held":
            case.held.append(event)
        elif event.kind == "said":
            case.said.append(event.text)
        elif event.kind == "child failed":
            case.failed_children.append(event)
        elif event.kind == "ended" and case.outcome in ("", "passed"):
            case.outcome = event.outcome
            case.error = event.error


# %% the copy


@dataclass(frozen=True, kw_only=True)
class RunSettings:
    """
    What a run of the tests is asked for.
    """

    tests: tuple[str, ...]
    """
    The tests, as pytest names them without parameters.
    """

    watched_files: tuple[PurePosixPath, ...]
    """
    The files whose functions' calls are noted.
    """

    added_files: frozenset[str]
    """
    The names of the files only the code after the change has.
    """

    recorded_functions: tuple[tuple[str, str], ...]
    """
    The path and name of each function whose calls are written down with their values.
    """

    seconds_per_test: int
    """
    After how many seconds one case is stopped.
    """


@dataclass(frozen=True, kw_only=True)
class Side:
    """
    A copy of one commit with an environment of its own.
    """

    git: GitCommandRunner
    """
    The runner in the copy.
    """

    home: Path
    """
    An empty home directory, so nothing of the user's own reaches a test.
    """

    @classmethod
    def cloned(cls, *, source: Path, commit: str, directory: Path) -> Side:
        """
        :param source: The checkout holding the commit.
        :param directory: Where the copy is put, beside its home directory.
        :return: The copy, which shares only finished objects with *source*.
        """
        root = directory / "project"
        GitCommandRunner(working_directory=source).run(
            "clone",
            "--quiet",
            "--shared",
            "--no-checkout",
            source.as_posix(),
            str(root),
        )
        git = GitCommandRunner(working_directory=root)
        git.run("checkout", "--quiet", "--detach", commit)
        home = directory / "home"
        home.mkdir()
        return cls(git=git, home=home)

    @property
    def root(self) -> Path:
        """
        The copy's root.
        """
        return self.git.working_directory

    @property
    def is_installable(self) -> bool:
        """
        Whether the project declares itself, so it gets an environment.
        """
        return (self.root / "pyproject.toml").exists()

    @cached_property
    def interpreter(self) -> Path:
        """
        The Python the tests run with.
        """
        if self.is_installable:
            return self.root / ".venv" / "bin" / "python"
        return Path(sys.executable)

    def install(self) -> None:
        """
        Install every distribution of the project as its lock file says; both sides
        pretend the same version, so it is never what differs.
        """
        if not self.is_installable:
            return
        groups = (
            "[dependency-groups]" in TextFile(path=self.root / "pyproject.toml").read()
        )
        subprocess.run(
            [
                "uv",
                "sync",
                "--quiet",
                *(["--all-packages"] if (self.root / "packages").exists() else []),
                *(["--all-groups", "--no-group", "docs"] if groups else []),
            ],
            cwd=self.root,
            env={
                **{
                    name: value
                    for name, value in os.environ.items()
                    if name != "VIRTUAL_ENV"
                },
                "SETUPTOOLS_SCM_PRETEND_VERSION": "0.0.0",
            },
            check=True,
        )

    def take_tests_of(self, *, commit: str) -> None:
        """
        Replace every test, its data and its helpers by those of *commit*.
        """
        for reference in ("HEAD", commit):
            listed = self.git.run("ls-tree", "-r", "--name-only", reference)
            directories = sorted(
                {
                    directory.as_posix()
                    for line in listed.splitlines()
                    if (directory := TestDirectory.around(path=PurePosixPath(line)))
                }
            )
            if not directories:
                continue
            if reference == commit:
                self.git.run("checkout", commit, "--", *directories)
            else:
                self.git.run("rm", "-r", "--quiet", "--force", "--", *directories)

    # %% running

    def run(self, *, settings: RunSettings, ends_at: float, seed: int) -> RunRecord:
        """
        Run tests, one pytest process after the other for each directory of tests.

        :param ends_at: When the last of them is stopped, on the monotonic clock.
        :param seed: What Python orders sets by.
        :return: What they wrote down.
        """
        record = RunRecord(tests=settings.tests)
        by_directory: dict[str, dict[str, None]] = {}
        for test in settings.tests:
            path = test.partition("::")[0]
            if (self.root / path).exists():
                directory = TestDirectory.around(path=PurePosixPath(path)) or path
                by_directory.setdefault(str(directory), {})[path] = None
        with tempfile.TemporaryDirectory(prefix="basstler-own-tests-") as directory:
            workspace = Path(directory)
            self.prepare(workspace=workspace, settings=settings)
            for name, paths in by_directory.items():
                ended = self.run_pytest(
                    workspace=workspace,
                    paths=paths,
                    seconds=max(1, ends_at - time.monotonic()),
                    seed=seed,
                )
                if ended.returncode in (124, 137):
                    record.unfinished[name] = "out of time"
                elif ended.returncode not in (0, 1, 2, 5):
                    lines = [line for line in ended.stderr.splitlines() if line.strip()]
                    record.unfinished[name] = (
                        f"pytest could not run: {lines[-1] if lines else ''}"
                    )
            text = RecordedText(
                directories={
                    (workspace / "temporary").as_posix(): "<temporary>",
                    workspace.as_posix(): "<temporary>",
                    self.root.as_posix(): "<project>",
                    self.home.as_posix(): "<home>",
                }
            )
            for path in sorted(workspace.glob("*.events")):
                written = text.cleaned(text=TextFile(path=path).read())
                for line in written.splitlines():
                    record.add(event=ProbeEvent.from_json(data=json.loads(line)))
        return record

    def prepare(self, *, workspace: Path, settings: RunSettings) -> None:
        """
        Put the probe and its settings into the directory of a run.
        """
        modules = workspace / "modules"
        modules.mkdir()
        (workspace / "scratch").mkdir()
        name = "basstler_own_tests_probe"
        for module, copied in (
            (probe, name),
            (value_recorder, "basstler_own_tests_values"),
        ):
            TextFile(path=modules / f"{copied}.py").write(
                text=TextFile(path=Path(module.__file__)).read()
            )
        TextFile(path=modules / "sitecustomize.py").write(
            text=f"import {name}\n\n{name}.PROBE.start()\n"
        )
        TextFile(path=workspace / SETTINGS_FILE).write(
            text=json.dumps(
                {
                    "root": self.root.as_posix(),
                    "selected_tests": settings.tests,
                    "watched_files": [
                        path.as_posix() for path in settings.watched_files
                    ],
                    "recorded_functions": settings.recorded_functions,
                    "added_files": sorted(settings.added_files),
                    "seconds_per_test": settings.seconds_per_test,
                    "test_directories": list(TestDirectory),
                }
            )
        )

    def run_pytest(
        self, *, workspace: Path, paths: Iterable[str], seconds: float, seed: int
    ) -> subprocess.CompletedProcess[str]:
        """
        :return: How one pytest process ended.
        """
        return subprocess.run(
            [
                "timeout",
                "--kill-after=5",
                f"{seconds:.0f}",
                self.interpreter.as_posix(),
                *("-m", "pytest", "-vv", "--tb=no", "--no-header"),
                *("-p", "basstler_own_tests_probe", "-p", "no:cacheprovider"),
                *("-o", "enable_assertion_pass_hook=true"),
                *("--rootdir", self.root.as_posix()),
                *("--basetemp", (workspace / "temporary").as_posix()),
                "--continue-on-collection-errors",
                *paths,
            ],
            cwd=self.root,
            env=self.environment(workspace=workspace, seed=seed),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )

    def environment(self, *, workspace: Path, seed: int) -> dict[str, str]:
        """
        :return: The variables a test sees: none of the user's own, and the programs of
            this side first.
        """
        modules = [workspace / "modules", *([] if self.is_installable else [self.root])]
        return {
            "PATH": f"{self.interpreter.parent}{os.pathsep}{os.environ['PATH']}",
            "HOME": self.home.as_posix(),
            "LANG": "C.UTF-8",
            "TMPDIR": (workspace / "scratch").as_posix(),
            "PYTHONPATH": os.pathsep.join(path.as_posix() for path in modules),
            "PYTHONHASHSEED": str(seed),
            ProbeVariable.DIRECTORY: workspace.as_posix(),
        }
