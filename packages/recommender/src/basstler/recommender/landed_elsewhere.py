"""
The owner's merged work in repositories the recommender cannot read itself, as their
private folder lists it.
"""

from __future__ import annotations

from pydantic import AwareDatetime, ConfigDict

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.owner_identity import RepositoryOfArea
from basstler.recommender.priority_policy import PolicySection
from basstler.recommender.private_inputs import PrivateInputs
from basstler.recommender.work_past import MergedPullRequest, WorkGrouping


class MergedElsewhere(PolicySection):
    """
    One merged pull request of the owner.
    """

    pull_request_number: int
    """
    Its number in its repository.
    """

    landed_at: AwareDatetime
    """
    When it was merged.
    """

    hand_written_line_count: int
    """
    The lines it adds and removes, without generated files, data and moved lines.
    """


class RepositoryElsewhere(RepositoryOfArea):
    """
    A repository with what the owner merged into it.
    """

    pull_requests: tuple[MergedElsewhere, ...]
    """
    Each merged pull request once.
    """


class LandedElsewhere(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.LANDED_ELSEWHERE.name)
):
    """
    Everything merged in such repositories, nothing while there is no file.
    """

    repositories: tuple[RepositoryElsewhere, ...] = ()
    """
    Each repository once.
    """

    def merged_pull_requests(
        self, *, grouping: WorkGrouping
    ) -> tuple[MergedPullRequest, ...]:
        """
        :param grouping: What tells the owner's tools from the rest.
        :return: Each merged pull request, for what the area of its repository says.
        """
        return tuple(
            MergedPullRequest(
                repository=listed.repository,
                pull_request_number=merged.pull_request_number,
                landed_at=merged.landed_at,
                hand_written_line_count=merged.hand_written_line_count,
                group=grouping.group_of_area(focus_area_name=listed.focus_area_name),
            )
            for listed in self.repositories
            for merged in listed.pull_requests
        )
