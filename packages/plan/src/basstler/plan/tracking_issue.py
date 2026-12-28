"""
A plan's tracking issue: the issue every structural change to the plan is announced on.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from basstler.class_property import classproperty
from basstler.github.client import GitHubClient
from basstler.github.issue import (
    MAXIMUM_ISSUES_PER_PAGE,
    Issue,
    IssueListing,
    IssueState,
    NewIssue,
)
from basstler.github.post import GitHubPost, PostSection
from basstler.github.repository import Repository
from basstler.github.tooling_labels import GitHubLabel
from basstler.plan.change import PlanChange
from basstler.plan.exceptions import TrackingIssueAlreadyRecordedError
from basstler.plan.item_bootstrap.documents import PlanDocuments, ProjectCheckout
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.model import ManifestKey, PlanManifest

# %% the post


class PlanTrackingPost(GitHubPost):
    """
    The body a plan's tracking issue is opened with.
    """

    purpose: Annotated[str, PostSection(label="Purpose")]
    """
    What the issue is for.
    """

    plan_address: Annotated[str, PostSection(label="Plan")]
    """
    Where the plan is read: its page on the plan site, else its manifest on the notes
    branch.
    """

    proposing_a_change: Annotated[str, PostSection(label="Proposing a change")]
    """
    How a structural change to the plan is made and announced.
    """


class PlanChangePost(GitHubPost):
    """
    The comment announcing a change to a plan on its tracking issue.
    """

    changes: Annotated[str, PostSection(label="Changes")]
    """
    The parts of the plan that changed, as :attr:`PlanChange.markdown` lists them.
    """

    reason: Annotated[str, PostSection(label="Why")]
    """
    Why the plan changed, and who agreed to it.
    """

    @classmethod
    def from_change(cls, *, change: PlanChange, reason: str) -> PlanChangePost:
        """
        :param change: The parts of the plan that changed.
        :param reason: Why the plan changed, and who agreed to it.
        :return: The post announcing the change.
        """
        return cls(changes=change.markdown, reason=reason)


# %% opening the issue


class NewPlanTrackingIssue(NewIssue):
    """
    A plan's tracking issue to open, labelled :attr:`GitHubLabel.PLAN_TRACKING` and
    titled :attr:`title_start` and the plan's id.
    """

    @classproperty
    def title_start(cls) -> str:
        """
        What every tracking issue's title starts with, whether or not it is labelled.
        """
        return f"[{GitHubLabel.PLAN_TRACKING}] "

    @classmethod
    def from_plan(
        cls, *, repository: Repository, plan_identifier: str, plan_address: str
    ) -> NewPlanTrackingIssue:
        """
        :param repository: The plan's default repository.
        :param plan_identifier: The plan's id.
        :param plan_address: Where the plan is read.
        :return: The plan's tracking issue, linking the plan.
        """
        return cls(
            repository=repository,
            title=f"{cls.title_start}{plan_identifier}",
            body=PlanTrackingPost(
                purpose=(
                    f"The coordination record of the plan `{plan_identifier}`: every "
                    "structural change to it is announced here. It is not a work item."
                ),
                plan_address=plan_address,
                proposing_a_change=(
                    "Ask a session to add, split, move or defer items. Once you "
                    "confirm the change, the session edits the plan and comments here "
                    "with what changed and why."
                ),
            ),
            labels=[GitHubLabel.PLAN_TRACKING],
        )

    @property
    def open_issues_path(self) -> str:
        """
        The listing of every open tracking issue on :attr:`repository`.
        """
        listing = IssueListing(
            labels=GitHubLabel.PLAN_TRACKING,
            state=IssueState.OPEN,
            per_page=MAXIMUM_ISSUES_PER_PAGE,
        )
        return self.repository.issue_listing_path(query=listing.query)

    def existing_or_opened(self, *, github: GitHubClient) -> Issue:
        """
        :param github: Lists and opens the issue.
        :return: The open tracking issue titled as this one, opened when there is none.
        """
        listed = (
            Issue.from_json(data=entry)
            for entry in github.get_entries(path=self.open_issues_path)
        )
        existing = next((issue for issue in listed if issue.title == self.title), None)
        if existing is not None:
            return existing
        return Issue.from_json(data=github.send(write=self))

    @classmethod
    def open_and_record(
        cls, *, plan_identifier: str, github: GitHubClient, project_root: Path
    ) -> Issue:
        """
        Open a plan's tracking issue, or take its open one, and record its number as the
        plan's ``tracking_issue`` on the personal-notes branch.

        :param plan_identifier: The plan's id.
        :param github: Lists and opens the issue.
        :param project_root: The repository to save the plan from.
        :raises TrackingIssueAlreadyRecordedError: If the plan already records one.
        :raises PlanAddressUnavailableError: If the plan has nowhere to be linked.
        :return: The recorded issue.
        """
        documents = PlanDocuments.load(
            plan_identifier=plan_identifier, project_root=project_root
        )
        manifest = PlanManifest(content=documents.manifest)
        recorded = manifest.content.get(ManifestKey.TRACKING_ISSUE.key)
        if recorded is not None:
            raise TrackingIssueAlreadyRecordedError(
                plan_identifier=plan_identifier, tracking_issue=recorded
            )
        issue = cls.from_plan(
            repository=manifest.default_repository,
            plan_identifier=plan_identifier,
            plan_address=ProjectCheckout(project_root=project_root).plan_address(
                plan_identifier=plan_identifier
            ),
        ).existing_or_opened(github=github)
        documents.save(
            manifest_text=ManifestText.from_text(
                manifest_text=documents.manifest_text
            ).set_top_level_field(
                manifest_key=ManifestKey.TRACKING_ISSUE,
                value=issue.number,
                following=ManifestKey.DEFAULT_REPOSITORY,
            ),
            roadmap_text=documents.roadmap_text,
            project_root=project_root,
        )
        return issue
