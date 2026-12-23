"""
The ``basstler code-rules`` commands: checking code against the rules, fixing it, and
generating ``AGENTS.md`` from them.
"""

from __future__ import annotations

from pathlib import Path

from cyclopts import App
from cyclopts.types import ExistingPath

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.checker import CheckerSuite, StagedLines
from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.debt.baseline import BaselineFile
from basstler.code_rules.debt.comparison import CommitScan, DebtComparison
from basstler.code_rules.debt.history import DebtHistory
from basstler.code_rules.debt.page import DebtHistoryPage
from basstler.code_rules.debt.record import DebtRecordFile
from basstler.code_rules.debt.report import DebtReport, TouchedDefinitions
from basstler.code_rules.debt.scan import RuleChecks
from basstler.code_rules.fixes import SourceFixer
from basstler.code_rules.instructions import AgentsInstructions
from basstler.code_rules.package_boundaries import (
    PackageAtCommit,
    PackageBoundaryChecker,
)
from basstler.code_rules.ruleset import ProjectCodeRules
from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.code_rules.locations import CodeRulesProjectLocation
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""


NO_LINE_CHECKED_MESSAGE = (
    "No line was checked: stage the change, or give --all-lines with the Python or "
    "pyproject.toml files to check."
)
"""
What ``check`` prints when it found no line to check.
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


@code_rules_app.command(name=CodeRulesCommand.CHECK)
def check(
    paths: list[ExistingPath] | None = None, *, all_lines: bool = False
) -> CodeRulesExitCode:
    """
    Report the code in *paths* that breaks a rule a checker enforces.

    :param paths: The Python files and ``pyproject.toml`` files to check, the files the
        staged change touches when none are given.
    :param all_lines: Check every line of each file, not only those the staged change
        touches; *paths* still decides which files are checked.
    """
    staged = StagedLines(git=GitCommandRunner(working_directory=Path.cwd()))
    checker_suite = CheckerSuite(
        checkers=ProjectCodeRules.from_project(project_root=Path.cwd()).checkers,
        staged=None if all_lines else staged,
    )
    checked_paths = paths or staged.files
    if not checker_suite.has_lines_to_check(paths=checked_paths):
        logger.info(NO_LINE_CHECKED_MESSAGE)
    violations = checker_suite.violations(paths=checked_paths)
    for violation in violations:
        logger.error(violation.render())
    if violations:
        return CodeRulesExitCode.CHANGES_NEEDED
    return CodeRulesExitCode.SUCCESS


@code_rules_app.command(name=CodeRulesCommand.FIX)
def fix(paths: list[Path] | None = None) -> CodeRulesExitCode:
    """
    Rewrite each file in *paths* that breaks a rule with a fix, applying the fix to
    every place that breaks it; a file is written only once every file is fixed.

    :param paths: The Python files to fix.
    """
    fixer = SourceFixer(
        checkers=ProjectCodeRules.from_project(project_root=Path.cwd()).fixable_checkers
    )
    fixed_sources = {
        source_file: fixer.fix_module(source_file=source_file).result.code
        for source_file in (EditablePythonSourceFile(path=path) for path in paths or [])
    }
    changed = {
        source_file: source
        for source_file, source in fixed_sources.items()
        if source != source_file.read()
    }
    for source_file, source in changed.items():
        source_file.write(text=source)
        logger.info("Fixed %s", source_file.path)
    if changed:
        return CodeRulesExitCode.CHANGES_NEEDED
    return CodeRulesExitCode.SUCCESS


@code_rules_app.command(name=CodeRulesCommand.NEW_CROSSINGS)
def report_new_crossings(base_commit: str) -> CodeRulesExitCode:
    """
    Report each boundary crossing of the package that *base_commit* does not have.

    The base is read under the package map its own distributions declare, so a
    crossing only a change of a distribution's metadata creates is new as well; a module
    moved since keeps the base's crossings.

    :param base_commit: The commit the checked out package is compared with.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    checker = PackageBoundaryChecker()
    with PackageAtCommit(
        git=git, commit=base_commit, workspace_root=checker.workspace.root
    ) as base_checker:
        if base_checker is None:
            logger.info(
                "%s holds no workspace of distributions, so nothing is compared",
                base_commit,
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


@code_rules_app.command(name=CodeRulesCommand.DEBT)
def report_debt(
    base: str,
    head: str,
    *,
    touched: TouchedDefinitions = TouchedDefinitions.ADVICE,
) -> CodeRulesExitCode:
    """
    Report per rule the violations the change from *base* to *head* adds, removes and
    leaves in the functions and classes it modifies; fail on the ones it adds.

    :param base: The commit the change starts from.
    :param head: The commit the change ends at.
    :param touched: Whether what is left in a modified definition only advises or
        fails as well.
    """
    report = DebtReport(
        comparison=DebtComparison.from_commits(
            git=GitCommandRunner(working_directory=Path.cwd()),
            base=base,
            head=head,
            checks=RuleChecks.from_project(project_root=Path.cwd()),
        ),
        touched=touched,
    )
    for line in report.lines():
        logger.info(line)
    return (
        CodeRulesExitCode.SUCCESS if report.passes else CodeRulesExitCode.CHANGES_NEEDED
    )


@code_rules_app.command(name=CodeRulesCommand.DEBT_BASELINE)
def print_debt_baseline(commit: str) -> CodeRulesExitCode:
    """
    Print the baseline file of *commit*: its violations per rule and package.

    :param commit: The commit counted, every file of it.
    """
    violations = CommitScan(
        git=GitCommandRunner(working_directory=Path.cwd()),
        commit=commit,
        checks=RuleChecks.from_project(project_root=Path.cwd()),
    ).violations()
    logger.info(BaselineFile.from_violations(violations=violations).text)
    return CodeRulesExitCode.SUCCESS


@code_rules_app.command(name=CodeRulesCommand.DEBT_HISTORY)
def write_debt_history(
    page: Path,
    *,
    records: Path,
    branch: str = "HEAD",
    introduction: ExistingPath | None = None,
) -> CodeRulesExitCode:
    """
    Write one HTML page with the debt of each rule over a branch's history, and the pull
    requests that raised it or cut it.

    :param page: The page to write.
    :param records: What each commit did, one a line; the commits it lacks are compared
        and added to it, which takes seconds each.
    :param branch: The branch or commit whose first-parent history is shown.
    :param introduction: A text file shown above the curves, a paragraph a line.
    """
    history = DebtHistory(
        git=GitCommandRunner(working_directory=Path.cwd()),
        checks=RuleChecks.from_project(project_root=Path.cwd()),
    )
    TextFile(path=page).write(
        text=DebtHistoryPage(
            records=history.extend(
                record_file=DebtRecordFile(path=records), branch=branch
            ),
            introduction=()
            if introduction is None
            else tuple(TextFile(path=introduction).read().splitlines()),
        ).render()
    )
    logger.info("Wrote %s", page)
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
