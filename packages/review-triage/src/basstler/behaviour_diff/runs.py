"""
Running a commit's code, in tests or by itself, and reading what its calls did.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Any

import basstler.behaviour_diff.probe
from basstler.behaviour_diff.functions import FunctionVersion
from basstler.behaviour_diff.probe.settings import (
    ENVIRONMENT_FILE,
    ProbeFile,
    ProbeSettings,
    RecordingLimits,
)
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

PROBE_PACKAGE = "basstler.behaviour_diff.probe"
"""
The package started inside the processes of the code compared.
"""

# %% what was recorded


@dataclass(frozen=True, kw_only=True)
class RecordedCall:
    """
    One call of a function under comparison, its values as the JSON data of
    :mod:`basstler.behaviour_diff.probe.snapshot`.
    """

    function: str
    """
    The name the function is reported by.
    """

    test: str
    """
    The test it ran for, or the name of the replayed call.
    """

    moment: int
    """
    When it started, to order the calls of one run.
    """

    arguments: dict[str, Any]
    """
    Its arguments, by name.
    """

    changed: dict[str, Any]
    """
    The arguments it changed, as they were when it ended.
    """

    ending: str
    """
    Whether it returned, raised or was stopped.
    """

    value: Any
    """
    What it returned or raised.
    """

    yielded: list[Any]
    """
    What it yielded.
    """

    effects: list[list[Any]]
    """
    The kind and detail of what it printed, wrote and started.
    """

    lines: list[int]
    """
    The lines of its file that ran.
    """


@dataclass(frozen=True, kw_only=True)
class Recording:
    """
    What one run recorded.
    """

    directories: tuple[Path, ...]
    """
    The directory of the run, or of each run joined here.
    """

    places: tuple[tuple[str, str], ...]
    """
    Each text that belongs to this run alone, such as its folders, and what it is shown as.
    """

    @cached_property
    def calls(self) -> tuple[RecordedCall, ...]:
        """
        Every call recorded, in the order they started; a line cut off by the end of a
        process is left out.
        """
        calls = [
            RecordedCall(**json.loads(line))
            for directory in self.directories
            for file in sorted(directory.glob(f"*{ProbeFile.CALLS}"))
            for line in TextFile(path=file).read().splitlines()
            if line.endswith("}")
        ]
        return tuple(sorted(calls, key=lambda call: call.moment))

    @cached_property
    def by_function(self) -> dict[str, list[RecordedCall]]:
        """
        The calls of each function.
        """
        return self.grouped(self.calls)

    @staticmethod
    def grouped(calls: Iterable[RecordedCall]) -> dict[str, list[RecordedCall]]:
        """
        :return: *calls* by the function called.
        """
        groups: dict[str, list[RecordedCall]] = defaultdict(list)
        for call in calls:
            groups[call.function].append(call)
        return groups

    @cached_property
    def test_seconds(self) -> dict[str, float]:
        """
        How long each test took, its setup included.
        """
        seconds: dict[str, float] = defaultdict(float)
        for test, _, _, duration in self.phases:
            seconds[test] += duration
        return seconds

    @cached_property
    def outcomes(self) -> dict[str, str]:
        """
        How each test ended, by its first phase that did not pass.
        """
        outcomes: dict[str, str] = {}
        for test, _, outcome, _ in self.phases:
            if outcomes.get(test, "passed") == "passed":
                outcomes[test] = outcome
        return outcomes

    @cached_property
    def phases(self) -> list[tuple[str, str, str, float]]:
        """
        The test, name, outcome and seconds of each phase of a test.
        """
        files = (each / ProbeFile.OUTCOMES for each in self.directories)
        return [
            json.loads(line)
            for file in files
            if file.is_file()
            for line in TextFile(path=file).read().splitlines()
        ]


# %% a commit made ready to run


@dataclass(frozen=True, kw_only=True)
class ProbedCheckout:
    """
    A copy of a commit with an environment of its own, whose processes record their calls.
    """

    directory: Path
    """
    The copy.
    """

    environment: Path
    """
    The virtual environment its code runs in.
    """

    work: Path
    """
    Where its runs write.
    """

    functions: Mapping[str, FunctionVersion] = field(default_factory=dict)
    """
    The functions recorded, by the name each is reported by.
    """

    @classmethod
    def added_to(
        cls, git: GitCommandRunner, *, commit: str, name: str, work: Path
    ) -> ProbedCheckout:
        """
        :param git: The checkout holding the commit.
        :param commit: The commit.
        :param name: The name of the copy's directory, as long for each copy of a
            comparison so that no path is longer on one side.
        :param work: The directory the copy and its environment are made in.
        :return: The copy, ready to run.
        """
        checkout = cls(
            directory=work / f"checkout-{name}",
            environment=work / f"environment-{name}",
            work=work / f"runs-{name}",
        )
        git.run(
            "worktree",
            "add",
            GitOption.QUIET,
            GitOption.DETACH,
            checkout.directory.as_posix(),
            commit,
        )
        for each in (checkout.work, checkout.home):
            each.mkdir(parents=True)
        checkout.install()
        return checkout

    def install(self) -> None:
        """
        Make the environment, and have every interpreter started in it load the recorder.
        """
        subprocess.run(
            ("uv", "sync", "--quiet", "--all-packages", "--frozen"),
            cwd=self.directory,
            env={
                **os.environ,
                "UV_PROJECT_ENVIRONMENT": self.environment.as_posix(),
            },
            check=True,
        )
        probe = Path(*basstler.behaviour_diff.probe.__path__)
        library = self.environment / "probe"
        package = library / "basstler" / "behaviour_diff"
        shutil.copytree(probe, package / "probe", dirs_exist_ok=True)
        shutil.copy(probe.parent / "__init__.py", package)
        site_packages = next(self.environment.glob("lib/python*/site-packages"))
        TextFile(path=site_packages / "behaviour_diff_probe.pth").write(
            text=f"{library.as_posix()}\n"
            f"import {PROBE_PACKAGE}.recorder as r; r.RECORDER.start()\n"
        )

    def take_tests(self, other: ProbedCheckout, *, commit: str) -> None:
        """
        Replace the copy's tests, and what helps them, by those of another copy.

        :param other: The other copy.
        :param commit: The commit it holds.
        """
        git = GitCommandRunner(working_directory=self.directory)
        patterns = ("packages/*/tests", "test_support")
        git.run("rm", GitOption.QUIET, "-r", "--ignore-unmatch", "--", *patterns)
        held = (
            path.relative_to(other.directory).as_posix()
            for pattern in patterns
            for path in other.directory.glob(pattern)
        )
        git.run("checkout", GitOption.QUIET, commit, "--", *held)

    @property
    def home(self) -> Path:
        """
        The empty home directory its processes see.
        """
        return self.work / "home"

    @property
    def interpreter(self) -> str:
        """
        The Python of its environment.
        """
        return (self.environment / "bin" / "python").as_posix()

    # %% running

    def started_run(
        self, name: str, *, tests: list[str] | None = None, limits: RecordingLimits
    ) -> tuple[Path, Path]:
        """
        Begin a run: from here on every process of the environment writes to it.

        :param name: The run's name.
        :param tests: The tests that run, ``None`` for all.
        :param limits: How much is recorded.
        :return: The run's directory, and the one for its temporary files.
        """
        directory = self.work / name
        temporary = directory / "temporary"
        temporary.mkdir(parents=True)
        ProbeSettings(
            root=self.directory.as_posix(),
            functions={
                version.recorded_name: key for key, version in self.functions.items()
            },
            tests=tests,
            limits=limits,
        ).write(directory)
        TextFile(path=self.environment / ENVIRONMENT_FILE).write(
            text=directory.as_posix()
        )
        return directory, temporary

    def variables(self, temporary: Path) -> dict[str, str]:
        """
        :param temporary: The directory for temporary files.
        :return: The environment variables of a run, which hold no credential of the
            user's.
        """
        return {
            "PATH": os.environ["PATH"],
            "HOME": self.home.as_posix(),
            "LANG": "C.UTF-8",
            "TMPDIR": temporary.as_posix(),
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    def recording(self, directory: Path) -> Recording:
        """
        :param directory: A run's directory.
        :return: What it recorded.
        """
        return Recording(
            directories=(directory,),
            places=(
                ((directory / "temporary").as_posix(), "<temporary folder>"),
                (self.directory.as_posix(), "<checkout>"),
                (self.environment.as_posix(), "<environment>"),
                (self.home.as_posix(), "<home>"),
            ),
        )

    def run_tests(
        self,
        name: str,
        *,
        files: Iterable[PurePosixPath],
        tests: list[str] | None = None,
        processes: int,
        seconds: float,
        limits: RecordingLimits,
        options: tuple[str, ...] = (),
    ) -> Recording:
        """
        Run test files, each distribution's in a run of its own as they expect.

        :param name: The run's name.
        :param files: The files, those the copy does not have being left out.
        :param tests: The tests of them that run, ``None`` for all.
        :param processes: How many tests run at once.
        :param seconds: How long they may take, shared out among the distributions; what
            was recorded until then is kept.
        :param limits: How much is recorded.
        :param options: Further options of pytest.
        :return: What the run recorded.
        """
        directory, temporary = self.started_run(name, tests=tests, limits=limits)
        suites: dict[str, list[str]] = defaultdict(list)
        for file in files:
            if (self.directory / file).is_file():
                suites["/".join(file.parts[:2])].append(file.as_posix())
        end = time.monotonic() + seconds
        with open(directory / "output.txt", "w", encoding="utf-8") as output:
            for number, paths in enumerate(suites.values()):
                share = (end - time.monotonic()) / (len(suites) - number)
                subprocess.run(
                    (
                        *("timeout", "--kill-after=5", f"{max(share, 1):.0f}"),
                        *(self.interpreter, "-m", "pytest", *paths, "-q", *options),
                        *("-p", "no:cacheprovider", "-p", f"{PROBE_PACKAGE}.recorder"),
                        *("-n", str(processes)),
                        f"--basetemp={(temporary / str(number)).as_posix()}",
                    ),
                    cwd=self.directory,
                    env=self.variables(temporary),
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                )
        return self.recording(directory)

    def replay(
        self,
        name: str,
        *,
        inputs: Mapping[str, list[dict[str, Any]]],
        makes_inputs: bool = False,
        suite: str = "",
    ) -> tuple[Recording, dict[str, Any]]:
        """
        Call functions by themselves.

        :param name: The run's name.
        :param inputs: The arguments of the calls of each function.
        :param makes_inputs: Whether to make new inputs near these instead.
        :param suite: The distribution whose tests' classes the arguments may be of.
        :return: What the run recorded, and for each function the answer of
            :func:`basstler.behaviour_diff.probe.replay.replay_all`.
        """
        directory, temporary = self.started_run(name, limits=RecordingLimits())
        TextFile(path=directory / ProbeFile.REPLAY).write(
            text=json.dumps(
                [
                    {
                        "key": key,
                        "name": self.functions[key].importable_name,
                        "inputs": arguments,
                        "makes_inputs": makes_inputs,
                    }
                    for key, arguments in inputs.items()
                ]
            )
        )
        working_directory = temporary / "empty"
        working_directory.mkdir()
        search_path = (self.directory / suite, self.directory / "test_support")
        with open(directory / "output.txt", "w", encoding="utf-8") as output:
            subprocess.run(
                (
                    *("timeout", "--kill-after=5", "120"),
                    *(self.interpreter, "-m", f"{PROBE_PACKAGE}.replay"),
                    directory.as_posix(),
                ),
                cwd=working_directory,
                env={
                    **self.variables(temporary),
                    "PYTHONPATH": os.pathsep.join(
                        path.as_posix() for path in search_path
                    ),
                },
                stdout=output,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
        answers = directory / ProbeFile.MADE_UP
        return self.recording(directory), (
            json.loads(TextFile(path=answers).read()) if answers.is_file() else {}
        )
