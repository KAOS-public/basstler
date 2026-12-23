"""
Which of a project's functions its tests run, and the finder of those none runs.
"""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import override

from basstler.locations import INSTALLED_PACKAGE, ShippedPath
from basstler.text_file import TextFile
from basstler.work_finding.finding import Finding, WorkFinder
from basstler.work_finding.project_source import Definition, ProjectSource

# %% the record


class RecorderVariable(StrEnum):
    """
    The environment variables the recorder reads in every process.
    """

    RECORD_DIRECTORY = "BASSTLER_FUNCTION_RUNS"
    """
    The directory each process writes its record to.
    """

    PROJECT_ROOT = "BASSTLER_FUNCTION_RUNS_ROOT"
    """
    The directory whose functions are recorded.
    """

    MODULE_SEARCH_PATH = "PYTHONPATH"
    """
    Where Python looks for the recorder.
    """


@dataclass(frozen=True, kw_only=True)
class FunctionRuns:
    """
    The functions that ran while a project's tests were recorded.
    """

    directory: Path
    """
    The directory holding one file per recorded process, each line naming a function's
    file and qualified name.
    """

    @cached_property
    def functions(self) -> frozenset[tuple[str, str]]:
        """
        The file, relative to the project's root, and qualified name of each function
        that ran.
        """
        return frozenset(
            (path, qualified_name)
            for record in self.directory.glob("*.tsv")
            for line in TextFile(path=record).read().splitlines()
            for path, _, qualified_name in [line.partition("\t")]
        )

    def record_tests(self, *, root: Path, test_arguments: Sequence[str]) -> int:
        """
        Run a project's tests, adding the functions they run to :attr:`directory`.

        :param root: The project's root directory.
        :param test_arguments: What pytest is given.
        :return: pytest's exit status.
        """
        self.directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as recorder_directory:
            shutil.copyfile(
                INSTALLED_PACKAGE.shipped(
                    path=ShippedPath.TEMPLATES / "function_run_recorder.py"
                ),
                Path(recorder_directory) / "sitecustomize.py",
            )
            finished = subprocess.run(
                [sys.executable, "-m", "pytest", *test_arguments],
                cwd=root,
                env={
                    **os.environ,
                    RecorderVariable.RECORD_DIRECTORY: os.fspath(
                        self.directory.resolve()
                    ),
                    RecorderVariable.PROJECT_ROOT: os.fspath(root.resolve()),
                    RecorderVariable.MODULE_SEARCH_PATH: os.pathsep.join(
                        [recorder_directory, *self.module_search_path()]
                    ),
                },
            )
        return finished.returncode

    @staticmethod
    def module_search_path() -> list[str]:
        """
        :return: What the environment already adds to where Python looks for modules.
        """
        return [
            directory
            for directory in os.environ.get(
                RecorderVariable.MODULE_SEARCH_PATH, ""
            ).split(os.pathsep)
            if directory
        ]


# %% the finder


@dataclass(frozen=True, kw_only=True)
class UntestedFunctionFinder(WorkFinder):
    """
    Finds the functions that did not run while the tests were recorded, so no test can
    notice what they do.
    """

    runs: FunctionRuns
    """
    What ran while the tests were recorded.
    """

    minimum_statement_count: int = 2
    """
    The fewest statements a function's body holds to be worth a test of its own.
    """

    @override
    def findings(self, *, project: ProjectSource) -> Iterator[Finding]:
        for definition in project.definitions:
            if not isinstance(definition.node, ast.FunctionDef):
                continue
            place = (definition.path.as_posix(), definition.qualified_name)
            if place in self.runs.functions or not self.needs_a_test(
                definition=definition
            ):
                continue
            yield Finding(
                finder_name=self.finder_name,
                path=definition.path,
                subject=definition.qualified_name,
                line=definition.node.lineno,
                task=f"Test `{definition.qualified_name}`, which no test runs",
                evidence=(
                    f"`{definition.qualified_name}` did not start once while the "
                    "tests ran, so they pass whatever it does"
                ),
            )

    def needs_a_test(self, *, definition: Definition) -> bool:
        """
        :param definition: A function no test runs.
        :return: Whether it does enough to be wrong.
        """
        statement_count = sum(
            isinstance(node, ast.stmt)
            for statement in definition.statements
            for node in ast.walk(statement)
        )
        return statement_count >= self.minimum_statement_count
