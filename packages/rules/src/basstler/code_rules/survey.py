"""
Counts what the source checkers find in every Python file of a repository.
"""

from __future__ import annotations

import ast
import json
from collections import Counter
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import asdict, dataclass
from functools import cached_property
from multiprocessing import get_context
from pathlib import Path

from basstler.code_rules.checker import CheckedFile
from basstler.code_rules.module_source import FunctionNode, ModuleSource
from basstler.code_rules.source_checker import SourceChecker
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

# %% what is found


@dataclass(frozen=True)
class SurveyFinding:
    """
    One place in the repository that breaks a rule.
    """

    rule_name: str
    """
    The rule it breaks.
    """

    path: str
    """
    The file, relative to the surveyed directory.
    """

    first_line: int
    """
    The first line of the offending code, counting from one.
    """

    last_line: int
    """
    The last line of the offending code, counting from one.
    """

    description: str
    """
    What is wrong, naming the source text it is about.
    """


@dataclass(frozen=True)
class FileSurvey:
    """
    What the checkers find in one file.
    """

    line_count: int
    """
    How many lines the file has.
    """

    function_count: int
    """
    How many functions and methods it defines.
    """

    findings: tuple[SurveyFinding, ...]
    """
    What they find, rule by rule, top to bottom.
    """


# %% the counts


@dataclass(frozen=True)
class SurveyResult:
    """
    What the checkers find in a whole repository.
    """

    rule_names: tuple[str, ...]
    """
    The rules surveyed, those that find nothing included.
    """

    files: tuple[FileSurvey, ...]
    """
    Each file read.
    """

    unparsed_paths: tuple[Path, ...]
    """
    The files that are not valid Python, and so were not checked.
    """

    @property
    def line_count(self) -> int:
        """
        How many lines the files read have together.
        """
        return sum(file.line_count for file in self.files)

    @property
    def function_count(self) -> int:
        """
        How many functions the files read define together.
        """
        return sum(file.function_count for file in self.files)

    @cached_property
    def findings(self) -> tuple[SurveyFinding, ...]:
        """
        Every finding, grouped by rule, then in file order.
        """
        return tuple(
            sorted(
                (finding for file in self.files for finding in file.findings),
                key=lambda finding: self.rule_names.index(finding.rule_name),
            )
        )

    def render(self) -> str:
        """
        :return: The counts, one line per rule below what was read.
        """
        found = Counter(finding.rule_name for finding in self.findings)
        lines = [
            f"{len(self.files)} files read, {self.line_count} lines, "
            f"{self.function_count} functions",
            *(f"not valid Python, skipped: {path}" for path in self.unparsed_paths),
            *(
                f"{rule_name}: {found[rule_name]} hits, "
                f"{self.per_thousand(found[rule_name], self.function_count)} per "
                f"thousand functions, "
                f"{self.per_thousand(found[rule_name], self.line_count)} per thousand "
                f"lines"
                for rule_name in self.rule_names
            ),
        ]
        return "\n".join(lines)

    @staticmethod
    def per_thousand(count: int, total: int) -> str:
        """
        :return: *count* per thousand of *total*, to two decimals.
        """
        return f"{1000 * count / max(total, 1):.2f}"

    def write_findings(self, path: Path) -> None:
        """
        :param path: The file to write, one finding a line as a JSON object.
        """
        TextFile(path).write(
            "".join(f"{json.dumps(asdict(finding))}\n" for finding in self.findings)
        )


# %% the survey


@dataclass(frozen=True)
class RepositorySurvey:
    """
    Runs source checkers over every line of every Python file git tracks in a directory.
    """

    directory: Path
    """
    The directory, in any git repository.
    """

    checkers: tuple[SourceChecker, ...]
    """
    The checkers to run.
    """

    @property
    def paths(self) -> list[Path]:
        """
        The tracked Python files, links to other files left out.
        """
        listed = GitCommandRunner(self.directory).run(
            "ls-files", "-z", CheckedFile.PYTHON_SOURCE
        )
        paths = [self.directory / name for name in listed.split("\0") if name]
        return [path for path in paths if path.is_file() and not path.is_symlink()]

    def file_survey(self, path: Path) -> FileSurvey:
        """
        :param path: A Python file in :attr:`directory`.
        :return: What the checkers find in it.
        :raises SyntaxError: If the file is not valid Python.
        :raises UnicodeDecodeError: If the file is not UTF-8.
        """
        module = ModuleSource(path)
        return FileSurvey(
            len(module.text.splitlines()),
            sum(isinstance(node, FunctionNode) for node in ast.walk(module.tree)),
            tuple(
                SurveyFinding(
                    checker.rule_name,
                    path.relative_to(self.directory).as_posix(),
                    violation.first_line,
                    violation.last_line,
                    violation.description,
                )
                for checker in self.checkers
                for violation in sorted(
                    checker.violations_of_module(module),
                    key=lambda violation: violation.first_line,
                )
            ),
        )

    def run(self) -> SurveyResult:
        """
        :return: What the checkers find, each file read in one of several processes.
        """
        surveys: dict[Path, Future[FileSurvey]] = {}
        with ProcessPoolExecutor(mp_context=get_context("spawn")) as executor:
            for path in self.paths:
                surveys[path] = executor.submit(self.file_survey, path)
        unparsed = tuple(
            path
            for path, survey in surveys.items()
            if isinstance(survey.exception(), SyntaxError | UnicodeDecodeError)
        )
        return SurveyResult(
            tuple(checker.rule_name for checker in self.checkers),
            tuple(
                survey.result()
                for path, survey in surveys.items()
                if path not in unparsed
            ),
            tuple(path.relative_to(self.directory) for path in unparsed),
        )
