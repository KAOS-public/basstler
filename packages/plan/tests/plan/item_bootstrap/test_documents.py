"""
Tests for the plan documents an item is looked up in.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.commit import GitCommit
from basstler.git_option import GitOption
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import RemoteSubcommand
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import ForkCheckout

from basstler.git.commands import GitCommandFailed
from basstler.plan.item_bootstrap.documents import PlanDocuments, ProjectCheckout
from basstler.locations import ProjectLocation
from basstler.plan.item_bootstrap.exceptions import NotesBranchUnavailableError
from basstler.plan.model import ManifestKey

from basstler_testing.scratch_repository import ScratchRepository

# %% looking an item up by its branch

BRANCH_WITHOUT_ITEM_ID = "claude/work-without-an-id"

NOTES_COMMIT = "0123456789abcdef0123456789abcdef01234567"
"""
The personal-notes commit the documents claim to have been read at.
"""


def documents_holding_an_item_without_an_id() -> PlanDocuments:
    """:return: Plan documents whose one item names a branch but no id."""
    manifest_text = (
        f"{ManifestKey.IDENTIFIER.key}: some-plan\n"
        f"{ManifestKey.ITEMS.key}:\n"
        f"- {ManifestKey.BRANCH.key}: {BRANCH_WITHOUT_ITEM_ID}\n"
        f"  {ManifestKey.STATUS.key}: in progress\n"
    )
    return PlanDocuments(
        plan_identifier="some-plan",
        manifest_text=manifest_text,
        roadmap_text="",
        read_at=GitCommit(object_hash=NOTES_COMMIT),
    )


def test_an_item_with_no_id_is_found_by_its_branch():
    """
    An item with no id is found by its branch.
    """
    documents = documents_holding_an_item_without_an_id()

    item = documents.item(item_identifier=BRANCH_WITHOUT_ITEM_ID)

    assert item[ManifestKey.BRANCH.key] == BRANCH_WITHOUT_ITEM_ID


@pytest.mark.parametrize("written", ["5", "1.5", "true", "2027-01-02"])
def test_an_item_with_an_unquoted_id_is_found_by_its_text(written: str):
    """
    A command names an item by text.
    """
    documents = documents_holding_an_item_without_an_id()
    documents = replace(
        documents,
        manifest_text=f"{documents.manifest_text}  {ManifestKey.IDENTIFIER.key}: {written}\n",
    )
    (loaded,) = documents.manifest[ManifestKey.ITEMS.key]

    item = documents.item(item_identifier=str(loaded[ManifestKey.IDENTIFIER.key]))

    assert item == loaded


# %% finding the plan of a branch


@pytest.mark.usefixtures("session_in_another_project")
@pytest.mark.parametrize(
    ("branch", "plan_identifier"),
    [("claude/tracked-work", "some-plan"), ("claude/tracked", None)],
)
def test_the_plan_of_a_branch_is_read_from_the_checkouts_own_notes(
    notes_repository: ScratchRepository, branch: str, plan_identifier: str | None
):
    """
    A branch belongs to the plan the index lists it under, by its whole name, whichever
    project the session runs in.
    """
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.PLAN_BRANCH_INDEX,
        content="claude/tracked-work\tsome-plan\n",
    )
    checkout = ProjectCheckout(project_root=notes_repository.project_root)

    assert checkout.plan_tracking(branch=branch) == plan_identifier


def test_no_plan_tracks_a_branch_where_the_notes_hold_no_index(
    notes_repository: ScratchRepository,
):
    """
    A notes branch without plans has no index, so no plan tracks any branch.
    """
    checkout = ProjectCheckout(project_root=notes_repository.project_root)

    assert checkout.plan_tracking(branch="claude/tracked-work") is None


def test_a_plan_cannot_be_looked_up_where_no_remote_has_the_notes(
    scratch_repository: ScratchRepository,
):
    """
    A clone whose remote has no notes branch cannot say which plan tracks a branch.
    """
    checkout = ProjectCheckout(project_root=scratch_repository.project_root)

    with pytest.raises(NotesBranchUnavailableError):
        checkout.plan_tracking(branch="claude/tracked-work")


# %% a git command that fails


def test_a_failed_git_command_names_a_remote_url_by_its_address(tmp_path: Path):
    """
    Work can be opened against a remote given as a URL, which the failure then names.
    """
    token = "a-token-of-no-known-shape"

    with pytest.raises(GitCommandFailed) as failure:
        ProjectCheckout(project_root=tmp_path).branch_is_published(
            branch="work",
            remote=f"no-such-transport://user:{token}@github.com/owner/project",
        )

    assert "github.com/owner/project" in str(failure.value)
    assert token not in str(failure.value)


# %% whether a branch is published


def test_a_branch_whose_name_ends_in_the_item_s_is_another(
    fork_checkout: ForkCheckout,
):
    """
    The remote has only the longer name, so the item's branch is still to be published.
    """
    checkout = ProjectCheckout(project_root=fork_checkout.project_root)
    published = "someone/topic"
    checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/{published}",
    )

    assert {
        branch: checkout.branch_is_published(branch=branch, remote=RemoteName.ORIGIN)
        for branch in (published, "topic")
    } == {published: True, "topic": False}
