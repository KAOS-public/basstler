"""
Tests for the ``basstler code-rules`` commands.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from basstler.code_rules.command_line import (
    CheckNotice,
    CodeRulesExitCode,
    check,
    code_rules_app,
    fix,
    generate_agents_instructions,
    report_new_crossings,
)
from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.instructions import AgentsInstructions
from basstler.code_rules.locale_encoding import LocaleEncodingChecker
from basstler.code_rules.package_boundaries import PackageAtCommit
from basstler.code_rules.ruleset import ProjectCodeRules
from basstler.code_rules.text_file_usage import TextFileChecker
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.text_file import TextFile
from basstler_testing.code_rules.fix_example import FixExample
from basstler_testing.constants.paths import (
    CodeModificationSnippet,
    DocstringSnippet,
    PatternSnippet,
    ProjectToFix,
    ProseSnippet,
    RuleFixExampleFile,
)
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree

from .new_repository_file import NewRepositoryFile
from .test_fixes import PrintCallChecker

# %% checking


def test_checking_fails_when_code_breaks_a_rule(tmp_path):
    """
    An overlong comment block breaks a checked rule.
    """
    path = Path(shutil.copyfile(ProseSnippet.COMMENT_BLOCKS, tmp_path / "module.py"))

    assert check([path], all_lines=True) == (CodeRulesExitCode.CHANGES_NEEDED)


def test_checking_passes_when_nothing_breaks_a_rule():
    """
    A documented module with short docstrings breaks no checked rule.
    """
    assert check([DocstringSnippet.DOCUMENTED_MODULE], all_lines=True) == (
        CodeRulesExitCode.SUCCESS
    )


def test_checking_without_paths_checks_the_staged_files(tmp_path, monkeypatch):
    """
    A staged module holding a pattern written as text fails the check run with no paths.
    """
    NewRepositoryFile(source=PatternSnippet.HAND_WRITTEN).stage_into(directory=tmp_path)
    monkeypatch.chdir(tmp_path)

    assert check() == CodeRulesExitCode.CHANGES_NEEDED


def test_checking_a_path_that_does_not_exist_fails_naming_it(
    tmp_path, monkeypatch, capsys
):
    """
    A commit given where a path is meant is refused.
    """
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit) as refusal:
        code_rules_app([CodeRulesCommand.CHECK, "main"])

    assert refusal.value.code != CodeRulesExitCode.SUCCESS
    assert "main" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "files_given"),
    [("module.py", True), ("module.py", False), ("notes.txt", True)],
    ids=["file with nothing staged", "nothing staged", "file no checker reads"],
)
def test_checking_says_when_no_line_was_looked_at(
    name, files_given, tmp_path, monkeypatch, capsys
):
    """
    A run that looked at no line says so, and still succeeds.
    """
    path = NewRepositoryFile(
        source=DocstringSnippet.DOCUMENTED_MODULE, name=name
    ).commit_into(directory=tmp_path)
    monkeypatch.chdir(tmp_path)

    assert check((path,) if files_given else ()) == CodeRulesExitCode.SUCCESS
    assert capsys.readouterr().out == f"{CheckNotice.NO_LINE_CHECKED}\n"


@pytest.mark.parametrize("all_lines", [True, False])
def test_checking_prints_nothing_when_clean_lines_were_looked_at(
    all_lines, tmp_path, monkeypatch, capsys
):
    """
    A staged module breaking no rule passes without a word.
    """
    path = NewRepositoryFile(source=DocstringSnippet.DOCUMENTED_MODULE).stage_into(
        directory=tmp_path
    )
    monkeypatch.chdir(tmp_path)

    assert check([path], all_lines=all_lines) == CodeRulesExitCode.SUCCESS
    assert capsys.readouterr().out == ""


def test_checking_since_a_revision_checks_the_files_changed_since(
    tmp_path, monkeypatch
):
    """
    A module added after the revision fails the check run with no paths, though nothing
    is staged.
    """
    monkeypatch.chdir(tmp_path)
    NewRepositoryFile(source=DocstringSnippet.DOCUMENTED_MODULE).commit_into(
        directory=tmp_path
    )
    git = GitCommandRunner(working_directory=tmp_path)
    shutil.copyfile(PatternSnippet.HAND_WRITTEN, tmp_path / "added.py")
    git.run(GitSubcommand.ADD, "added.py")
    git.run(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.MESSAGE,
        "Add a module breaking a rule",
    )

    assert check(since=f"{SymbolicReference.HEAD}^") == CodeRulesExitCode.CHANGES_NEEDED
    assert check(since=SymbolicReference.HEAD) == CodeRulesExitCode.SUCCESS


def test_checking_every_line_and_those_since_a_revision_is_refused(
    tmp_path, monkeypatch
):
    """
    Only one choice of lines can be meant.
    """
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit) as refusal:
        code_rules_app(
            [CodeRulesCommand.CHECK, "--all-lines", "--since", SymbolicReference.HEAD]
        )

    assert refusal.value.code != CodeRulesExitCode.SUCCESS


# %% fixing


@pytest.fixture
def example() -> FixExample:
    """
    :return: The example of the fix to a subprocess decoding its output as UTF-8, which
        no other rule's fix changes.
    """
    return next(
        example
        for example in FixExample.all_of(checker=LocaleEncodingChecker())
        if example.directory.name == "subprocess-text-switch"
    )


def test_fixing_rewrites_a_file_breaking_a_rule_as_its_fix_does(example, tmp_path):
    """
    A file breaking a rule with a fix is rewritten as the fixed code, and the command
    reports the change.
    """
    source = tmp_path / example.before.name
    source.write_text(example.before.read_text(encoding="utf-8"), encoding="utf-8")

    assert fix([source]) == CodeRulesExitCode.CHANGES_NEEDED
    assert source.read_text(encoding="utf-8") == example.after.read_text(
        encoding="utf-8"
    )


def test_fixing_a_file_breaking_no_rule_writes_nothing(example, tmp_path):
    """
    A file that is already fixed is left as it is.
    """
    source = tmp_path / example.after.name
    source.write_text(example.after.read_text(encoding="utf-8"), encoding="utf-8")

    assert fix([source]) == CodeRulesExitCode.SUCCESS
    assert source.read_text(encoding="utf-8") == example.after.read_text(
        encoding="utf-8"
    )


def test_a_file_whose_fix_does_not_end_is_named_and_the_others_are_fixed(
    example, tmp_path, monkeypatch, capsys
):
    """
    The file is left as it is, and does not keep the others from being written.
    """
    monkeypatch.setattr(
        ProjectCodeRules,
        "fixable_checkers",
        (LocaleEncodingChecker(), PrintCallChecker()),
    )
    endless = TextFile(path=tmp_path / CodeModificationSnippet.PRINT_CALL.name)
    shutil.copyfile(CodeModificationSnippet.PRINT_CALL, endless.path)
    source = TextFile(path=tmp_path / example.before.name)
    shutil.copyfile(example.before, source.path)

    assert fix([endless.path, source.path]) == CodeRulesExitCode.CHANGES_NEEDED
    assert endless.path.as_posix() in capsys.readouterr().err
    assert endless.read() == TextFile(path=CodeModificationSnippet.PRINT_CALL).read()
    assert source.read() == TextFile(path=example.after).read()


# %% fixing another project's code


@pytest.mark.parametrize(
    "project",
    [
        ProjectToFix.WITHOUT_BASSTLER,
        ProjectToFix.DEVELOPING_WITH_BASSTLER,
        ProjectToFix.REQUIRING_BASSTLER,
    ],
    ids=lambda project: project.name,
)
def test_fixing_imports_basstler_only_where_the_project_requires_it(project, tmp_path):
    """
    A fix writing one of basstler's own classes is made only in a project that requires
    basstler; every other fix is made in each.
    """
    shutil.copytree(project, tmp_path, dirs_exist_ok=True)
    source = TextFile(path=tmp_path / RuleFixExampleFile.BEFORE)

    assert fix([source.path]) == CodeRulesExitCode.CHANGES_NEEDED
    assert source.read() == TextFile(path=project / RuleFixExampleFile.AFTER).read()


def test_fixing_goes_on_where_one_fix_leaves_a_place_for_another(tmp_path):
    """
    Text read without an encoding is first given one and then read as a text file, which
    is one place breaking a rule after each step.
    """
    (example,) = (
        example
        for example in FixExample.all_of(checker=TextFileChecker())
        if example.directory.name == "no-encoding-named"
    )
    shutil.copytree(ProjectToFix.REQUIRING_BASSTLER, tmp_path, dirs_exist_ok=True)
    source = TextFile(path=tmp_path / RuleFixExampleFile.BEFORE)
    shutil.copyfile(example.before, source.path)

    assert fix([source.path]) == CodeRulesExitCode.CHANGES_NEEDED
    assert source.read() == TextFile(path=example.after).read()


def test_checking_promises_no_fix_that_fixing_leaves(tmp_path, monkeypatch, capsys):
    """
    Once a project without basstler is fixed, what is still reported is not said to be
    fixed by the command.
    """
    shutil.copytree(ProjectToFix.WITHOUT_BASSTLER, tmp_path, dirs_exist_ok=True)
    monkeypatch.chdir(tmp_path)

    assert check([tmp_path / RuleFixExampleFile.AFTER], all_lines=True) == (
        CodeRulesExitCode.CHANGES_NEEDED
    )
    reported = capsys.readouterr()
    assert f"`{CodeRulesCommand.FIX.invocation}` leaves it" in (
        reported.out + reported.err
    )
    assert f"`{CodeRulesCommand.FIX.invocation}` fixes it" not in (
        reported.out + reported.err
    )


def test_checking_promises_the_fix_that_fixing_makes(tmp_path, monkeypatch, capsys):
    """
    In a project requiring basstler, every place is said to be fixed by the command.
    """
    shutil.copytree(ProjectToFix.REQUIRING_BASSTLER, tmp_path, dirs_exist_ok=True)
    monkeypatch.chdir(tmp_path)

    assert check([tmp_path / RuleFixExampleFile.BEFORE], all_lines=True) == (
        CodeRulesExitCode.CHANGES_NEEDED
    )
    reported = capsys.readouterr()
    assert f"`{CodeRulesCommand.FIX.invocation}` fixes it" in (
        reported.out + reported.err
    )
    assert f"`{CodeRulesCommand.FIX.invocation}` leaves it" not in (
        reported.out + reported.err
    )


def test_a_file_outside_every_project_gets_no_basstler_import(tmp_path):
    """
    Nothing tells that basstler is installed where the file runs.
    """
    source = TextFile(path=tmp_path / RuleFixExampleFile.BEFORE)
    shutil.copyfile(
        ProjectToFix.WITHOUT_BASSTLER / RuleFixExampleFile.BEFORE, source.path
    )

    assert fix([source.path]) == CodeRulesExitCode.CHANGES_NEEDED
    assert (
        source.read()
        == TextFile(
            path=ProjectToFix.WITHOUT_BASSTLER / RuleFixExampleFile.AFTER
        ).read()
    )


# %% boundary crossings


def test_a_package_compared_with_its_own_commit_has_no_new_crossing():
    """
    Against the commit checked out, the base holds every crossing the package has.
    """
    assert report_new_crossings(SymbolicReference.HEAD) == CodeRulesExitCode.SUCCESS


# %% generating AGENTS.md


@pytest.fixture
def instructions(tmp_path, monkeypatch) -> AgentsInstructions:
    """
    :return: The ``AGENTS.md`` of an empty directory, made the working directory.
    """
    monkeypatch.chdir(tmp_path)
    return AgentsInstructions.from_repository(repository_root=tmp_path)


def test_generating_writes_a_missing_file(instructions):
    """
    A missing ``AGENTS.md`` is written, and the command reports the change.
    """
    assert generate_agents_instructions() == CodeRulesExitCode.CHANGES_NEEDED
    assert instructions.is_current()


def test_generating_a_current_file_changes_nothing(instructions):
    """
    A current ``AGENTS.md`` is left as it is.
    """
    instructions.write()

    assert generate_agents_instructions() == CodeRulesExitCode.SUCCESS


def test_verifying_a_stale_file_fails_without_writing_it(instructions):
    """
    Verifying reports a stale ``AGENTS.md`` and leaves it stale.
    """
    instructions.path.write_text("stale", encoding="utf-8")

    assert generate_agents_instructions(verify=True) == (
        CodeRulesExitCode.CHANGES_NEEDED
    )
    assert not instructions.is_current()


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
def test_the_package_at_a_commit_is_read_in_a_repository_of_its_own(
    scratch_repository: ScratchRepository, start: GitStart
):
    """
    The temporary worktree leaves the one git started the command in as it is.
    """
    scratch_repository.write(relative_path="a-file", content="the first line\n")
    scratch_repository.commit_everything(message="initial commit")
    checkout = add_linked_worktree(
        checkout=scratch_repository.project_root, branch="linked"
    )
    git = GitCommandRunner(working_directory=checkout)
    (checkout / "staged-file").touch()
    git.run(GitSubcommand.ADD, "staged-file")
    before = CheckoutState.read(checkout=checkout)

    with (
        start.start_this_process(checkout=checkout),
        PackageAtCommit(
            git=git,
            commit=GitCommit(object_hash=SymbolicReference.HEAD),
            workspace_root=checkout,
        ) as checker,
    ):
        assert checker is None

    assert CheckoutState.read(checkout=checkout) == before
