"""
The ``basstler recommender`` commands: checking the owner's priority policy and the plans
against it.
"""

from __future__ import annotations

import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml
from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.git.commit import GitCommit
from basstler.github.repository import GitHubAddress, Repository
from basstler.github.repository_option import RepositoryArguments, RepositoryOption
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.exceptions import UnknownManifestValue
from basstler.plan.structure import Plan
from basstler.plan.validation import PlanValidator
from basstler.plan_site.__main__ import HubSite, PlanSource
from basstler.plan_site.exceptions import NoRegistryNamed, RegistryFileMissing
from basstler.plan_site.hub import NotesBranch, PlanHub
from basstler.plan_site.local_commands import ServeSettings
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.daily_page_command import daily_page_app
from basstler.plan_site.private_page_command import private_page_app
from basstler.plan_site.private_ranking_command import private_ranking_app
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.plan_site.work_observation.state_gathering import StateGathering
from basstler.plan_site.work_past_command import work_past_app
from basstler.recommender.exceptions import PrivateFolderMissing
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.owner_identity import MergeCredit, OwnerIdentity
from basstler.recommender.observations import Observations
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.wording import CountedNoun
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% exit statuses


class RecommenderExitCode(ExitCode):
    """
    What a ``basstler recommender`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command did what it was asked.
    """

    UNDECLARED_FOCUS = 1
    """
    A plan or an item serves a focus area the policy does not declare.
    """


# %% the registry


def registry_of_checkout() -> Repository:
    """
    :raises NoRegistryNamed: If the checkout's notes name none.
    :return: The registry the notes of the working directory's checkout name.
    """
    registry = ServeSettings.registry_of_checkout(project_root=Path.cwd())
    if registry is None:
        raise NoRegistryNamed(working_directory=Path.cwd())
    return registry


# %% a hub's policy


@dataclass(frozen=True, kw_only=True)
class HubPriorityPolicy:
    """
    The priority policy the plans of one plan hub's repositories are ranked by.
    """

    hub: PlanHub
    """
    The hub file naming the repositories whose plans the policy ranks.
    """

    policy: PriorityPolicy
    """
    The policy kept beside the hub file.
    """

    @classmethod
    def from_registry(
        cls, *, registry: Repository | None, remote_root: str = GitHubAddress.WEB
    ) -> HubPriorityPolicy:
        """
        :param registry: The repository whose notes hold the policy and the hub file,
            ``None`` for the one the notes of the working directory's checkout name.
        :param remote_root: Where repositories are fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :raises NoRegistryNamed: If none is given and that checkout's notes name none.
        :raises RegistryUnreadableError: If the registry's notes branch cannot be
            fetched.
        :raises RegistryFileMissing: If the registry's notes lack either file.
        :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
        :return: The registry's policy beside its hub file.
        """
        registry = registry or registry_of_checkout()
        policy = HubSite.read_priority_policy(
            registry=registry, remote_root=remote_root
        )
        if policy is None:
            raise RegistryFileMissing(
                registry=registry, path=RecommenderProjectLocation.PRIORITY_POLICY
            )
        hub = PlanHub.from_registry(registry=registry, remote_root=remote_root)
        if hub is None:
            raise RegistryFileMissing(
                registry=registry, path=SiteProjectLocation.PLAN_HUB
            )
        return cls(hub=hub, policy=policy)

    def undeclared_focus_for_hub_plans(
        self, *, remote_root: str = GitHubAddress.WEB
    ) -> dict[str, tuple[UnknownManifestValue, ...]]:
        """
        :param remote_root: Where repositories are fetched from.
        :raises PlansCheckoutFailedError: If a repository's plans cannot be written out.
        :return: For each valid plan of the hub's repositories that serves an area the
            policy does not declare, by ``<owner>/<repository>/<plan>``, each such
            ``focus``. A repository whose notes cannot be fetched is left out.
        """
        with tempfile.TemporaryDirectory() as scratch:
            fetched = [
                NotesBranch.fetch(
                    repository=listed,
                    branch=self.hub.notes_branch,
                    remote_root=remote_root,
                    scratch=Path(scratch) / str(position),
                )
                for position, listed in enumerate(self.hub.listed_repositories)
            ]
            return {
                plan_path: found
                for notes in fetched
                if notes is not None
                for plan_path, found in self.undeclared_focus_for_notes_branch_plans(
                    notes=notes
                ).items()
            }

    def undeclared_focus_for_notes_branch_plans(
        self, *, notes: NotesBranch
    ) -> dict[str, tuple[UnknownManifestValue, ...]]:
        """
        :param notes: One repository's fetched notes branch.
        :raises PlansCheckoutFailedError: If its plans cannot be written out.
        :return: As :meth:`undeclared_focus_for_hub_plans`, for that repository's plans.
        """
        plans_directory = notes.check_out_plans()
        plan_directory = PlanDirectory(directory=plans_directory)
        undeclared: dict[str, tuple[UnknownManifestValue, ...]] = {}
        for source in PlanSource.every_plan_in(plans_directory=plans_directory):
            plan_path = f"{notes.repository}/{source.directory_name}"
            if PlanValidator(
                manifest=source.manifest, plan_directory=plan_directory
            ).problems:
                logger.warning(f"{plan_path} is not checked: it is not valid.")
                continue
            found = self.policy.undeclared_focus_of(
                plan=Plan.from_mapping(data=source.manifest)
            )
            if found:
                undeclared[plan_path] = found
        return undeclared


# %% reporting


def report_undeclared_focus(
    undeclared_by_plan: dict[str, tuple[UnknownManifestValue, ...]],
    policy: PriorityPolicy,
) -> RecommenderExitCode:
    """
    Print each ``focus`` a policy does not declare, and how to correct one.

    :param undeclared_by_plan: Each such ``focus``, by the plan holding it.
    :param policy: The policy they were checked against.
    :return: Whether any plan holds one.
    """
    if not undeclared_by_plan:
        return RecommenderExitCode.SUCCESS
    for plan_path, found in undeclared_by_plan.items():
        for focus in found:
            logger.error(f"{plan_path}: {focus.error_message()}")
    declared = ", ".join(policy.focus_area_names) or "none so far"
    logger.error(
        f"Name one of the policy's focus areas ({declared}), or declare the area in "
        f"focus_areas of {RecommenderProjectLocation.PRIORITY_POLICY.name}."
    )
    return RecommenderExitCode.UNDECLARED_FOCUS


# %% the commands

recommender_app = App(
    name="recommender",
    help="Rank what to work on next by the owner's priority policy.",
)
"""
The ``recommender`` command group.
"""

recommender_app.update(private_ranking_app)
recommender_app.update(daily_page_app)
recommender_app.update(private_page_app)
recommender_app.update(work_past_app)


@recommender_app.command(name="show-policy")
def show_policy(
    registry: RepositoryOption = None, remote_root: str = GitHubAddress.WEB.value
) -> RecommenderExitCode:
    """
    Print the priority policy the registry's notes hold, once it reads as valid.

    :param registry: The repository whose notes hold the policy and the hub file, by
        default the registry the checkout's notes name.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :raises NoRegistryNamed: If no registry is given and the checkout's notes name none.
    :raises RegistryFileMissing: If the registry's notes lack the policy or the hub file.
    :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
    """
    hub_policy = HubPriorityPolicy.from_registry(
        registry=registry, remote_root=remote_root
    )
    logger.info(hub_policy.policy.render().rstrip("\n"))
    return RecommenderExitCode.SUCCESS


@recommender_app.command(name="check-focus")
def check_focus(
    registry: RepositoryOption = None, remote_root: str = GitHubAddress.WEB.value
) -> RecommenderExitCode:
    """
    Name every plan and item, across the hub's repositories, whose ``focus`` is an area
    the registry's priority policy does not declare.

    :param registry: The repository whose notes hold the policy and the hub file, by
        default the registry the checkout's notes name.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :raises NoRegistryNamed: If no registry is given and the checkout's notes name none.
    :raises RegistryFileMissing: If the registry's notes lack the policy or the hub file.
    :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
    """
    hub_policy = HubPriorityPolicy.from_registry(
        registry=registry, remote_root=remote_root
    )
    return report_undeclared_focus(
        hub_policy.undeclared_focus_for_hub_plans(remote_root=remote_root),
        hub_policy.policy,
    )


@recommender_app.command(name="check-plan-focus")
def check_plan_focus(manifest: Path, policy: Path) -> RecommenderExitCode:
    """
    Name every ``focus`` of one valid plan, and of its items, that a priority policy
    file does not declare.

    :param manifest: The plan's ``plan.yaml``.
    :param policy: The priority policy file to check the plan against.
    :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
    """
    priority_policy = PriorityPolicy.from_yaml(text=TextFile(path=policy).read())
    plan = Plan.from_mapping(data=yaml.safe_load(TextFile(path=manifest).read()))
    undeclared = priority_policy.undeclared_focus_of(plan=plan)
    return report_undeclared_focus(
        {plan.id: undeclared} if undeclared else {}, priority_policy
    )


@recommender_app.command(name="gather-state")
def gather_state(
    *,
    private_folder: Path,
    registry: RepositoryOption = None,
    landing_repository: RepositoryArguments = (),
    remote_root: str = GitHubAddress.WEB.value,
    skipped_plan_version: tuple[str, ...] = (),
    rebuild: bool = False,
) -> None:
    """
    Look at every plan of the hub, its history, the merged code and the pull requests,
    and write what became of each piece of work into the private folder.

    A source that cannot be read is named, and what was seen of it before stays. The
    repositories looked at are kept in the folder, so the next look is quick.

    :param private_folder: The folder with the owner's private inputs.
    :param registry: The repository whose notes hold the hub file, by default the
        registry the checkout's notes name.
    :param landing_repository: Each repository the work of its forks ends up in; other
        repositories' work ends up on their own default branch.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :param skipped_plan_version: Each commit, by its full hash, whose saved plans are
        left out, such as one that saved a broken file.
    :param rebuild: Whether to leave the observations written before unread, such as
        when their file is broken.
    :raises PrivateFolderMissing: If there is no private folder.
    :raises pydantic.ValidationError: If the observations written before are broken and
        *rebuild* is not given.
    :raises yaml.YAMLError: If a saved plan that is not skipped is no YAML.
    :raises NoRegistryNamed: If no registry is given and the checkout's notes name none.
    :raises RegistryUnreadableError: If the registry was never read.
    :raises RegistryFileMissing: If the registry's notes lack the hub file.
    """
    if not private_folder.is_dir():
        raise PrivateFolderMissing(folder=private_folder)
    owner = OwnerIdentity.read_from(folder=private_folder)
    if not owner.is_known:
        logger.warning(
            f"{owner.file_name} names no commit_emails or commit_names, so nobody knows "
            "which merged pull requests are yours: those no plan holds are not counted"
        )
    observations = StateGathering.open_in(
        private_folder=private_folder,
        made_at=datetime.now(tz=UTC),
        remote_root=remote_root,
        registry=registry or registry_of_checkout(),
        landing_repositories=landing_repository,
        pull_requests=GitHubPullRequestSource.from_environment(
            reads_mergeable_states=True,
            reads_draft_mergeable_states=True,
            reads_changed_line_counts=True,
            reads_review_threads=True,
            reads_upstream_pull_requests=False,
        ),
        owner=owner,
        skipped_plan_commits=frozenset(
            GitCommit(object_hash=name) for name in skipped_plan_version
        ),
        previous=(
            Observations() if rebuild else Observations.read_from(folder=private_folder)
        ),
    ).observations()
    output = private_folder / observations.file_name
    observations.write_to(folder=private_folder)
    for source in observations.sources:
        if source.problem is not None:
            logger.warning(f"{source.name} could not be read: {source.problem}")
    ends = Counter(
        f"{work.end.state} ({work.end.certainty})"
        for work in observations.works
        if work.end is not None
    )
    work_count = CountedNoun(count=len(observations.works), singular="item").text
    logger.info(f"{work_count} looked at, in {output.as_posix()}")
    for name, count in ends.most_common():
        logger.info(f"  {count} {name}")
    session_merges = CountedNoun(
        count=sum(
            work.pull_request is not None
            and work.pull_request.merge_credit is MergeCredit.SESSION_COMMITS
            for work in observations.works
        ),
        singular="merged pull request",
    ).text
    logger.info(
        f"{session_merges} counted as yours by the commits of an assistant alone"
    )


if __name__ == "__main__":
    recommender_app()
