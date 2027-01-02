"""
Checks the shell scripts a change touches with shellcheck, which only the development
tools install.
"""

from __future__ import annotations

import json
import subprocess
import sysconfig
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, override

from cyclopts import App
from pydantic import Field

from basstler.class_property import classproperty
from basstler.code_rules.changed_lines import LinesChangedSince
from basstler.code_rules.checker import (
    CheckedFile,
    CheckerSuite,
    CodeRuleChecker,
    CodeRuleViolation,
)
from basstler.code_rules.command_line import CodeRulesExitCode
from basstler.code_rules.exceptions import ShellcheckFailed
from basstler.code_rules.ruleset import ProjectFiles
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_reference import SymbolicReference
from basstler.json_model import ValidatedJSONModel
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import UTF_8

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% shellcheck's command line


class ShellcheckArgument(StrEnum):
    """
    The words shellcheck is run with.
    """

    IGNORE_CONFIGURATION = "--norc"
    """
    Read no configuration file, so that every machine finds the same.
    """

    WARNINGS_AND_ERRORS = "--severity=warning"
    """
    Leave out remarks and matters of style, and with them SC1091: it says that a sourced
    file was not read, often one whose path is known only when the code runs.
    """

    JSON = "--format=json"
    """
    Print the findings as a JSON list.
    """

    EXCLUDE = "--exclude"
    """
    Leave out the warnings whose comma-separated codes follow.
    """

    PATHS_FOLLOW = "--"
    """
    Read every following argument as a path, never as an option.
    """


class ShellcheckWarningLeftOut(StrEnum):
    """
    The warnings that are not reported though they are severe enough, each with the
    reason.
    """

    UNUSED_VARIABLE = "SC2034"
    """
    A script is checked on its own, and the scripts here source one another: a variable
    that one sets and another reads looks unused.
    """


class ShellcheckFinding(ValidatedJSONModel):
    """
    One finding of shellcheck's JSON output.
    """

    line: int
    """
    The first line of the offending code, counting from one.
    """

    end_line: Annotated[int, Field(alias="endLine")]
    """
    Its last line.
    """

    code: int
    """
    The number of the warning, without the letters before it.
    """

    message: str
    """
    What is wrong, in shellcheck's words.
    """


# %% the check


@dataclass(frozen=True, kw_only=True)
class ShellScriptChecker(CodeRuleChecker):
    """
    Finds what shellcheck warns of in a shell script, apart from the warnings in
    :class:`ShellcheckWarningLeftOut`.
    """

    @classproperty
    @override
    def checked_file(cls) -> CheckedFile:
        """
        Shell scripts, where :meth:`CodeRuleChecker.checked_file` reads Python.
        """
        return CheckedFile.SHELL_SCRIPT

    @classproperty
    def program(cls) -> Path:
        """
        The shellcheck installed beside the running interpreter, never another one that
        ``PATH`` names.
        """
        suffix = sysconfig.get_config_var("EXE")
        return Path(sysconfig.get_path("scripts")) / f"shellcheck{suffix}"

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        """
        :raises ShellcheckFailed: If shellcheck exits with an error.
        """
        result = subprocess.run(
            [
                self.program,
                ShellcheckArgument.IGNORE_CONFIGURATION,
                ShellcheckArgument.WARNINGS_AND_ERRORS,
                ShellcheckArgument.JSON,
                ShellcheckArgument.EXCLUDE,
                ",".join(ShellcheckWarningLeftOut),
                ShellcheckArgument.PATHS_FOLLOW,
                path,
            ],
            capture_output=True,
            encoding=UTF_8,
        )
        if result.stderr:
            raise ShellcheckFailed(path=path, standard_error=result.stderr)
        for data in json.loads(result.stdout):
            finding = ShellcheckFinding.from_json(data=data)
            yield CodeRuleViolation(
                path=path,
                first_line=finding.line,
                last_line=finding.end_line,
                description=f"{finding.message} (shellcheck SC{finding.code})",
            )


# %% the command

app = App(help=__doc__)
"""
The command.
"""


@app.default
def check_shell_scripts(*, since: str = SymbolicReference.HEAD) -> CodeRulesExitCode:
    """
    Report what shellcheck warns of in the lines of shell scripts the working tree
    changes since a revision. Files a project excludes are left out.

    :param since: The git revision the change started from.
    """
    change = LinesChangedSince(
        git=GitCommandRunner(working_directory=Path.cwd()),
        revision=UnresolvedRevision(expression=since),
    )
    suite = CheckerSuite(checkers=(ShellScriptChecker(),), changed_lines=change)
    violations = [
        violation
        for project in ProjectFiles.group_by_project(paths=change.files)
        for violation in suite.violations(paths=project.paths)
    ]
    for violation in violations:
        logger.error(violation.render())
    if violations:
        return CodeRulesExitCode.CHANGES_NEEDED
    return CodeRulesExitCode.SUCCESS


if __name__ == "__main__":
    app()
