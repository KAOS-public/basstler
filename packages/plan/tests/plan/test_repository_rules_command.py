"""
Tests for basstler.plan.repository_rules_command: editing a repository's rules on its
notes branch.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pydantic
import pytest

from basstler.locations import ProjectLocation
from basstler.personal_notes.exceptions import (
    NotesPushUnconfirmedError,
    NotesRepositoryNotSavedToError,
)
from basstler.plan.repository_rules import RepositoryRule, RepositoryRules
from basstler.plan.repository_rules_command import (
    RepositoryRulesExitCode,
    import_rules,
    remove_rule,
    set_rule,
    show_rules,
)

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.executable_stubs import (
    NEEDS_STUB_AHEAD_OF_GIT_TOOLS,
    ExecutableStubDirectory,
)
from basstler_testing.saves_during_a_push import (
    SaveDuringPush,
    run_during_the_next_push,
)
from basstler_testing.scratch_repository import ScratchRepository

# %% the notes branch

RULES_FILE = PurePosixPath(ProjectLocation.PLAN_RULES)
"""
Where the rules file sits on the notes branch.
"""

STARTING_RULES = RepositoryRules.from_yaml(
    text=DatasetLocation.REPOSITORY_RULES.read_text(encoding="utf-8")
)
"""
The rules the notes branch starts with.
"""


@pytest.fixture
def rules_repository(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository, entered, whose notes branch carries the starting
        rules.
    """
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={RULES_FILE: DatasetLocation.REPOSITORY_RULES.read_text(encoding="utf-8")}
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)
    return scratch_repository


def published_rules(repository: ScratchRepository) -> RepositoryRules:
    """
    :return: The rules the notes remote carries now.
    """
    return RepositoryRules.from_yaml(
        text=repository.published_file(path=RULES_FILE) or ""
    )


# %% editing


class TestEditingRulesOnTheNotesBranch:
    """
    Each editing command pushes the rules it leaves to the notes remote.
    """

    def test_a_new_rule_is_pushed(self, *, rules_repository: ScratchRepository):
        added = RepositoryRule(identifier="secure", text="Least privilege.")

        status = set_rule(added.identifier, added.text)

        assert (status, published_rules(rules_repository)) == (
            RepositoryRulesExitCode.SUCCESS,
            STARTING_RULES.add_rule(rule=added),
        )

    def test_a_removed_rule_is_pushed(self, *, rules_repository: ScratchRepository):
        gone = STARTING_RULES.rules[0]

        status = remove_rule(gone.identifier)

        assert (status, published_rules(rules_repository)) == (
            RepositoryRulesExitCode.SUCCESS,
            STARTING_RULES.without(identifier=gone.identifier),
        )

    def test_removing_an_unknown_rule_changes_nothing(
        self, *, rules_repository: ScratchRepository
    ):
        status = remove_rule("missing")

        assert (status, published_rules(rules_repository)) == (
            RepositoryRulesExitCode.UNKNOWN_RULE,
            STARTING_RULES,
        )

    def test_imported_rules_are_pushed(self, *, rules_repository: ScratchRepository):
        """
        Every rule of the imported file is set on the notes remote.
        """
        imported = RepositoryRules.from_file(
            path=DatasetLocation.REPOSITORY_RULES_IMPORT
        )

        status = import_rules(DatasetLocation.REPOSITORY_RULES_IMPORT)

        assert (status, published_rules(rules_repository)) == (
            RepositoryRulesExitCode.SUCCESS,
            STARTING_RULES.add_rules(rules=imported),
        )

    def test_an_invalid_import_changes_nothing(
        self, *, rules_repository: ScratchRepository
    ):
        """
        A file that does not hold valid rules is refused before anything is pushed.
        """
        with pytest.raises(pydantic.ValidationError):
            import_rules(DatasetLocation.REPOSITORY_RULES_DUPLICATE_IDENTIFIER)

        assert published_rules(rules_repository) == STARTING_RULES


# %% a notes repository that does not answer

ADDED_LATER = RepositoryRule(identifier="later", text="Another session added this.")
"""
The rule only the notes repository's own copy of the rules holds.
"""


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
@pytest.mark.parametrize(
    "edit",
    [
        lambda: set_rule("secure", "Least privilege."),
        lambda: import_rules(DatasetLocation.REPOSITORY_RULES_IMPORT),
        lambda: remove_rule(STARTING_RULES.rules[0].identifier),
    ],
    ids=["set", "import", "remove"],
)
def test_an_edit_replaces_no_rules_it_could_not_read(
    rules_repository: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    monkeypatch: pytest.MonkeyPatch,
    edit: Callable[[], RepositoryRulesExitCode],
):
    """
    Where the notes repository misses a request, the branch's own upstream may hold an
    earlier copy, which is not what the edit changes.
    """
    rules_repository.track_notes_on_fork()
    latest = STARTING_RULES.add_rule(rule=ADDED_LATER)
    rules_repository.publish_origin_notes_branch(files={RULES_FILE: latest.render()})
    rules_repository.resolve_notes_remote_to(remote=Path("origin"))
    stub_bin.fail_one_fetch_from_origin(monkeypatch=monkeypatch, failing_fetch=1)

    with pytest.raises(NotesRepositoryNotSavedToError):
        edit()

    assert (
        RepositoryRules.from_yaml(
            text=rules_repository.origin_notes_file(path=RULES_FILE)
        )
        == latest
    )


@pytest.mark.parametrize(
    "edit",
    [
        lambda: set_rule("secure", "Least privilege."),
        lambda: remove_rule(STARTING_RULES.rules[0].identifier),
    ],
    ids=["set", "remove"],
)
def test_an_edit_that_may_have_arrived_is_not_said_to_have_failed(
    rules_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    edit: Callable[[], RepositoryRulesExitCode],
):
    """
    The push arrives, git reports it as failed, and nobody can look.
    """
    remote = rules_repository.notes_remote_path
    unreachable = remote.with_name("unreachable.git")
    run_during_the_next_push(
        rules_repository,
        monkeypatch,
        command=SaveDuringPush.ITS_OWN_COMMIT.command_pushing_it(
            repository=rules_repository,
            next_command=shlex.join(["mv", remote.as_posix(), unreachable.as_posix()]),
        ),
    )

    with pytest.raises(NotesPushUnconfirmedError):
        edit()


# %% showing


def test_the_rules_are_printed_as_the_file_renders_them(
    rules_repository: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """The rules are printed as the file renders them."""
    show_rules()

    assert capsys.readouterr().out.strip() == STARTING_RULES.render().strip()
