"""
Tests for listing what a change does to the files meant to judge it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import PurePosixPath

import pytest

from basstler.code_rules.command_line import (
    CodeRulesExitCode,
    report_protected_changes,
)
from basstler.code_rules.locations import ContinuousIntegrationLocation
from basstler.code_rules.protected_changes import (
    FileOutcome,
    ProtectedChangeDetector,
    ProtectedKind,
)
from basstler.exceptions import UnresolvableReferenceError
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.scratch_repository import ScratchRepository

# %% a repository with a base commit and a head commit


class ShelfFile(StrEnum):
    """
    The files the base commit holds, besides its ``pyproject.toml``.
    """

    TEST = "packages/shelf/tests/test_shelf.py"
    """
    A test.
    """

    SOURCE = "packages/shelf/src/shelf.py"
    """
    A file nothing judges the change by.
    """


class DiffSetting(StrEnum):
    """
    The git settings that change what ``git diff`` lists.
    """

    RELATIVE = "diff.relative"


@dataclass(frozen=True, kw_only=True)
class ListedChange:
    """
    What a test expects of one protected change.
    """

    path: PurePosixPath
    """
    Where the file is.
    """

    kind: ProtectedKind
    """
    What it judges the change by.
    """

    outcome: FileOutcome
    """
    What the change did to it.
    """


@dataclass(frozen=True, kw_only=True)
class ChangedRepository:
    """
    A scratch repository whose base commit the change made afterwards is compared with.
    """

    scratch: ScratchRepository
    """
    The repository.
    """

    base: str
    """
    The base commit's hash.
    """

    def write(self, *, path: str, content: str = "changed\n") -> None:
        """
        Put *content* at *path* in the working tree.
        """
        self.scratch.write(relative_path=path, content=content)

    def move(self, *, path: str, new_path: str) -> None:
        """
        Move a file with git.
        """
        destination = self.scratch.project_root.joinpath(new_path).parent
        destination.mkdir(parents=True, exist_ok=True)
        self.scratch.git.run(GitSubcommand.MOVE, path, new_path)

    def delete(self, *, path: str) -> None:
        """
        Remove a file with git.
        """
        self.scratch.git.run(GitSubcommand.REMOVE, GitOption.QUIET, path)

    def commit(self) -> None:
        """
        Commit what the working tree holds.
        """
        self.scratch.commit_everything(message="Change")

    def head_commit(self) -> str:
        """
        :return: The hash of ``HEAD``.
        """
        return self.scratch.git.run(GitSubcommand.REVISION_PARSE, "HEAD")

    def list_changes(self) -> list[ListedChange]:
        """
        :return: What the detector lists from the base to ``HEAD``.
        """
        detector = ProtectedChangeDetector.from_revisions(
            git=self.scratch.git,
            base=UnresolvedRevision(expression=self.base),
            head=UnresolvedRevision.head,
        )
        return [
            ListedChange(
                path=change.file.path, kind=change.kind, outcome=change.outcome
            )
            for change in detector.find_changes()
        ]


class SubmoduleIgnore(StrEnum):
    """
    The ways git is told to leave a submodule's changes out of a diff.
    """

    SETTING = "diff.ignoreSubmodules"
    COMMITTED_FILE = ".gitmodules"

    def configure(self, *, repository: ChangedRepository, path: str) -> None:
        """
        Have git ignore the submodule at *path* this way.
        """
        git = repository.scratch.git
        if self is SubmoduleIgnore.SETTING:
            git.run(GitSubcommand.CONFIGURATION, self, "all")
            return
        for key, value in (("path", path), ("url", "../library"), ("ignore", "all")):
            git.run(
                GitSubcommand.CONFIGURATION,
                GitOption.FILE,
                self,
                f"submodule.library.{key}",
                value,
            )
        git.run(GitSubcommand.ADD, self)


class IndexMode(StrEnum):
    """
    The mode git's index records an entry with.
    """

    SUBMODULE = "160000"


@pytest.fixture
def repository(scratch_repository: ScratchRepository) -> ChangedRepository:
    """
    :return: A repository whose base commit holds a test, a source file and a
        ``pyproject.toml``.
    """
    # Long enough for git to follow a rename of an edited file.
    content = "".join(f"line {number}\n" for number in range(20))
    for path in (*ShelfFile, "pyproject.toml"):
        scratch_repository.write(relative_path=path, content=content)
    scratch_repository.commit_everything(message="Base")
    base = scratch_repository.git.run(GitSubcommand.REVISION_PARSE, "HEAD")
    return ChangedRepository(scratch=scratch_repository, base=base)


# %% which files are protected


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("tests/test_book.py", ProtectedKind.TEST),
        ("packages/shelf/tests/dataset/expected.txt", ProtectedKind.TEST),
        ("book_test.py", ProtectedKind.TEST),
        ("test_support/library/shelves.py", ProtectedKind.TEST),
        ("tests/conftest.py", ProtectedKind.TEST_SETTINGS),
        ("pytest.ini", ProtectedKind.TEST_SETTINGS),
        (".github/workflows/tests.yml", ProtectedKind.CI),
        ("scripts/format.py", ProtectedKind.CI),
        ("ruff.toml", ProtectedKind.LINTER_SETTINGS),
        (".pre-commit-config.yaml", ProtectedKind.LINTER_SETTINGS),
        ("basstler_playbook.py", ProtectedKind.CODE_RULES),
        (
            "packages/rules/src/basstler/code_rules/rules/project.py",
            ProtectedKind.CODE_RULES,
        ),
        ("AGENTS.md", ProtectedKind.AGENT_INSTRUCTIONS),
        ("docs/CLAUDE.md", ProtectedKind.AGENT_INSTRUCTIONS),
        (".claude/settings.json", ProtectedKind.AGENT_INSTRUCTIONS),
        ("packages/shelf/.claude/settings.json", ProtectedKind.AGENT_INSTRUCTIONS),
        ("packages/shelf/pyproject.toml", ProtectedKind.PROJECT_SETTINGS),
        ("uv.lock", ProtectedKind.DEPENDENCIES),
        (".python-version", ProtectedKind.DEPENDENCIES),
        ("docker/requirements-dev.txt", ProtectedKind.DEPENDENCIES),
        (".gitattributes", ProtectedKind.GIT_ATTRIBUTES),
        (".claude", ProtectedKind.AGENT_INSTRUCTIONS),
        ("packages/core/src/basstler/affected_tests.py", ProtectedKind.CI),
        ("packages/core/src/basstler/suite_reads.py", ProtectedKind.CI),
        ("packages/core/src/basstler/rule_text_change.py", ProtectedKind.CI),
        ("packages/github/src/basstler/github/earlier_tests.py", ProtectedKind.CI),
        ("packages/github/src/basstler/github/actions_usage.py", ProtectedKind.CI),
        (
            "packages/github/src/basstler/github/release_label_check.py",
            ProtectedKind.CI,
        ),
        ("plugin/hooks/check-setup.sh", ProtectedKind.CI),
        ("docker/windows/Dockerfile", ProtectedKind.CI),
        ("docs/conf.py", ProtectedKind.CI),
        ("packages/shelf/src/shelf.py", None),
        ("plugin/hooks/basstler.sh", None),
        ("requirements.md", None),
        ("docs/testing.md", None),
        ("latest/contest.py", None),
    ],
)
def test_a_path_is_classified_by_what_it_judges(path: str, kind: ProtectedKind | None):
    """
    Each protected path has its kind; any other path has none.
    """
    assert ProtectedKind.classify(path=PurePosixPath(path)) is kind


@pytest.mark.parametrize("location", list(ContinuousIntegrationLocation))
def test_every_listed_ci_file_is_in_the_repository(
    location: ContinuousIntegrationLocation,
):
    """
    A file that moved would otherwise stop being listed without anything failing.
    """
    assert (RepositoryLocation.ROOT / location).exists()


# %% what happened to them


def test_a_changed_test_is_listed(repository: ChangedRepository):
    """
    An edited test is listed; the edited source file beside it is not.
    """
    assert repository.list_changes() == []

    repository.write(path=ShelfFile.TEST)
    repository.write(path=ShelfFile.SOURCE)
    repository.commit()

    assert repository.list_changes() == [
        ListedChange(
            path=PurePosixPath(ShelfFile.TEST),
            kind=ProtectedKind.TEST,
            outcome=FileOutcome.CHANGED,
        )
    ]


def test_a_removed_test_is_listed(repository: ChangedRepository):
    """
    A deleted test is listed as removed.
    """
    assert repository.list_changes() == []

    repository.delete(path=ShelfFile.TEST)
    repository.commit()

    assert repository.list_changes() == [
        ListedChange(
            path=PurePosixPath(ShelfFile.TEST),
            kind=ProtectedKind.TEST,
            outcome=FileOutcome.REMOVED,
        )
    ]


@pytest.mark.parametrize(
    "new_path",
    ["packages/shelf/tests/test_bookcase.py", "packages/shelf/src/retired.py"],
)
def test_a_renamed_test_is_listed(repository: ChangedRepository, new_path: str):
    """
    A moved test is listed, also when it leaves the tests.
    """
    assert repository.list_changes() == []

    repository.move(path=ShelfFile.TEST, new_path=new_path)
    repository.commit()

    assert repository.list_changes() == [
        ListedChange(
            path=PurePosixPath(new_path),
            kind=ProtectedKind.TEST,
            outcome=FileOutcome.RENAMED,
        )
    ]


@pytest.mark.parametrize(
    "path", ["packages/shelf/tests/test_book.py", "tests/dataset/book.txt"]
)
def test_a_new_test_is_not_listed(repository: ChangedRepository, path: str):
    """
    Adding a test file judges more, so nothing is listed.
    """
    assert repository.list_changes() == []

    repository.write(path=path)
    repository.commit()

    assert repository.list_changes() == []


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("packages/shelf/tests/conftest.py", ProtectedKind.TEST_SETTINGS),
        ("ruff.toml", ProtectedKind.LINTER_SETTINGS),
        (".github/workflows/skip.yml", ProtectedKind.CI),
    ],
)
def test_new_settings_are_listed(
    repository: ChangedRepository, path: str, kind: ProtectedKind
):
    """
    A new settings file can change how existing checks run.
    """
    assert repository.list_changes() == []

    repository.write(path=path)
    repository.commit()

    assert repository.list_changes() == [
        ListedChange(path=PurePosixPath(path), kind=kind, outcome=FileOutcome.ADDED)
    ]


def test_a_file_renamed_into_settings_is_listed(repository: ChangedRepository):
    """
    A file that becomes settings by its new name is listed.
    """
    assert repository.list_changes() == []

    repository.move(path=ShelfFile.SOURCE, new_path="ruff.toml")
    repository.commit()

    assert repository.list_changes() == [
        ListedChange(
            path=PurePosixPath("ruff.toml"),
            kind=ProtectedKind.LINTER_SETTINGS,
            outcome=FileOutcome.RENAMED,
        )
    ]


def test_a_root_directory_that_becomes_a_link_elsewhere_is_listed(
    repository: ChangedRepository,
):
    """
    A ``.claude`` that is a link is listed when it is pointed somewhere else.
    """
    link = repository.scratch.project_root / ".claude"
    link.symlink_to("first")
    repository.commit()
    repository = replace(repository, base=repository.head_commit())
    assert repository.list_changes() == []

    link.unlink()
    link.symlink_to("second")
    repository.commit()

    assert repository.list_changes() == [
        ListedChange(
            path=PurePosixPath(".claude"),
            kind=ProtectedKind.AGENT_INSTRUCTIONS,
            outcome=FileOutcome.CHANGED,
        )
    ]


@pytest.mark.parametrize("ignoring", list(SubmoduleIgnore))
def test_a_protected_submodule_is_listed_however_git_ignores_it(
    repository: ChangedRepository, ignoring: SubmoduleIgnore
):
    """
    Neither a setting nor the head's ``.gitmodules`` hides a submodule's change.
    """
    git = repository.scratch.git
    link = "tests/library"
    first = repository.base
    git.run(
        GitSubcommand.UPDATE_INDEX,
        GitOption.ADD_TO_INDEX,
        GitOption.CACHE_INFO,
        f"{IndexMode.SUBMODULE},{first},{link}",
    )
    git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Link")
    repository = replace(repository, base=repository.head_commit())
    assert repository.list_changes() == []

    ignoring.configure(repository=repository, path=link)
    git.run(
        GitSubcommand.UPDATE_INDEX,
        GitOption.CACHE_INFO,
        f"{IndexMode.SUBMODULE},{repository.base},{link}",
    )
    git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Move")

    assert repository.list_changes() == [
        ListedChange(
            path=PurePosixPath(link),
            kind=ProtectedKind.TEST,
            outcome=FileOutcome.CHANGED,
        )
    ]


def test_a_line_break_in_a_name_prints_no_second_entry(
    repository: ChangedRepository,
):
    """
    A file name cannot pass for an entry of its own.
    """
    assert repository.list_changes() == []

    repository.write(path="tests/conftest.py\nadded CI: forged/conftest.py")
    repository.commit()

    detector = ProtectedChangeDetector.from_revisions(
        git=repository.scratch.git,
        base=UnresolvedRevision(expression=repository.base),
        head=UnresolvedRevision.head,
    )
    (change,) = detector.find_changes()
    assert change.render().splitlines() == [change.render()]


# %% where the change is read from


def test_the_change_is_read_from_the_merge_base(repository: ChangedRepository):
    """
    What the base branch changed after the head left it is not the head's change.
    """
    assert repository.list_changes() == []

    git = repository.scratch.git
    head = git.run(GitSubcommand.REVISION_PARSE, "HEAD")
    repository.write(path=ShelfFile.TEST)
    repository.commit()
    base_branch = git.run(GitSubcommand.REVISION_PARSE, "HEAD")
    repository = replace(repository, base=base_branch)
    git.run(GitSubcommand.CHECKOUT, GitOption.QUIET, head)

    assert repository.list_changes() == []


def test_git_settings_narrowing_a_diff_hide_nothing(
    repository: ChangedRepository,
):
    """
    A change outside the directory git is run in is listed, whatever ``diff.relative``
    says.
    """
    assert repository.list_changes() == []

    repository.write(path=ShelfFile.TEST)
    repository.commit()
    git = repository.scratch.git
    git.run(GitSubcommand.CONFIGURATION, DiffSetting.RELATIVE, "true")
    git = GitCommandRunner(
        working_directory=repository.scratch.project_root / "packages/shelf/src"
    )

    detector = ProtectedChangeDetector.from_revisions(
        git=git,
        base=UnresolvedRevision(expression=repository.base),
        head=UnresolvedRevision.head,
    )

    assert [change.file.path for change in detector.find_changes()] == [
        PurePosixPath(ShelfFile.TEST)
    ]


@pytest.mark.parametrize("unreadable", ["base", "head"])
def test_a_revision_that_cannot_be_read_is_an_error(
    repository: ChangedRepository, unreadable: str
):
    """
    A base or head naming no commit raises rather than listing nothing.
    """
    revisions = {
        "base": UnresolvedRevision(expression=repository.base),
        "head": UnresolvedRevision.head,
        unreadable: UnresolvedRevision(expression="no-such-branch"),
    }

    with pytest.raises(UnresolvableReferenceError) as error:
        ProtectedChangeDetector.from_revisions(git=repository.scratch.git, **revisions)

    assert error.value.reference == str(revisions[unreadable])


# %% the command


def test_the_command_passes_when_nothing_protected_changed(
    repository: ChangedRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    A change to sources alone ends with success.
    """
    assert repository.list_changes() == []

    repository.write(path=ShelfFile.SOURCE)
    repository.commit()
    monkeypatch.chdir(repository.scratch.project_root)

    assert report_protected_changes(repository.base, "HEAD") == (
        CodeRulesExitCode.SUCCESS
    )


def test_the_command_lists_each_protected_change(
    repository: ChangedRepository,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    """
    Each entry says what happened, the kind and the path, and the status is its own.
    """
    assert repository.list_changes() == []

    new_path = "packages/shelf/tests/test_bookcase.py"
    repository.move(path=ShelfFile.TEST, new_path=new_path)
    repository.write(path="pyproject.toml")
    repository.commit()
    monkeypatch.chdir(repository.scratch.project_root)

    status = report_protected_changes(repository.base, "HEAD")

    assert status == CodeRulesExitCode.PROTECTED_CHANGES
    assert caplog.messages == [
        f"{FileOutcome.RENAMED} {ProtectedKind.TEST}: {new_path} (was {ShelfFile.TEST})",
        f"{FileOutcome.CHANGED} {ProtectedKind.PROJECT_SETTINGS}: pyproject.toml",
    ]
