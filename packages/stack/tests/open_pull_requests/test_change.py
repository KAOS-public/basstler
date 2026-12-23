"""
Tests for what one branch changes and what merging it gives.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.open_pull_requests.change import ConflictKind, FileConflict, OwnChange

from basstler_testing.fork_checkout import UPSTREAM_BASE

from .opened_pile import OpenedPile

NOTES = "docs/notes.txt"
"""
A file on the default branch.
"""

START = "the first line of the notes\nthe second line of the notes\n"
"""
What :data:`NOTES` holds before anything changes it.
"""

# %% the change


@pytest.fixture
def notes_pile(opened_pile: OpenedPile) -> OpenedPile:
    """
    :return: A scratch fork whose default branch holds :data:`NOTES`.
    """
    opened_pile.land(files={NOTES: START})
    return opened_pile


def change_of(pile: OpenedPile, *, branch: str) -> OwnChange:
    """
    :param pile: A scratch fork.
    :param branch: A branch of it.
    :return: What the branch changes since it left the default branch.
    """
    git = pile.checkout.git
    return OwnChange(
        git=git,
        base_commit=git.merge_base(first=UPSTREAM_BASE, second=branch),
        head_commit=git.commit_at(reference=branch),
    )


def conflicts_after(
    pile: OpenedPile, *, ours: dict[str, str], theirs: dict[str, str]
) -> tuple[FileConflict, ...]:
    """
    :param pile: A scratch fork.
    :param ours: What a branch writes.
    :param theirs: What lands on the default branch meanwhile.
    :return: The conflicts of merging the branch.
    """
    pile.write(branch="work", start=UPSTREAM_BASE, files=ours)
    landed = pile.land(files=theirs)
    return change_of(pile, branch="work").merge_into(commit=landed).conflicts


def test_a_change_elsewhere_merges_without_conflict(notes_pile):
    """
    Two sides changing different files do not conflict.
    """
    assert (
        conflicts_after(
            notes_pile,
            ours={"docs/one.txt": "one side adds this file\n"},
            theirs={"docs/two.txt": "the other adds that one\n"},
        )
        == ()
    )


def test_lines_changed_on_both_sides_are_counted(notes_pile):
    """
    The line replaced and the two written for it are part of the conflict.
    """
    ours = START.replace("the first line", "our own\nfirst line")
    theirs = START.replace("the first line", "their first line")

    assert conflicts_after(notes_pile, ours={NOTES: ours}, theirs={NOTES: theirs}) == (
        FileConflict(
            path=PurePosixPath(NOTES), line_count=3, kind=ConflictKind.BOTH_CHANGE
        ),
    )


def test_lines_added_on_both_sides_can_both_be_kept(notes_pile):
    """
    A conflict without a replaced line is told apart from one that needs thought.
    """
    assert conflicts_after(
        notes_pile,
        ours={NOTES: f"{START}a line only we add here\n"},
        theirs={NOTES: f"{START}a line only they add here\n"},
    ) == (
        FileConflict(
            path=PurePosixPath(NOTES), line_count=1, kind=ConflictKind.BOTH_ADD
        ),
    )


def test_every_changed_line_of_a_deleted_file_conflicts(notes_pile):
    """
    A file the default branch deleted has no text to merge the change into.
    """
    notes_pile.write(
        branch="work", start=UPSTREAM_BASE, files={NOTES: f"{START}one more line\n"}
    )
    checkout = notes_pile.checkout
    checkout.run_git("checkout", "--quiet", UPSTREAM_BASE)
    checkout.run_git("rm", "--quiet", NOTES)
    checkout.run_git("commit", "--quiet", "-m", "delete the notes")

    merged = change_of(notes_pile, branch="work").merge_into(
        commit=checkout.run_git("rev-parse", "HEAD")
    )

    assert merged.conflicts == (
        FileConflict(
            path=PurePosixPath(NOTES), line_count=1, kind=ConflictKind.BOTH_CHANGE
        ),
    )


def test_a_file_added_to_a_moved_folder_stays_where_git_puts_it(notes_pile):
    """
    A folder the default branch moved takes the new file along.
    """
    notes_pile.write(
        branch="work",
        start=UPSTREAM_BASE,
        files={"docs/added.txt": "a file the change adds\n"},
    )
    checkout = notes_pile.checkout
    checkout.run_git("checkout", "--quiet", UPSTREAM_BASE)
    checkout.run_git("mv", "docs", "handbook")
    checkout.run_git("commit", "--quiet", "-m", "move the folder")

    merged = change_of(notes_pile, branch="work").merge_into(
        commit=checkout.run_git("rev-parse", "HEAD")
    )

    assert merged.conflicts == (
        FileConflict(
            path=PurePosixPath("handbook/added.txt"),
            line_count=0,
            kind=ConflictKind.FOLDER_MOVED,
        ),
    )


# %% whether it is there already


def test_a_change_landed_in_other_commits_is_already_there(notes_pile):
    """
    What counts is what the files hold, not which commit wrote it.
    """
    added = {"docs/added.txt": "a file the change adds\n"}
    notes_pile.write(branch="work", start=UPSTREAM_BASE, files=added)
    landed = notes_pile.land(files=added | {NOTES: f"{START}something else as well\n"})

    assert change_of(notes_pile, branch="work").is_already_in(commit=landed)


def test_a_change_landed_in_part_is_not_already_there(notes_pile):
    """
    One missing line is enough.
    """
    notes_pile.write(
        branch="work",
        start=UPSTREAM_BASE,
        files={"docs/added.txt": "a line that lands\nand one that does not\n"},
    )
    landed = notes_pile.land(files={"docs/other.txt": "a line that lands\n"})

    assert not change_of(notes_pile, branch="work").is_already_in(commit=landed)


def test_a_moved_line_is_not_new(notes_pile):
    """
    Only lines the starting point has nowhere count as new.
    """
    notes_pile.write(
        branch="work",
        start=UPSTREAM_BASE,
        files={"docs/copy.txt": f"{START}a line nobody wrote before\n"},
    )

    assert change_of(notes_pile, branch="work").new_lines == {
        "a line nobody wrote before"
    }
