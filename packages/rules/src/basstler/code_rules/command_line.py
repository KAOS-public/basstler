"""
The ``basstler code-rules`` commands: checking code against the rules, fixing it,
generating ``AGENTS.md`` from them, and listing changes to what judges a change.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Annotated

from cyclopts import App, Group, Parameter
from cyclopts.types import ExistingPath
from cyclopts.validators import MutuallyExclusive

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.changed_lines import LinesChangedSince, StagedLines
from basstler.code_rules.checker import (
    CheckerSuite,
)
from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.exceptions import FixDoesNotConvergeError
from basstler.code_rules.fixes import SourceFixer
from basstler.code_rules.instructions import AgentsInstructions
from basstler.code_rules.locations import CodeRulesProjectLocation
from basstler.code_rules.package_boundaries import (
    PackageAtCommit,
    PackageBoundaryChecker,
)
from basstler.code_rules.protected_changes import ProtectedChangeDetector
from basstler.code_rules.ruleset import ProjectFiles
from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""


class CheckNotice(StrEnum):
    """
    What ``check`` prints besides the violations it found.
    """

    NO_LINE_CHECKED = (
        "No line was checked: stage the change, name the revision it started from with "
        "--since, or give --all-lines with the Python or pyproject.toml files to check."
    )
    """
    There was no line to check.
    """

    MOVED_VIOLATIONS_LEFT_OUT = (
        "Violations not reported in functions and classes the change only moves: %d. "
        "--all-lines reports them."
    )
    """
    Code that was moved breaks rules, followed by how often.
    """


class CodeRulesExitCode(ExitCode):
    """
    What a ``basstler code-rules`` command's exit status tells pre-commit.
    """

    SUCCESS = 0
    """
    Nothing had to change.
    """

    CHANGES_NEEDED = 1
    """
    Code breaks a rule, a boundary crossing is new, or ``AGENTS.md`` was rewritten or
    is out of date.
    """

    PROTECTED_CHANGES = 3
    """
    The change touches a file meant to judge it. A revision that cannot be read raises
    instead, so the command ends as a failure.
    """


code_rules_app = App(
    name=CodeRulesCommand.group,
    help=(
        "Check code against the repository's rules, fix it, and generate AGENTS.md "
        "from them."
    ),
)
"""
The ``code-rules`` command group.
"""


checked_lines = Group("Checked lines", validator=MutuallyExclusive())
"""
Which lines of the files are checked, at most one choice of them.
"""


@code_rules_app.command(name=CodeRulesCommand.CHECK)
def check(
    paths: tuple[ExistingPath, ...] = (),
    *,
    all_lines: Annotated[bool, Parameter(group=checked_lines)] = False,
    since: Annotated[str | None, Parameter(group=checked_lines)] = None,
) -> CodeRulesExitCode:
    """
    Report the code in *paths* that breaks a rule a checker enforces and the project
    holding it chose. Files a project excludes are left out. A function or class that the
    change moves within its project without altering it is not reported, only counted.

    :param paths: The Python files and ``pyproject.toml`` files to check, the files the
        checked change touches when none are given.
    :param all_lines: Check every line of each file, not only those the staged change
        touches; *paths* still decides which files are checked.
    :param since: Check the lines the working tree changes since this git revision,
        staged or not, instead of those the staged change touches.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    change = (
        StagedLines(git=git)
        if since is None
        else LinesChangedSince(git=git, revision=UnresolvedRevision(expression=since))
    )
    suites = {
        project: CheckerSuite(
            checkers=project.code_rules.checkers,
            changed_lines=None if all_lines else change,
        )
        for project in ProjectFiles.group_by_project(paths=paths or change.files)
    }
    if not any(
        suite.has_lines_to_check(paths=project.paths)
        for project, suite in suites.items()
    ):
        logger.info(CheckNotice.NO_LINE_CHECKED)
    exit_code = CodeRulesExitCode.SUCCESS
    for project, suite in suites.items():
        if report_violations(project=project, suite=suite):
            exit_code = CodeRulesExitCode.CHANGES_NEEDED
    return exit_code


def report_violations(*, project: ProjectFiles, suite: CheckerSuite) -> bool:
    """
    Print the violations in a project's files, and how many were left out.

    :param project: The project, with the files to check.
    :param suite: The checkers of the rules it chose.
    :return: Whether any violation was printed.
    """
    touched_violations = suite.touched_violations(paths=project.paths)
    violations = suite.leave_out_moved(violations=touched_violations)
    for violation in violations:
        logger.error(violation.render())
    notice = project.unchosen_rules_notice(found_violations=bool(violations))
    if notice:
        logger.warning(notice)
    moved_count = len(touched_violations) - len(violations)
    if moved_count:
        logger.info(CheckNotice.MOVED_VIOLATIONS_LEFT_OUT, moved_count)
    return bool(violations)


@code_rules_app.command(name=CodeRulesCommand.FIX)
def fix(paths: tuple[Path, ...] = ()) -> CodeRulesExitCode:
    """
    Rewrite each file in *paths* that breaks a rule with a fix its project chose,
    applying the fix to every place that breaks it; a file whose fixes do not come to an
    end is named and left as it is.

    :param paths: The Python files to fix.
    """
    module_fixes = {
        project: {
            source_file: SourceFixer(
                checkers=project.code_rules.fixable_checkers
            ).attempt_module(source_file=source_file)
            for source_file in (
                EditablePythonSourceFile(path=path) for path in project.paths
            )
        }
        for project in ProjectFiles.group_by_project(paths=paths)
    }
    exit_code = CodeRulesExitCode.SUCCESS
    for project, fixes_by_file in module_fixes.items():
        found_violations = False
        for source_file, module_fix in fixes_by_file.items():
            source = module_fix.applied.result.code
            if module_fix.unsettled_lines:
                found_violations = True
                logger.error(
                    "Left %s as it is: %s",
                    source_file.path.as_posix(),
                    FixDoesNotConvergeError(lines=module_fix.unsettled_lines),
                )
            elif source != source_file.read():
                found_violations = True
                source_file.write(text=source)
                logger.info("Fixed %s", source_file.path)
        notice = project.unchosen_rules_notice(found_violations=found_violations)
        if notice:
            logger.warning(notice)
        if found_violations:
            exit_code = CodeRulesExitCode.CHANGES_NEEDED
    return exit_code


@code_rules_app.command(name=CodeRulesCommand.NEW_CROSSINGS)
def report_new_crossings(base: str) -> CodeRulesExitCode:
    """
    Report each boundary crossing of the package that *base* does not have.

    The base is read under the package map its own distributions declare, so a
    crossing only a change of a distribution's metadata creates is new as well; a module
    moved since keeps the base's crossings.

    :param base: The branch or commit the checked out package is compared with.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    base_commit = git.commit_at(revision=UnresolvedRevision(expression=base))
    checker = PackageBoundaryChecker()
    with PackageAtCommit(
        git=git, commit=base_commit, workspace_root=checker.workspace.root
    ) as base_checker:
        if base_checker is None:
            logger.info(
                "%s holds no workspace of distributions, so nothing is compared",
                base,
            )
            return CodeRulesExitCode.SUCCESS
        base_crossings = base_checker.package_crossings()
    renames = checker.module_renames(git=git, base_commit=base_commit)
    added = checker.package_crossings().added_since(
        base=base_crossings.renamed(renames=renames)
    )
    for crossing in added:
        logger.error(crossing.new_import_message())
    if added:
        return CodeRulesExitCode.CHANGES_NEEDED
    return CodeRulesExitCode.SUCCESS


@code_rules_app.command(name=CodeRulesCommand.PROTECTED_CHANGES)
def report_protected_changes(base: str, head: str) -> CodeRulesExitCode:
    """
    List the existing tests, CI files, linter settings, code rules, agent instructions,
    ``pyproject.toml`` and ``uv.lock`` that *head* changes since its merge base with
    *base*. Nothing is written.

    :param base: The branch or commit the change is meant to go into.
    :param head: The branch or commit carrying the change.
    """
    changes = tuple(
        ProtectedChangeDetector.from_revisions(
            git=GitCommandRunner(working_directory=Path.cwd()),
            base=UnresolvedRevision(expression=base),
            head=UnresolvedRevision(expression=head),
        ).find_changes()
    )
    for change in changes:
        logger.info(change.render())
    if changes:
        return CodeRulesExitCode.PROTECTED_CHANGES
    return CodeRulesExitCode.SUCCESS


@code_rules_app.command(name=CodeRulesCommand.AGENTS_MD)
def generate_agents_instructions(*, verify: bool = False) -> CodeRulesExitCode:
    """
    Write the current directory's ``AGENTS.md`` from the rules.

    :param verify: Only report whether the file is current, writing nothing.
    """
    instructions = AgentsInstructions.from_repository(repository_root=Path.cwd())
    if instructions.is_current():
        return CodeRulesExitCode.SUCCESS
    if verify:
        logger.error(
            "%s is out of date; run `%s`.",
            CodeRulesProjectLocation.AGENTS_INSTRUCTIONS,
            CodeRulesCommand.AGENTS_MD.invocation,
        )
        return CodeRulesExitCode.CHANGES_NEEDED
    instructions.write()
    logger.info("Wrote %s", CodeRulesProjectLocation.AGENTS_INSTRUCTIONS)
    return CodeRulesExitCode.CHANGES_NEEDED
