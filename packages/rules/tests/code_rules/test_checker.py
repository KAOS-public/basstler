"""
Tests for :mod:`basstler.code_rules.checker`: running checkers over the files of the
kind each reads and the code a staged change touches.
"""

from __future__ import annotations

import ast
import os
import shutil
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

import libcst
import pytest

from basstler.class_property import classproperty
from basstler.code_modification import patterns, positions
from basstler.code_rules import rules
from basstler.code_rules.bash_by_name import BashByNameChecker
from basstler.code_rules.changed_lines import LinesChangedSince, StagedLines
from basstler.code_rules.checker import (
    CheckedFile,
    CheckerSuite,
    CodeRuleChecker,
    CodeRuleViolation,
)
from basstler.code_rules.exceptions import ChangedFilesNotMatched
from basstler.code_rules.file_uri import FileUriChecker
from basstler.code_rules.github_command_line_post import GitHubCommandLinePostChecker
from basstler.code_rules.home_variable import HomeVariableChecker
from basstler.code_rules.locale_encoding import LocaleEncodingChecker
from basstler.code_rules.pattern_examples import PatternExampleChecker
from basstler.code_rules.prose_length import ProseLengthChecker
from basstler.code_rules.rule_module import RuleModule
from basstler.code_rules.tree_removal import DirectoryTreeRemovalChecker
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.python_source_file import PythonSourceFile
from basstler.text_file import TextFile
from basstler_testing.constants.paths import (
    DatasetLocation,
    DocstringSnippet,
    DownstreamRequirementSnippet,
    HiddenViolationSnippet,
    OneViolationSnippet,
    ProseSnippet,
    RuleSectionsFile,
)

from .new_repository_file import NewRepositoryFile

# %% the staged change


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """
    :return: A git repository whose one commit holds an overlong module docstring.
    """
    NewRepositoryFile(source=ProseSnippet.OVERLONG_MODULE_DOCSTRING).commit_into(
        directory=tmp_path
    )
    return tmp_path


def test_only_code_the_staged_change_touches_is_reported(repository):
    """
    The committed overlong module docstring is left alone; the overlong attribute
    docstring the staged change appends is reported.
    """
    path = repository / "module.py"
    committed_lines = len(path.read_text(encoding="utf-8").splitlines())
    with path.open("a", encoding="utf-8") as source:
        source.write(
            f"\n{ProseSnippet.OVERLONG_ATTRIBUTE_DOCSTRING.read_text(encoding='utf-8')}"
        )
    GitCommandRunner(working_directory=repository).run(GitSubcommand.ADD, "module.py")
    checker_suite = CheckerSuite(
        checkers=(ProseLengthChecker(),),
        changed_lines=StagedLines(git=GitCommandRunner(working_directory=repository)),
    )

    violations = checker_suite.violations(paths=[path])

    assert [violation.first_line > committed_lines for violation in violations] == [
        True
    ]


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (GitConfigurationKey.DIFF_NO_PREFIX, "true"),
        (GitConfigurationKey.DIFF_MNEMONIC_PREFIX, "true"),
        (GitConfigurationKey.DIFF_EXTERNAL, "true"),
    ],
)
def test_the_staged_change_is_read_however_git_shows_a_diff(
    tmp_path: Path, setting: str, value: str
):
    """
    A person's settings for the diffs they read do not hide a staged file from the
    check.
    """
    path = NewRepositoryFile(source=ProseSnippet.OVERLONG_MODULE_DOCSTRING).stage_into(
        directory=tmp_path
    )
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.CONFIGURATION, setting, value)

    assert StagedLines(git=git).files == [path.resolve()]


def test_the_lines_of_a_file_whose_name_is_not_ascii_are_its_own(repository):
    """
    They are neither missed nor counted as lines of the file listed before it.
    """
    path = repository / "überblick.py"
    TextFile(path=path).write(text="first = 1\nsecond = 2\n")
    git = GitCommandRunner(working_directory=repository)
    git.run(GitSubcommand.ADD, path.name)

    assert StagedLines(git=git).lines_by_file == {path.resolve(): {1, 2}}


not_on_windows = pytest.mark.skipif(
    os.name == "nt", reason="Windows allows no such file name"
)
"""
Skips a file name Windows refuses.
"""


@pytest.fixture(
    params=[
        "directory b/module.py",
        "a b/b b/module.py",
        "-option.py",
        "ünïcode.py",
        pytest.param('double"quote.py', marks=not_on_windows),
        pytest.param("back\\slash.py", marks=not_on_windows),
        pytest.param("tab\tstop.py", marks=not_on_windows),
        pytest.param("line\nbreak.py", marks=not_on_windows),
        pytest.param("carriage\rreturn.py", marks=not_on_windows),
        pytest.param("control\x01.py", marks=not_on_windows),
        pytest.param('ü" "b.py', marks=not_on_windows),
        pytest.param('quote" b/line\nbreak.py', marks=not_on_windows),
        pytest.param(
            'not"utf-8\udcff.py',
            marks=pytest.mark.skipif(
                sys.platform != "linux", reason="Only Linux keeps any byte in a name"
            ),
        ),
    ]
)
def unusual_path(request: pytest.FixtureRequest, repository: Path) -> Path:
    """
    :return: The path of a file to write in the repository, in a directory that is
        there, holding what git quotes or what separates two paths in a diff.
    """
    path = repository / request.param
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def test_a_violation_in_a_file_is_reported_whatever_its_name(
    repository: Path, unusual_path: Path
):
    """
    The name is read as the file has it, and its lines are its own, also between files
    whose names sort before and after it.
    """
    git = GitCommandRunner(working_directory=repository)
    change = StagedLines(git=git)
    assert change.files == []
    shutil.copy(ProseSnippet.OVERLONG_MODULE_DOCSTRING, unusual_path)
    neighbours = [repository / name for name in ("!first.py", "~last.py")]
    for neighbour in neighbours:
        TextFile(path=neighbour).write(text="number = 1\n")
    git.run(GitSubcommand.ADD, ".")

    change = StagedLines(git=git)

    number_of_lines = len(TextFile(path=unusual_path).read().splitlines())
    assert change.lines_by_file == {
        unusual_path.resolve(): set(range(1, number_of_lines + 1)),
        **{neighbour.resolve(): {1} for neighbour in neighbours},
    }
    suite = CheckerSuite(checkers=(ProseLengthChecker(),), changed_lines=change)
    assert suite.violations(paths=change.files) == list(
        ProseLengthChecker().violations(path=unusual_path.resolve())
    )


def test_a_renamed_file_is_compared_with_what_it_was_whatever_its_name(
    repository: Path, unusual_path: Path
):
    """
    Renamed from or to such a name, a file keeps its committed lines and its text before
    the change is found.
    """
    git = GitCommandRunner(working_directory=repository)
    committed = repository / "module.py"
    committed_text = git.file_at(revision=UnresolvedRevision.head, path=committed.name)
    git.run(GitSubcommand.MOVE, committed.as_posix(), os.fspath(unusual_path))
    change = StagedLines(git=git)
    assert change.lines_by_file == {unusual_path.resolve(): set()}
    git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Rename")

    git.run(GitSubcommand.MOVE, os.fspath(unusual_path), committed.as_posix())

    change = StagedLines(git=git)
    assert change.lines_by_file == {committed.resolve(): set()}
    (earlier,) = change.earlier_versions
    assert earlier.path == unusual_path.resolve()
    assert earlier.text.strip() == committed_text.strip()


@not_on_windows
def test_a_file_replaced_by_a_link_keeps_the_lines_of_the_next_one_apart(
    repository: Path,
):
    """
    Git shows it as a deleted and an added file, though it lists one.
    """
    git = GitCommandRunner(working_directory=repository)
    replaced, following = repository / "module.py", repository / "next.py"
    TextFile(path=following).write(text="first = 1\nsecond = 2\n")
    replaced.unlink()
    replaced.symlink_to(following.name)
    git.run(GitSubcommand.ADD, ".")

    change = StagedLines(git=git)

    assert change.earlier_files == [replaced.name, following.name]
    assert change.lines_by_file == {following.resolve(): {1, 2}}


def test_a_carriage_return_within_a_line_begins_no_other_file(repository: Path):
    """
    What follows it is code of the same line, also where it reads like a diff's header.
    """
    path = repository / "returned.py"
    path.write_bytes(b'text = "\rdiff --git a/x b/x\r@@ -0,0 +7 @@"\n')
    git = GitCommandRunner(working_directory=repository)
    git.run(GitSubcommand.ADD, path.name)

    assert StagedLines(git=git).lines_by_file == {path.resolve(): {1}}


def test_a_file_in_conflict_has_no_staged_lines(repository: Path):
    """
    The files staged beside it keep theirs.
    """
    git = GitCommandRunner(working_directory=repository)
    path, other = repository / "conflicting.py", repository / "other.py"
    TextFile(path=path).write(text="number = 1\n")
    git.run(GitSubcommand.ADD, path.name)
    git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "One")
    one = git.commit_at(revision=UnresolvedRevision.head)
    git.run(GitSubcommand.RESET, GitOption.QUIET, GitOption.HARD, f"{one}~1")
    TextFile(path=path).write(text="number = 2\n")
    git.run(GitSubcommand.ADD, path.name)
    git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Two")
    assert not git.merge(revision=one, message="Both").succeeded
    TextFile(path=other).write(text="other = 1\n")
    git.run(GitSubcommand.ADD, other.name)

    assert StagedLines(git=git).lines_by_file == {other.resolve(): {1}}


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (GitConfigurationKey.DIFF_CONTEXT_BETWEEN_HUNKS, "5"),
        ("diff.shortened.textconv", "head -n 1"),
    ],
)
def test_only_the_changed_lines_are_read_however_git_shows_a_diff(
    repository: Path, setting: str, value: str
):
    """
    Lines between two changes are not counted as changed, and lines are counted in the
    file itself, not in the text a person has git show for it.
    """
    TextFile(path=repository / ".gitattributes").write(text="*.py diff=shortened\n")
    path = repository / "counted.py"
    git = GitCommandRunner(working_directory=repository)
    TextFile(path=path).write(text="first = 1\nsecond = 2\nthird = 3\n")
    git.run(GitSubcommand.ADD, path.name)
    git.run(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.MESSAGE,
        "Add the counted module",
    )
    TextFile(path=path).write(text="first = 10\nsecond = 2\nthird = 30\n")
    git.run(GitSubcommand.ADD, path.name)
    git.run(GitSubcommand.CONFIGURATION, setting, value)

    assert StagedLines(git=git).lines_by_file == {path.resolve(): {1, 3}}


def test_code_a_staged_move_carries_over_unchanged_is_not_reported(repository):
    """
    Moving the module keeps its committed overlong docstring out of the check.
    """
    GitCommandRunner(working_directory=repository).run(
        GitSubcommand.MOVE, "module.py", "moved.py"
    )
    checker_suite = CheckerSuite(
        checkers=(ProseLengthChecker(),),
        changed_lines=StagedLines(git=GitCommandRunner(working_directory=repository)),
    )

    violations = checker_suite.violations(paths=[repository / "moved.py"])

    assert violations == []


@dataclass(frozen=True, kw_only=True)
class ListedButNotShown(StagedLines):
    """
    A change git lists a file of, without showing its patch.
    """

    @property
    @override
    def diff(self) -> str:
        """
        The list of the changed files alone.
        """
        listing, _, _ = super().diff.partition("diff --git")
        return listing


def test_a_listed_file_git_shows_no_lines_of_is_an_error(repository: Path):
    """
    It is never passed over as if the change left it alone.
    """
    git = GitCommandRunner(working_directory=repository)
    path = repository / "added.py"
    TextFile(path=path).write(text="number = 1\n")
    git.run(GitSubcommand.ADD, path.name)
    assert StagedLines(git=git).files == [path.resolve()]

    with pytest.raises(ChangedFilesNotMatched) as raised:
        _ = ListedButNotShown(git=git).files

    assert (raised.value.expected_count, raised.value.shown_count) == (1, 0)


def test_a_submodule_is_read_however_git_shows_it(repository: Path):
    """
    A person's setting that shows a submodule's commits instead of its patch hides no
    other file.
    """
    git = GitCommandRunner(working_directory=repository)
    submodule = repository / "contained"
    submodule.mkdir()
    NewRepositoryFile(source=ProseSnippet.OVERLONG_MODULE_DOCSTRING).commit_into(
        directory=submodule
    )
    path = repository / "last.py"
    TextFile(path=path).write(text="number = 1\n")
    git.run(GitSubcommand.ADD, ".")
    git.run(GitSubcommand.CONFIGURATION, "diff.submodule", "log")

    assert StagedLines(git=git).files == [path.resolve()]


# %% the change since a revision


def test_a_file_written_anew_with_the_same_content_is_not_changed(repository: Path):
    """
    Also where a person's settings have git list it.
    """
    git = GitCommandRunner(working_directory=repository)
    path = repository / "module.py"
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.DIFF_COMPARES_TOUCHED_FILES,
        "false",
    )
    os.utime(path, (0, 0))

    change = LinesChangedSince(git=git, revision=UnresolvedRevision.head)

    assert change.files == []


def test_only_code_changed_since_the_revision_is_reported(repository):
    """
    Code appended without staging it is compared with the revision, and so reported.
    """
    path = repository / "module.py"
    committed_lines = len(TextFile(path=path).read().splitlines())
    with path.open("a", encoding="utf-8") as source:
        source.write(
            f"\n{TextFile(path=ProseSnippet.OVERLONG_ATTRIBUTE_DOCSTRING).read()}"
        )
    checker_suite = CheckerSuite(
        checkers=(ProseLengthChecker(),),
        changed_lines=LinesChangedSince(
            git=GitCommandRunner(working_directory=repository),
            revision=UnresolvedRevision.head,
        ),
    )

    violations = checker_suite.violations(paths=[path])

    assert [violation.first_line > committed_lines for violation in violations] == [
        True
    ]


def test_the_files_changed_since_a_revision_are_those_modified_or_added(repository):
    """
    Deleted and untracked files are left out.
    """
    git = GitCommandRunner(working_directory=repository)
    deleted, added, untracked = (
        repository / name for name in ("deleted.py", "added.py", "untracked.py")
    )
    TextFile(path=deleted).write(text="first = 1\n")
    git.run(GitSubcommand.ADD, deleted.name)
    git.run(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.MESSAGE,
        "Add a module to delete",
    )
    deleted.unlink()
    with (repository / "module.py").open("a", encoding="utf-8") as source:
        source.write("\n")
    TextFile(path=added).write(text="second = 2\n")
    git.run(GitSubcommand.ADD, added.name)
    TextFile(path=untracked).write(text="third = 3\n")

    assert sorted(
        LinesChangedSince(git=git, revision=UnresolvedRevision.head).files
    ) == [
        added.resolve(),
        (repository / "module.py").resolve(),
    ]


def test_comparing_with_an_unknown_revision_is_an_error(repository):
    """
    The check never passes for want of a change it could not read.
    """
    git = GitCommandRunner(working_directory=repository)

    with pytest.raises(GitCommandFailed):
        LinesChangedSince(
            git=git, revision=UnresolvedRevision(expression="no-such-revision")
        ).files


# %% the kind of file each checker reads


@dataclass(frozen=True, kw_only=True)
class EveryFileReportingChecker(CodeRuleChecker):
    """
    Reports the first line of every file it is given.
    """

    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        yield CodeRuleViolation(
            path=path, first_line=1, last_line=1, description="given"
        )


@dataclass(frozen=True, kw_only=True)
class EveryMetadataReportingChecker(EveryFileReportingChecker):
    """
    Reads distribution metadata, reporting the first line of every file it is given.
    """

    @classproperty
    @override
    def checked_file(cls) -> CheckedFile:
        return CheckedFile.DISTRIBUTION_METADATA


def test_each_file_is_given_only_to_the_checkers_reading_its_kind():
    """
    A Python file goes to the checker reading Python sources, a ``pyproject.toml`` to
    the one reading distribution metadata.
    """
    python_checker = EveryFileReportingChecker()
    metadata_checker = EveryMetadataReportingChecker()
    python_source = ProseSnippet.OVERLONG_MODULE_DOCSTRING.value
    metadata = DownstreamRequirementSnippet.SIBLING_PINS.value

    given = {
        checker: [
            violation.path
            for violation in CheckerSuite(checkers=(checker,)).violations(
                paths=[python_source, metadata]
            )
        ]
        for checker in (python_checker, metadata_checker)
    }

    assert given == {python_checker: [python_source], metadata_checker: [metadata]}


# %% the files a checker need not parse


@pytest.fixture(
    params=[
        checker
        for checker in RuleModule(module=rules).checkers
        if checker.required_texts
    ],
    ids=lambda checker: type(checker).__name__,
)
def skipping_checker(request) -> CodeRuleChecker:
    """
    :return: Each checker that parses only the files its required texts tell.
    """
    return request.param


def test_a_file_without_a_text_every_violation_holds_cannot_break_the_rule(
    skipping_checker,
):
    """
    Neither its source nor what its strings evaluate to holds one of the texts.
    """
    source_file = PythonSourceFile(path=DatasetLocation.STRINGS_WRITTEN_IN_PARTS.value)

    assert not skipping_checker.may_be_broken_in(source_file=source_file)


def test_a_file_that_is_not_python_is_an_error_also_without_the_texts(skipping_checker):
    """
    A file no checker can read is never passed as one without violations.
    """
    path = RuleSectionsFile.EXPECTED_TEXT.value

    with pytest.raises(SyntaxError) as error:
        list(skipping_checker.violations(path=path))

    assert error.value.filename == path.as_posix()


@pytest.mark.parametrize(
    ("snippet", "checker"),
    [
        (OneViolationSnippet.HOME_VARIABLE, HomeVariableChecker()),
        (OneViolationSnippet.ISSUE_COMMENT, GitHubCommandLinePostChecker()),
        (OneViolationSnippet.ISSUE_CREATION, GitHubCommandLinePostChecker()),
        (OneViolationSnippet.PULL_REQUEST_REVIEW, GitHubCommandLinePostChecker()),
        (OneViolationSnippet.FILE_URI, FileUriChecker()),
        (OneViolationSnippet.BASH_BY_NAME, BashByNameChecker()),
        (OneViolationSnippet.TREE_REMOVAL, DirectoryTreeRemovalChecker()),
        (OneViolationSnippet.PATTERN_WITHOUT_EXAMPLE, PatternExampleChecker()),
        (OneViolationSnippet.TEXT_READ, LocaleEncodingChecker()),
        (OneViolationSnippet.TEXT_WRITTEN, LocaleEncodingChecker()),
        (OneViolationSnippet.TEXT_OPENED, LocaleEncodingChecker()),
        (OneViolationSnippet.TEXT_OUTPUT, LocaleEncodingChecker()),
    ],
)
def test_a_checker_that_skips_files_reads_each_that_breaks_its_rule(
    snippet: OneViolationSnippet, checker: CodeRuleChecker
):
    """
    The texts a checker requires hold for every way of breaking its rule, also where a
    file has nothing else the checker looks for.
    """
    assert checker.required_texts
    assert len(list(checker.violations(path=snippet))) == 1


@pytest.mark.parametrize(
    ("snippet", "checker"),
    [
        (HiddenViolationSnippet.BASH_BY_NAME, BashByNameChecker()),
        (HiddenViolationSnippet.FILE_URI, FileUriChecker()),
        (HiddenViolationSnippet.PULL_REQUEST_REVIEW, GitHubCommandLinePostChecker()),
        (HiddenViolationSnippet.HOME_VARIABLE, HomeVariableChecker()),
    ],
)
def test_a_text_split_over_strings_or_escaped_is_found(
    snippet: HiddenViolationSnippet, checker: CodeRuleChecker
):
    """
    What a string evaluates to breaks the rule, however the source writes it.
    """
    source = TextFile(path=snippet).read()

    assert not checker.holds_required_text(written=source)
    assert len(list(checker.violations(path=snippet))) == 1


# %% how often a file is parsed


@pytest.fixture
def checked_files() -> list[Path]:
    """
    :return: Two modules of this package; whatever earlier tests parsed, checking the
        first leaves the last to be parsed anew.
    """
    return [Path(positions.__file__), Path(patterns.__file__)]


def test_every_checker_shares_one_concrete_tree_of_a_file(checked_files, monkeypatch):
    """
    Checking a file by every rule parses its concrete syntax tree once.
    """
    parsed_sources = []
    parse_module = libcst.parse_module

    def record_parse(source: str) -> libcst.Module:
        """
        Parse *source* and remember it.
        """
        parsed_sources.append(source)
        return parse_module(source)

    last_source = TextFile(path=checked_files[-1]).read()
    assert parsed_sources.count(last_source) == 0

    with monkeypatch.context() as patched:
        patched.setattr(libcst, "parse_module", record_parse)
        CheckerSuite(checkers=RuleModule(module=rules).checkers).violations(
            paths=checked_files
        )

    assert parsed_sources.count(last_source) == 1


def test_every_checker_shares_one_abstract_tree_of_a_file(checked_files, monkeypatch):
    """
    Checking a file by every rule parses the syntax tree Python compiles it from once.
    """
    parsed_files = []
    parse = ast.parse

    def record_parse(source: str | bytes, filename: str = "", **options) -> ast.AST:
        """
        Parse *source* and remember the file it is from.
        """
        parsed_files.append(filename)
        return parse(source, filename, **options)

    last_file = checked_files[-1].as_posix()
    assert parsed_files.count(last_file) == 0

    with monkeypatch.context() as patched:
        patched.setattr(ast, "parse", record_parse)
        CheckerSuite(checkers=RuleModule(module=rules).checkers).violations(
            paths=checked_files
        )

    assert parsed_files.count(last_file) == 1


@pytest.mark.parametrize(
    ("checker", "broken"),
    [
        (ProseLengthChecker(), ProseSnippet.OVERLONG_MODULE_DOCSTRING),
        (FileUriChecker(), OneViolationSnippet.FILE_URI),
        (FileUriChecker(), HiddenViolationSnippet.FILE_URI),
    ],
)
def test_a_file_changed_after_a_check_is_checked_as_it_is_now(
    checker: CodeRuleChecker, broken: Path, tmp_path
):
    """
    A violation written into a file since it was last checked is found.
    """
    checked_file = TextFile(path=tmp_path / "checked.py")
    checked_file.write(text=TextFile(path=DocstringSnippet.DOCUMENTED_MODULE).read())
    assert list(checker.violations(path=checked_file.path)) == []

    checked_file.write(text=TextFile(path=broken).read())

    assert len(list(checker.violations(path=checked_file.path))) == 1
