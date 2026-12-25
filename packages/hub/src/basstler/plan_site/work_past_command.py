"""
The experimental ``basstler recommender`` commands that learn from the work so far: what
it took, and how it was brought to an end.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from cyclopts import App, Parameter

from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import GitHubAddress
from basstler.github.repository_option import RepositoryArgument, RepositoryArguments
from basstler.plan_site.work_observation.state_gathering import StateGathering
from basstler.plan_site.work_observation.work_past_reading import WorkPastReading
from basstler.recommender.effort_estimate import EffortStudy
from basstler.recommender.exceptions import PrivateFolderMissing
from basstler.recommender.habit_review import HabitReview
from basstler.recommender.landed_elsewhere import LandedElsewhere
from basstler.recommender.owner_identity import OwnerIdentity
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_past import WorkGrouping, WorkPast
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% where the past is read


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class WorkPastSettings:
    """
    Where the past of the work is read from.
    """

    private_folder: Path
    """
    The folder with the owner's private inputs, which the result is written into.
    """

    policy: Path
    """
    The priority policy file.
    """

    registry: RepositoryArgument
    """
    The repository whose notes hold the hub file.
    """

    landing_repository: RepositoryArguments = ()
    """
    Each repository the work of its forks ends up in.
    """

    remote_root: str = GitHubAddress.WEB.value
    """
    Where repositories are fetched from: GitHub, or a directory standing in for it.
    """

    looked_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    """
    The moment the work is looked at, by default now.
    """

    def owner_policy(self) -> PriorityPolicy:
        """
        :raises pydantic.ValidationError: If the file breaks a rule of the policy.
        :return: The policy.
        """
        return PriorityPolicy.from_yaml(text=TextFile(path=self.policy).read())

    def work_past(self) -> WorkPast:
        """
        Read the past, and name each source that cannot be read and an unknown owner.

        :raises PrivateFolderMissing: If there is no private folder.
        :raises RegistryUnreadableError: If the registry was never read.
        :raises RegistryFileMissing: If the registry's notes lack the hub file.
        :raises pydantic.ValidationError: If a private file is broken.
        :return: What became of the work so far.
        """
        if not self.private_folder.is_dir():
            raise PrivateFolderMissing(folder=self.private_folder)
        gathering = StateGathering.open_in(
            private_folder=self.private_folder,
            made_at=self.looked_at,
            remote_root=self.remote_root,
            registry=self.registry,
            landing_repositories=self.landing_repository,
            pull_requests=GitHubPullRequestSource.from_environment(
                reads_check_states=False, reads_upstream_pull_requests=False
            ),
        )
        owner = OwnerIdentity.read_from(folder=self.private_folder)
        if not owner.is_known:
            logger.warning(
                f"No merged pull request counts as yours: write the names or addresses "
                f"you commit with into {owner.file_name}."
            )
        grouping = WorkGrouping.from_policy(policy=self.owner_policy())
        work_past = WorkPastReading(
            gathering=gathering, grouping=grouping, owner=owner
        ).work_past()
        for source in gathering.look.source_by_name.values():
            if source.problem is not None:
                logger.warning(f"{source.name} could not be read: {source.problem}")
        elsewhere = LandedElsewhere.read_from(folder=self.private_folder)
        return replace(
            work_past,
            merged_elsewhere=elsewhere.merged_pull_requests(grouping=grouping),
        )


# %% the commands

work_past_app = App(help="Learn from the work so far.")
"""
The commands, mounted in the ``recommender`` group.
"""


@work_past_app.command(name="estimate-effort")
def estimate_effort(settings: WorkPastSettings) -> None:
    """
    Try each rule for guessing the size of work on finished work, and write what came
    out into the private folder.

    Open work gets an estimate only when similar finished work guessed closer than one
    answer for all.

    :raises PrivateFolderMissing: If there is no private folder.
    :raises RegistryUnreadableError: If the registry was never read.
    :raises RegistryFileMissing: If the registry's notes lack the hub file.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    study = EffortStudy(past=settings.work_past(), policy=settings.owner_policy())
    estimates = study.estimates()
    estimates.write_to(folder=settings.private_folder)
    for comparison in estimates.rule_comparisons:
        logger.info(
            f"{comparison.rule_name}: {comparison.mean_sizes_off:.2f} sizes off on "
            f"average, {comparison.exact_count} of {comparison.case_count} right"
        )
    if not study.similar_work_is_better:
        logger.info(
            "Similar work guesses no better than one answer for all, so no open work "
            "gets an estimate."
        )
    output = settings.private_folder / estimates.file_name
    count = CountedNoun(count=len(estimates.works), singular="estimate").text
    logger.info(f"{count} in {output.as_posix()}")


@work_past_app.command(name="find-habits")
def find_habits(settings: WorkPastSettings) -> None:
    """
    Look for patterns in how work was started and ended, and write those the past shows
    into the private folder.

    :raises PrivateFolderMissing: If there is no private folder.
    :raises RegistryUnreadableError: If the registry was never read.
    :raises RegistryFileMissing: If the registry's notes lack the hub file.
    :raises pydantic.ValidationError: If a file read is broken.
    """
    findings = HabitReview(
        past=settings.work_past(), policy=settings.owner_policy()
    ).findings()
    findings.write_to(folder=settings.private_folder)
    for finding in findings.findings:
        logger.info(f"{finding.title} ({finding.basis})")
    output = settings.private_folder / findings.file_name
    count = CountedNoun(count=len(findings.findings), singular="finding").text
    logger.info(f"{count} in {output.as_posix()}")
