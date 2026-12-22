"""
Runs the test groups of a throwaway copy of a repository, and reads back what they did.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from run_recorder import RecorderVariable
from run_reporter import OUTCOMES_VARIABLE

TOOLS = Path(__file__).parent
"""
The directory of the recorder and the reporter.
"""

SLOWEST_GROUP_SECONDS = 900
"""
How long one group may take before the run is given up as hanging.
"""


@dataclass(frozen=True)
class TestGroup:
    """
    Tests that run together and are named as one in an answer.
    """

    name: str
    """
    The name an answer uses.
    """

    folder: PurePosixPath
    """
    The folder holding the tests, from the repository's root.
    """

    workers: int = 0
    """
    How many processes share the group, none for running it in one.
    """


@dataclass(frozen=True)
class RepositoryCopy:
    """
    A throwaway copy of one commit, with an environment that runs its tests.
    """

    name: str
    """
    The repository's short name.
    """

    root: Path
    """
    The copy's root directory.
    """

    python: Path
    """
    The interpreter of the copy's environment.
    """

    groups: tuple[TestGroup, ...]
    """
    The test groups an answer chooses from.
    """

    source_pattern: str
    """
    The pattern of the directories its modules are imported from.
    """

    imports_from_sources: bool = False
    """
    Whether the environment lacks the packages, so the sources are put on the path.
    """

    @property
    def source_roots(self) -> tuple[Path, ...]:
        """
        The directories its modules are imported from.
        """
        return tuple(sorted(self.root.glob(self.source_pattern)))

    def environment(self, output: Path | None) -> dict[str, str]:
        """
        The environment variables its tests run with.

        :param output: Where to record what runs, ``None`` to record nothing.
        """
        path = [str(TOOLS)]
        if self.imports_from_sources:
            path += [*map(str, self.source_roots), str(self.root)]
        environment = {**os.environ, "PYTHONPATH": os.pathsep.join(path)}
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        if output is not None:
            environment[RecorderVariable.OUTPUT] = str(output)
            environment[RecorderVariable.SOURCE_ROOTS] = os.pathsep.join(
                f"{root}{os.sep}" for root in self.source_roots
            )
        return environment

    def run_tests(
        self, group: TestGroup, tests: Iterable[str] = (), output: Path | None = None
    ) -> frozenset[str]:
        """
        The tests that passed.

        :param tests: The tests to run, all of the group's when empty.
        :param output: Where to record what runs, ``None`` to record nothing.
        """
        with tempfile.TemporaryDirectory() as folder:
            outcomes = Path(folder) / "outcomes.json"
            subprocess.run(
                [
                    str(self.python),
                    *("-m", "pytest", "-q", "-o", "addopts=", "-o", "log_cli=false"),
                    *("-p", "run_reporter", "-p", "no:cacheprovider"),
                    "--continue-on-collection-errors",
                    f"--confcutdir={group.folder}",
                    f"--basetemp={folder}/run",
                    *(("-n", str(group.workers)) if group.workers else ()),
                    *(tuple(tests) or (str(group.folder),)),
                ],
                cwd=self.root,
                env=self.environment(output) | {OUTCOMES_VARIABLE: str(outcomes)},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=SLOWEST_GROUP_SECONDS,
                check=False,
            )
            if not outcomes.exists():
                return frozenset()
            return frozenset(json.loads(outcomes.read_text(encoding="utf-8")))

    def run_groups(self, output: Path | None = None) -> dict[str, frozenset[str]]:
        """
        The tests that passed in every group, by the group's name.

        :param output: Where to record what runs, ``None`` to record nothing.
        """
        with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
            passed = pool.map(
                lambda group: self.run_tests(
                    group, output=output and output / group.name
                ),
                self.groups,
            )
            return dict(zip((group.name for group in self.groups), passed, strict=True))

    def restore(self) -> None:
        """
        Undo every edit of the copy's tracked files.
        """
        subprocess.run(["git", "checkout", "-q", "--", "."], cwd=self.root, check=True)


@dataclass(frozen=True)
class Record:
    """
    What the recorded processes of a run did, with functions named as the catalogue does.
    """

    functions_by_test: Mapping[str, frozenset[str]]
    """
    The functions each test ran.
    """

    calls: frozenset[tuple[str, str]]
    """
    Every called function with the function that called it.
    """

    examples: Mapping[str, Mapping[str, str]]
    """
    The results of functions called with simple values, by the arguments as written.
    """

    @classmethod
    def read(cls, output: Path, names: FunctionNames) -> Record:
        """
        Gather the files the processes of a run wrote.

        :param output: The directory they wrote into.
        """
        functions_by_test: dict[str, set[str]] = {}
        calls: set[tuple[str, str]] = set()
        examples: dict[str, dict[str, str]] = {}
        for file in sorted(output.rglob("*.record.json")):
            record = json.loads(file.read_text(encoding="utf-8"))
            for test, functions in record["functions_by_test"].items():
                functions_by_test.setdefault(test, set()).update(
                    names.qualified(function) for function in functions
                )
            calls.update(
                (names.qualified(called), names.qualified(caller))
                for called, caller in record["calls"]
            )
            for function, results in record["examples"].items():
                examples.setdefault(names.qualified(function), {}).update(results)
        return cls(
            functions_by_test={
                test: frozenset(functions)
                for test, functions in functions_by_test.items()
            },
            calls=frozenset(calls),
            examples=examples,
        )


@dataclass(frozen=True)
class FunctionNames:
    """
    The catalogue's name of each function a process recorded by file and name.
    """

    root: Path
    """
    The root directory of the copy that was run.
    """

    modules: Mapping[str, str] = field(default_factory=dict)
    """
    The dotted path of each module by its file.
    """

    @classmethod
    def from_definitions(
        cls, root: Path, definitions: Iterable[Mapping[str, Any]]
    ) -> FunctionNames:
        """
        Name the functions of the modules a catalogue lists.
        """
        return cls(
            root=root,
            modules={
                definition["file"]: definition["qualified_name"]
                for definition in definitions
                if definition["kind"] == "module"
            },
        )

    def qualified(self, recorded: str) -> str:
        """
        The qualified name of a recorded function, its file kept where the catalogue does
        not list it.
        """
        file, _, name = recorded.partition("::")
        relative = file.removeprefix(f"{self.root}/")
        return f"{self.modules.get(relative, relative)}.{name}"


def install_recorder(python: Path) -> None:
    """
    Have every process of an environment load the recorder, whatever its search path.

    :param python: The environment's interpreter.
    """
    packages = Path(
        subprocess.run(
            [python, "-c", "import site; print(site.getsitepackages()[0])"],
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()
    )
    shutil.copy(TOOLS / "run_recorder.py", packages / "run_recorder.py")
    (packages / "run_recorder.pth").write_text(
        "import run_recorder\n", encoding="utf-8"
    )
