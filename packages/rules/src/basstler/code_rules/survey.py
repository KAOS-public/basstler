"""
Counts what the source checkers find in every Python file of a repository.
"""

from __future__ import annotations

import ast
import json
from collections import Counter
from dataclasses import asdict, dataclass
from functools import cached_property
from pathlib import Path

from basstler.code_rules.module_source import FunctionNode, ModuleSource
from basstler.code_rules.repository_source import RepositorySource
from basstler.code_rules.source_checker import SurveyedChecker
from basstler.text_file import TextFile

# %% what is found


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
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
                f"{self.per_thousand(count=found[rule_name], total=self.function_count)} per "
                f"thousand functions, "
                f"{self.per_thousand(count=found[rule_name], total=self.line_count)} per thousand "
                f"lines"
                for rule_name in self.rule_names
            ),
        ]
        return "\n".join(lines)

    @staticmethod
    def per_thousand(*, count: int, total: int) -> str:
        """
        :return: *count* per thousand of *total*, to two decimals.
        """
        return f"{1000 * count / max(total, 1):.2f}"

    def write_findings(self, *, path: Path) -> None:
        """
        :param path: The file to write, one finding a line as a JSON object.
        """
        TextFile(path=path).write(
            text="".join(
                f"{json.dumps(asdict(finding))}\n" for finding in self.findings
            )
        )


# %% the survey


@dataclass(frozen=True, kw_only=True)
class RepositorySurvey:
    """
    Runs source checkers over every line of every Python file git tracks in a directory.
    """

    directory: Path
    """
    The root of a git repository.
    """

    checkers: tuple[SurveyedChecker, ...]
    """
    The checkers to run.
    """

    def file_survey(self, *, module: ModuleSource) -> FileSurvey:
        """
        :param module: A Python file in :attr:`directory`.
        :return: What the checkers find in it.
        """
        return FileSurvey(
            line_count=len(module.text.splitlines()),
            function_count=sum(
                isinstance(node, FunctionNode) for node in ast.walk(module.tree)
            ),
            findings=tuple(
                SurveyFinding(
                    rule_name=checker.rule_name,
                    path=module.path.relative_to(self.directory).as_posix(),
                    first_line=violation.first_line,
                    last_line=violation.last_line,
                    description=violation.description,
                )
                for checker in self.checkers
                for violation in sorted(
                    checker.violations(path=module.path),
                    key=lambda violation: violation.first_line,
                )
            ),
        )

    def run(self) -> SurveyResult:
        """
        :return: What the checkers find.
        """
        RepositorySource.read_once.cache_clear()
        repository = RepositorySource.read_once(directory=self.directory)
        return SurveyResult(
            rule_names=tuple(checker.rule_name for checker in self.checkers),
            files=tuple(
                self.file_survey(module=module)
                for module in repository.modules.values()
            ),
            unparsed_paths=tuple(
                path.relative_to(self.directory) for path in repository.unparsed_paths
            ),
        )
