"""
A fork whose notes hold plans, and the repository its work ends up in.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from basstler.git.commit import GitCommit
from basstler.github.repository import Repository
from basstler.plan.dependencies import ItemReference
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.work_observation.state_gathering import StateGathering
from basstler.recommender.owner_identity import OwnerIdentity
from basstler.recommender.observations import Observations, ObservedWork
from basstler_testing.manifest_builders import PLAN_UNDER_TEST_ID
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .dated_repository import DatedNotes, DatedRepository

FIRST_DAY = date(2030, 1, 7)
"""
The day the repositories begin.
"""

LOOK = datetime(2030, 3, 1, 18, tzinfo=UTC)
"""
When the work is looked at.
"""

FORK = Repository(owner="someone", name="robot")
"""
The fork the work is done in.
"""

UPSTREAM = Repository(owner="team", name="robot")
"""
The repository the fork's work ends up in.
"""


@dataclass(kw_only=True)
class ObservedWorld:
    """
    A fork, its notes and its upstream, looked at into one private folder.
    """

    remote_root: Path
    """
    The directory standing in for GitHub.
    """

    private_folder: Path
    """
    The owner's private folder.
    """

    upstream: DatedRepository
    """
    The repository the fork's work ends up in.
    """

    fork: DatedRepository
    """
    The fork, its default branch checked out.
    """

    notes: DatedNotes
    """
    The registry's notes, in a repository of their own so that saving a plan never
    changes the branch checked out in the fork.
    """

    pull_requests: RecordedPullRequestSource = field(
        default_factory=RecordedPullRequestSource
    )
    """
    The pull requests that exist.
    """

    landing_repositories: tuple[Repository, ...] = (UPSTREAM,)
    """
    The repositories named as the end of other repositories' work.
    """

    owner: OwnerIdentity = OwnerIdentity()
    """
    Whose work is counted.
    """

    skipped_plan_commits: frozenset[GitCommit] = frozenset()
    """
    The commits whose saved plans are left out.
    """

    def look(
        self,
        *,
        made_at: datetime = LOOK,
        look_type: type[StateGathering] = StateGathering,
    ) -> Observations:
        """
        :param made_at: When the look is.
        :param look_type: What is looked at.
        :return: What is seen, which the next look builds on.
        """
        observations = look_type.open_in(
            private_folder=self.private_folder,
            made_at=made_at,
            remote_root=self.remote_root.as_posix(),
            registry=self.notes.dated_repository.repository,
            landing_repositories=self.landing_repositories,
            pull_requests=self.pull_requests,
            owner=self.owner,
            previous=Observations.read_from(folder=self.private_folder),
            skipped_plan_commits=self.skipped_plan_commits,
        ).observations()
        observations.write_to(folder=self.private_folder)
        return observations

    def reference_of(
        self, *, item_identifier: str, plan_id: str = PLAN_UNDER_TEST_ID
    ) -> ItemReference:
        """
        :param item_identifier: An item.
        :param plan_id: Its plan.
        :return: The item as the observations name it.
        """
        return ItemReference(
            notes_repository=self.notes.dated_repository.repository,
            plan_id=plan_id,
            item_identifier=item_identifier,
        )

    def observed(
        self, *, item_identifier: str, made_at: datetime = LOOK
    ) -> ObservedWork | None:
        """
        :param item_identifier: An item of the plan under test.
        :param made_at: When to look.
        :return: What a new look sees of it, ``None`` when nothing is said of it.
        """
        reference = self.reference_of(item_identifier=item_identifier)
        return next(
            (
                work
                for work in self.look(made_at=made_at).works
                if work.work == reference
            ),
            None,
        )


@pytest.fixture
def observed_world(tmp_path: Path) -> ObservedWorld:
    """
    :return: The world on its first day, with a hub file and no plan.
    """
    remote_root = tmp_path / "remotes"
    private_folder = tmp_path / "private"
    private_folder.mkdir()
    upstream = DatedRepository.create_under(
        remote_root=remote_root, repository=UPSTREAM
    )
    upstream.commit(subject="Begin", day=FIRST_DAY)
    fork = upstream.fork_under(remote_root=remote_root, repository=FORK)
    notes_repository = DatedRepository.create_under(
        remote_root=remote_root, repository=Repository(owner="someone", name="notes")
    )
    notes_repository.commit(subject="Begin the notes", day=FIRST_DAY)
    notes = DatedNotes.begin_in(dated_repository=notes_repository)
    notes.save_hub(
        hub=PlanHub(
            site_url="https://plans.example",
            registry=str(notes_repository.repository),
            repositories=[str(notes_repository.repository)],
        ),
        day=FIRST_DAY,
    )
    return ObservedWorld(
        remote_root=remote_root,
        private_folder=private_folder,
        upstream=upstream,
        fork=fork,
        notes=notes,
    )
