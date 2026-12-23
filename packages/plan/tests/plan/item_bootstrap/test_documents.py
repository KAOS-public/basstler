"""
Tests for the plan documents an item is looked up in.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import ForkCheckout

from basstler.git.commands import GitCommandFailed
from basstler.plan.item_bootstrap.documents import PlanDocuments, ProjectCheckout
from basstler.plan.model import ManifestKey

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
        read_at=NOTES_COMMIT,
    )


def test_an_item_with_no_id_is_found_by_its_branch():
    """
    An item with no id is found by its branch.
    """
    documents = documents_holding_an_item_without_an_id()

    item = documents.item(item_identifier=BRANCH_WITHOUT_ITEM_ID)

    assert item[ManifestKey.BRANCH.key] == BRANCH_WITHOUT_ITEM_ID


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
        "push", "--quiet", RemoteName.ORIGIN, f"HEAD:refs/heads/{published}"
    )

    assert {
        branch: checkout.branch_is_published(branch=branch, remote=RemoteName.ORIGIN)
        for branch in (published, "topic")
    } == {published: True, "topic": False}
