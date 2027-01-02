"""
Tests for :mod:`basstler.code_rules.moved_definition`: code a change moves without
altering it is not reported, and code it may have altered is.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

import pytest

from basstler.code_rules.changed_lines import (
    ChangedLines,
    LinesChangedSince,
    StagedLines,
)
from basstler.code_rules.checker import (
    CheckerSuite,
    CodeRuleChecker,
    CodeRuleViolation,
)
from basstler.code_rules.command_line import (
    CheckNotice,
    CodeRulesExitCode,
    check,
)
from basstler.code_rules.rules.code_quality import CodeStyleRules
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.locations import WorkspaceLocation
from basstler.python_source_file import PythonSourceFile
from basstler.text_file import UTF_8, TextFile
from basstler_testing.constants.moved_definitions import DefinitionSnippet

# %% a repository whose functions are all reported


@dataclass(frozen=True, kw_only=True)
class EveryFunctionReportingChecker(CodeRuleChecker):
    """
    Reports every function, described by its name.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        for node in ast.walk(PythonSourceFile(path=path).syntax_tree()):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                yield CodeRuleViolation(
                    path=path,
                    first_line=node.lineno,
                    last_line=node.end_lineno,
                    description=node.name,
                )


@dataclass(frozen=True, kw_only=True)
class ChangedRepository:
    """
    A repository whose files are written as a whole, each from the texts it holds.
    """

    directory: Path
    """
    Its root.
    """

    @property
    def git(self) -> GitCommandRunner:
        """
        Git run in it.
        """
        return GitCommandRunner(working_directory=self.directory)

    def write(self, *, files: dict[str, tuple[str, ...]]) -> None:
        """
        :param files: The texts each file holds, by its name; one of none is deleted.
        """
        for name, texts in files.items():
            path = self.directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            TextFile(path=path).write(text="\n\n".join(texts))
            if not texts:
                path.unlink()
        self.git.run(GitSubcommand.ADD, GitOption.ALL_CHANGES)

    def commit(self, *, files: dict[str, tuple[str, ...]]) -> None:
        """
        :param files: What :meth:`write` is given, which is committed.
        """
        self.write(files=files)
        self.git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Write")

    def reported_functions(
        self, *, change: ChangedLines | None = None
    ) -> list[tuple[str, str]]:
        """
        :param change: The change checked, the staged one if none is given.
        :return: The file and name of each function reported.
        """
        change = change or StagedLines(git=self.git)
        suite = CheckerSuite(
            checkers=(EveryFunctionReportingChecker(),), changed_lines=change
        )
        return [
            (
                violation.path.relative_to(self.directory.resolve()).as_posix(),
                violation.description,
            )
            for violation in suite.violations(paths=sorted(change.files))
        ]


@pytest.fixture
def repository(tmp_path: Path, monkeypatch) -> ChangedRepository:
    """
    :return: An empty repository, which is the working directory.
    """
    monkeypatch.chdir(tmp_path)
    changed_repository = ChangedRepository(directory=tmp_path)
    git = changed_repository.git
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Tester")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "tester@example.com",
    )
    return changed_repository


# %% code that only moves


@pytest.mark.parametrize(
    "moved",
    [
        DefinitionSnippet.SHORT_FUNCTION,
        DefinitionSnippet.DECORATED_FUNCTION,
        DefinitionSnippet.CLASS_WITH_METHOD,
        DefinitionSnippet.FUNCTION_BELOW_COMMENT,
        DefinitionSnippet.COROUTINE_FUNCTION,
    ],
)
@pytest.mark.parametrize("new_file", ["module.py", "other.py", "package/other.py"])
def test_a_definition_moved_unchanged_is_not_reported(
    moved: DefinitionSnippet, new_file: str, repository
):
    """
    It moves behind other code, in its own file or into another, however short it is.
    """
    kept = DefinitionSnippet.OTHER_CLASS_WITH_METHOD.definition
    repository.write(files={"module.py": (moved.definition, kept)})
    assert len(repository.reported_functions()) == 2
    repository.commit(files={})

    repository.write(files={"module.py": (kept,)})
    repository.write(files={new_file: (kept, moved.definition)})

    reported = repository.reported_functions()
    assert reported == ([] if new_file == "module.py" else [(new_file, "count_up")])


def test_a_definition_moved_into_a_file_that_is_no_utf_8_is_not_reported(repository):
    """
    The file says itself how its text is encoded.
    """
    moved = DefinitionSnippet.SHORT_FUNCTION.definition
    kept = DefinitionSnippet.DECORATED_FUNCTION.definition
    repository.commit(files={"module.py": (kept, moved)})
    repository.write(files={"module.py": (kept,)})
    latin_source = f"# -*- coding: latin-1 -*-\n# é\n{moved}".encode("latin-1")
    with pytest.raises(UnicodeDecodeError):
        latin_source.decode(UTF_8)

    (repository.directory / "other.py").write_bytes(latin_source)
    repository.write(files={})

    change = StagedLines(git=repository.git)
    assert repository.directory / "other.py" in change.files
    assert repository.reported_functions() == []


def test_a_definition_moved_out_of_a_renamed_module_is_not_reported(repository):
    """
    The module is read under the name it had before the change.
    """
    kept = DefinitionSnippet.CLASS_WITH_METHOD.definition
    moved = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, moved)})

    repository.write(files={"module.py": (), "renamed.py": (kept,), "new.py": (moved,)})

    change = StagedLines(git=repository.git)
    assert change.find_changed_lines(path=repository.directory / "renamed.py") == set()
    assert change.find_changed_lines(path=repository.directory / "new.py") == {1, 2}
    assert repository.reported_functions() == []


def test_a_definition_moved_since_a_revision_is_not_reported(repository):
    """
    The change may be committed in part and staged in part.
    """
    moved = DefinitionSnippet.DECORATED_FUNCTION.definition
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, moved)})
    first_commit = repository.git.commit_at(revision=UnresolvedRevision.head)

    repository.commit(files={"module.py": (kept,)})
    repository.write(files={"other.py": (moved,)})

    change = LinesChangedSince(git=repository.git, revision=first_commit)
    assert repository.reported_functions() == [("other.py", "count_words")]
    assert repository.reported_functions(change=change) == []


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (GitConfigurationKey.COLOR, "always"),
        ("diff.colorMoved", "zebra"),
        ("diff.algorithm", "patience"),
        ("diff.renames", "false"),
    ],
)
def test_a_person_s_git_settings_do_not_change_what_has_moved(
    setting: str, value: str, repository
):
    """
    A moved function is left alone and an altered one reported, whatever git shows.
    """
    moved = DefinitionSnippet.SHORT_FUNCTION.definition
    altered = DefinitionSnippet.DECORATED_FUNCTION.definition
    repository.commit(files={"module.py": (moved, altered)})
    repository.git.run(GitSubcommand.CONFIGURATION, setting, value)

    repository.write(
        files={"module.py": (), "other.py": (moved, altered.replace("words", "parts"))}
    )

    assert repository.reported_functions() == [("other.py", "count_parts")]


def test_a_definition_moved_is_told_from_a_subdirectory_too(repository, monkeypatch):
    """
    Git names the files as seen from there.
    """
    moved = DefinitionSnippet.SHORT_FUNCTION.definition
    kept = DefinitionSnippet.DECORATED_FUNCTION.definition
    repository.commit(files={"package/module.py": (kept, moved)})
    repository.write(
        files={"package/module.py": (kept,), "package/other.py": (moved, kept)}
    )
    package = repository.directory / "package"
    monkeypatch.chdir(package)

    change = StagedLines(git=GitCommandRunner(working_directory=package))

    assert repository.reported_functions(change=change) == [
        ("package/other.py", "count_words")
    ]


def test_only_a_definition_holding_all_the_lines_counts_as_moved_around_them(
    repository,
):
    """
    Code that starts before the definition or ends after it did not only move.
    """
    moved = DefinitionSnippet.SHORT_FUNCTION.definition
    kept = DefinitionSnippet.DECORATED_FUNCTION.definition
    repository.commit(files={"module.py": (kept, moved)})
    repository.write(files={"module.py": (kept,), "other.py": ("X = 1\n", moved, kept)})
    path = repository.directory / "other.py"
    assert TextFile(path=path).read().splitlines()[3:5] == moved.splitlines()

    change = StagedLines(git=repository.git)

    moved_lines = {
        lines: change.find_moved_lines(path=path, lines=lines)
        for lines in (range(4, 6), range(5, 6), range(3, 6), range(4, 7))
    }
    assert moved_lines == {
        range(4, 6): {4, 5},
        range(5, 6): {4, 5},
        range(3, 6): set(),
        range(4, 7): set(),
    }


# %% code that is copied or comes back


def test_a_copied_definition_is_reported(repository):
    """
    The change also alters the file it is copied from, where it stays.
    """
    copied = DefinitionSnippet.DECORATED_FUNCTION.definition
    other = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (other, copied)})

    repository.write(files={"module.py": (copied,), "other.py": (copied,)})

    assert repository.reported_functions() == [("other.py", "count_words")]


def test_a_definition_moved_to_two_places_is_reported_in_both(repository):
    """
    One of them is new, and nothing tells which.
    """
    moved = DefinitionSnippet.DECORATED_FUNCTION.definition
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, moved)})

    repository.write(
        files={"module.py": (kept,), "one.py": (moved,), "two.py": (moved,)}
    )

    assert repository.reported_functions() == [
        ("one.py", "count_words"),
        ("two.py", "count_words"),
    ]


def test_a_definition_deleted_before_the_change_is_reported_when_it_returns(repository):
    """
    An earlier commit held it, the one the change is compared with does not.
    """
    returning = DefinitionSnippet.DECORATED_FUNCTION.definition
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, returning)})
    repository.commit(files={"module.py": (kept,)})

    repository.write(files={"module.py": (kept, returning)})

    assert repository.reported_functions() == [("module.py", "count_words")]


# %% code altered while it moves


@pytest.mark.parametrize(
    ("written", "rewritten"),
    [
        ("text.split()", "text.split(None)"),
        ("    Count the words of a text.\n", ""),
        ("\n    return len(words)\n", ""),
        ("@staticmethod\n", ""),
        ("@staticmethod\n", "@staticmethod\n@staticmethod\n"),
        ("    words = ", "    # Counted once.\n    words = "),
    ],
)
def test_a_definition_altered_while_it_moves_is_reported(
    written: str, rewritten: str, repository
):
    """
    A line changed, added or dropped is enough, at its ends too.
    """
    source = DefinitionSnippet.DECORATED_FUNCTION.definition
    assert source.count(written) == 1
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, source)})

    altered = source.replace(written, rewritten)
    repository.write(files={"module.py": (kept,), "other.py": (altered,)})

    assert repository.reported_functions() == [("other.py", "count_words")]


@pytest.mark.parametrize(
    "dropped", ["@staticmethod\n", "    return total\n"], ids=["decorator", "last line"]
)
def test_a_line_dropped_behind_a_comment_is_reported(dropped: str, repository):
    """
    The comment and the blank line that part it from the function move along.
    """
    source = DefinitionSnippet.FUNCTION_BELOW_COMMENT.definition
    assert source.count(dropped) == 1
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, source)})

    repository.write(
        files={"module.py": (kept,), "other.py": (source.replace(dropped, ""),)}
    )

    assert repository.reported_functions() == [("other.py", "add")]


def test_text_that_becomes_code_is_reported(repository):
    """
    A string literal held the function's lines, no function did.
    """
    written_function = DefinitionSnippet.SHORT_FUNCTION.definition
    literal = DefinitionSnippet.FUNCTION_IN_A_STRING.definition
    assert written_function in literal
    kept = DefinitionSnippet.DECORATED_FUNCTION.definition
    repository.commit(files={"module.py": (kept, literal)})

    repository.write(files={"module.py": (kept,), "other.py": (written_function,)})

    assert repository.reported_functions() == [("other.py", "one")]


def test_a_definition_out_of_a_file_that_was_no_valid_python_is_reported(repository):
    """
    Nothing tells what such a file defines, and the change may repair it.
    """
    moved = DefinitionSnippet.SHORT_FUNCTION.definition
    kept = DefinitionSnippet.DECORATED_FUNCTION.definition
    repository.commit(files={"module.py": (kept, moved, "def unfinished(")})

    repository.write(files={"module.py": (kept,), "other.py": (moved,)})

    change = StagedLines(git=repository.git)
    assert change.find_changed_lines(path=repository.directory / "other.py") == {1, 2}
    assert repository.reported_functions() == [("other.py", "one")]


def test_a_function_indented_into_a_class_is_reported(repository):
    """
    A method keeps to rules that do not hold for a function.
    """
    indented = DefinitionSnippet.CLASS_WITH_DECORATED_METHOD.definition
    repository.commit(
        files={"module.py": (DefinitionSnippet.DECORATED_FUNCTION.definition,)}
    )

    repository.write(files={"module.py": (indented,)})

    assert repository.reported_functions() == [("module.py", "count_words")]


@pytest.mark.parametrize(
    ("new_class", "is_reported"),
    [
        (DefinitionSnippet.CLASS_WITH_METHOD, False),
        (DefinitionSnippet.OTHER_CLASS_WITH_METHOD, True),
    ],
)
def test_a_method_moved_to_another_class_is_reported(
    new_class: DefinitionSnippet, is_reported: bool, repository
):
    """
    It stays the method it was where only the docstring of its class changes.
    """
    old_class = DefinitionSnippet.CLASS_WITH_METHOD.definition
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, old_class)})

    rewritten = new_class.definition.replace("Counts up", "Adds up")
    repository.write(files={"module.py": (kept,), "other.py": (rewritten,)})

    reported = [("other.py", "count_up")] if is_reported else []
    assert repository.reported_functions() == reported


def test_a_method_of_a_class_whose_header_ends_on_its_own_line_is_reported(repository):
    """
    The line above the method that is indented less names no class.
    """
    old_class, new_class = (
        snippet.definition.replace("(int):", "(\n    int,\n):")
        for snippet in (
            DefinitionSnippet.CLASS_WITH_METHOD,
            DefinitionSnippet.OTHER_CLASS_WITH_METHOD,
        )
    )
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, old_class)})

    repository.write(files={"module.py": (kept,), "other.py": (new_class,)})

    assert repository.reported_functions() == [("other.py", "count_up")]


def test_a_method_that_loses_a_decorator_above_a_comment_is_reported(repository):
    """
    The comment above the method is the same as before.
    """
    commented = DefinitionSnippet.CLASS_WITH_DECORATED_METHOD.definition.replace(
        "    @staticmethod\n", "    @staticmethod\n    # Words.\n"
    )
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, commented)})

    undecorated = commented.replace("    @staticmethod\n", "")
    assert undecorated != commented
    repository.write(files={"module.py": (kept,), "other.py": (undecorated,)})

    assert repository.reported_functions() == [("other.py", "count_words")]


def test_a_method_of_a_class_that_loses_a_decorator_is_reported(repository):
    """
    Some rules hold only for the methods of certain decorated classes.
    """
    undecorated = DefinitionSnippet.CLASS_WITH_METHOD.definition
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (kept, f"@final\n{undecorated}")})

    repository.write(files={"module.py": (kept,), "other.py": (undecorated,)})

    assert repository.reported_functions() == [("other.py", "count_up")]


# %% code that comes under other rules


@pytest.mark.parametrize(
    ("old_file", "new_file", "is_reported"),
    [
        ("one/source.py", "one/folder/source.py", False),
        ("one/tests/helper.py", "one/tests/test_source.py", False),
        ("one/tests/helper.py", "one/source.py", True),
        ("one/source.py", "one/tests/helper.py", True),
        ("one/source.py", "two/source.py", True),
    ],
)
def test_a_definition_moved_to_another_project_or_out_of_the_tests_is_reported(
    old_file: str, new_file: str, is_reported: bool, repository
):
    """
    Each project chooses its rules, and some hold outside the tests alone.
    """
    moved = DefinitionSnippet.DECORATED_FUNCTION.definition
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    metadata = WorkspaceLocation.METADATA.name
    projects = {f"{name}/{metadata}": ("[project]\n",) for name in ("one", "two")}
    repository.commit(files={old_file: (kept, moved), **projects})

    repository.write(files={old_file: (kept,), new_file: (moved,)})

    reported = [(new_file, "count_words")] if is_reported else []
    assert repository.reported_functions() == reported


def test_a_definition_moved_out_of_an_excluded_file_is_reported(repository):
    """
    Nothing checked it where it stood.
    """
    moved = DefinitionSnippet.DECORATED_FUNCTION.definition
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    settings = '[tool.basstler.code-rules]\nexclude = ["^generated/"]\n'
    repository.commit(
        files={
            WorkspaceLocation.METADATA.name: (settings,),
            "generated/module.py": (kept, moved),
        }
    )

    repository.write(files={"generated/module.py": (kept,), "other.py": (moved,)})

    assert repository.reported_functions() == [("other.py", "count_words")]


@pytest.mark.parametrize(
    ("comment", "is_reported"),
    [
        ("# ruff: noqa\n", True),
        ("# flake8: noqa\n", True),
        ("# ruff: NOQA: ERA001\n", True),
        ("# ruff: disable[TRY002]\n", True),
        ("# ruff: file-ignore[TRY002]\n", True),
        ("# The words of a text.\n", False),
    ],
)
def test_a_definition_moved_out_of_a_file_lint_rules_skip_is_reported(
    comment: str, is_reported: bool, repository
):
    """
    A comment at its top kept them from looking at it.
    """
    moved = DefinitionSnippet.DECORATED_FUNCTION.definition
    kept = DefinitionSnippet.SHORT_FUNCTION.definition
    repository.commit(files={"module.py": (comment, kept, moved)})

    repository.write(files={"module.py": (comment, kept), "other.py": (moved,)})

    reported = [("other.py", "count_words")] if is_reported else []
    assert repository.reported_functions() == reported


def test_a_moved_function_that_breaks_a_rule_elsewhere_in_the_file_is_reported(
    repository,
):
    """
    The import it needs is missing at run time in the module it is moved to.
    """
    module = DefinitionSnippet.TYPE_CHECKING_IMPORT.source
    moved = DefinitionSnippet.RUN_TIME_IMPORT
    checker = CodeStyleRules.NO_RUNTIME_IMPORTS_UNDER_TYPE_CHECKING.checker
    suite = CheckerSuite(
        checkers=(checker,), changed_lines=StagedLines(git=repository.git)
    )
    repository.commit(files={"old.py": (moved.source,), "new.py": (module,)})
    path = repository.directory / "new.py"
    assert list(checker.violations(path=path)) == []

    repository.write(files={"old.py": (), "new.py": (module, moved.definition)})

    [violation] = suite.violations(paths=[path])
    lines = TextFile(path=path).read().splitlines()
    assert lines[violation.first_line - 1].strip() == "from pathlib import Path"


# %% the command


def test_checking_counts_what_it_leaves_out_in_moved_code(repository, capsys):
    """
    The function has no docstring, which is reported where it is written.
    """
    module_docstring = DefinitionSnippet.DOCUMENTED_MODULE_START.source
    moved = DefinitionSnippet.SHORT_FUNCTION.definition
    kept = DefinitionSnippet.DECORATED_FUNCTION.definition
    notice = CheckNotice.MOVED_VIOLATIONS_LEFT_OUT % 1
    repository.write(files={"module.py": (module_docstring, kept, moved)})
    assert check() == CodeRulesExitCode.CHANGES_NEEDED
    assert notice not in capsys.readouterr().out
    repository.commit(files={})

    repository.write(
        files={
            "module.py": (module_docstring, kept),
            "other.py": (module_docstring, moved),
        }
    )

    assert check() == CodeRulesExitCode.SUCCESS
    assert notice in capsys.readouterr().out.splitlines()
