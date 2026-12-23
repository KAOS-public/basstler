"""
The ``basstler code-rules`` commands: checking code against the rules, fixing it, and
generating ``AGENTS.md`` from them.
"""

from __future__ import annotations

from itertools import batched
from pathlib import Path

from cyclopts import App
from cyclopts.types import ExistingFile, ExistingPath

from basstler.code_learning.checks import RepositoryRun
from basstler.code_learning.edits import CodeVersions
from basstler.code_learning.exceptions import (
    NothingLearnedError,
    UnpairedExampleError,
)
from basstler.code_learning.generalisation import LearnedRewrites
from basstler.code_learning.page import RulePlacesPage
from basstler.code_learning.rule_file import RuleFile, RuleSource
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules.checker import CheckerSuite, StagedLines
from basstler.code_rules.commands import CodeRulesCommand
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


@code_rules_app.command(name=CodeRulesCommand.LEARN)
def learn(*files: ExistingFile, commit: str | None = None) -> CodeRulesExitCode:
    """
    Print the rule that makes the corrections shown, as Python code to read, change and
    give to ``places``.

    :param files: A file before a correction, the same file after it, and so on for each
        further example.
    :param commit: A commit whose changes are examples as well.
    :raises UnpairedExampleError: If a file before has no file after.
    :raises NothingLearnedError: If the examples hold no correction to learn from.
    """
    if len(files) % 2:
        raise UnpairedExampleError(file_count=len(files))
    examples = [
        CodeVersions.from_paths(before=before, after=after)
        for before, after in batched(files, 2, strict=True)
    ]
    if commit is not None:
        git = GitCommandRunner(working_directory=Path.cwd())
        examples.extend(CodeVersions.all_from_commit(commit=commit, git=git))
    learned = LearnedRewrites.from_examples(examples=examples)
    if not learned.forms:
        raise NothingLearnedError(unexplained_count=len(learned.unexplained))
    source = RuleSource(
        rule=learned.rule,
        correction_count=sum(len(form.edits) for form in learned.forms),
    )
    logger.info(source.text)
    return CodeRulesExitCode.SUCCESS


@code_rules_app.command(name=CodeRulesCommand.PLACES)
def show_rule_places(
    rule: ExistingFile,
    paths: list[ExistingPath] | None = None,
    *,
    page: Path = Path("rule-places.html"),
    apply: bool = False,
) -> CodeRulesExitCode:
    """
    Write a page with every place a learned rule would change, before and after, those
    alike together.

    :param rule: A file ``learn`` printed. It is run, so give only one you have read.
    :param paths: The Python files to look in, every one git tracks when none are given.
    :param page: The page to write.
    :param apply: Also change the places, unless a changed file would not parse or use a
        name nothing defines.
    """
    tracked = GitCommandRunner(working_directory=Path.cwd()).run("ls-files", "*.py")
    run = RepositoryRun.from_paths(
        rule=RuleFile(path=rule).load(),
        paths=paths or [Path(path) for path in tracked.splitlines()],
    )
    places_page = RulePlacesPage(
        title=f"The places {rule.name} changes",
        rule_source=TextFile(path=rule).read(),
        run=run,
    )
    TextFile(path=page).write(text=places_page.render())
    logger.info(
        "%d place(s) to change, %d left to a person: %s",
        len(run.places),
        len(run.refused),
        page,
    )
    problems = run.problems()
    for problem in problems:
        logger.error(problem)
    if problems:
        return CodeRulesExitCode.CHANGES_NEEDED
    if apply:
        for change in run.changes:
            TextFile(path=change.path).write(text=change.after)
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
