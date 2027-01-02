"""
The ``basstler recommender`` commands: printing the day's tasks, and checking the owner's
priority policy and the plans against it.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import yaml
from cyclopts import App, Parameter
from cyclopts.types import ExistingFile

from basstler.exit_codes import ExitCode
from basstler.github.client import RetryPolicy
from basstler.github.repository import GitHubAddress, Repository
from basstler.github.repository_option import RepositoryOption
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.exceptions import UnknownManifestValue
from basstler.plan.structure import Plan
from basstler.plan.validation import PlanValidator
from basstler.plan_site.__main__ import HubSite, PlanSource, SiteFile
from basstler.plan_site.site_repository import PlanSiteCommand
from basstler.plan_site.exceptions import (
    NoRegistryNamed,
    RankingOutdated,
    RankingUnreadable,
    RegistryFileMissing,
)
from basstler.plan_site.answered_day import AnsweredDay
from basstler.plan_site.hub import NotesBranch, PlanHub
from basstler.plan_site.local_commands import ServeSettings
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.published_site import SiteFileClient
from basstler.plan_site.recommendations import DatedRanking, Recommendations
from basstler.recommender.day_list import DayList
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.answer_store import AnswerStore
from basstler.recommender.work_answer import AnswerLog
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


# %% the registry a command reads


def named_registry(registry: Repository | None) -> Repository:
    """
    :param registry: The registry a command was given, ``None`` for the one the notes of
        the working directory's checkout name.
    :return: That registry.
    :raises NoRegistryNamed: If none is given and that checkout's notes name none.
    """
    found = registry or ServeSettings.registry_of_checkout(project_root=Path.cwd())
    if found is None:
        raise NoRegistryNamed(working_directory=Path.cwd())
    return found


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
        :raises RegistryFileMissing: If the registry's notes lack the hub file.
        :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
        :return: The registry's policy, else the default one, beside its hub file.
        """
        registry = named_registry(registry)
        policy = HubSite.read_priority_policy(
            registry=registry, remote_root=remote_root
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


# %% the published ranking


@dataclass(frozen=True, kw_only=True)
class PublishedRanking:
    """
    The ranking of what to work on next, as a registry's plan site publishes it.
    """

    registry: Repository
    """
    The repository whose hub file names the site.
    """

    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)
    """
    When a read is asked again: the site answered with a server error or did not
    answer, a refused connection and a redirect loop among these.
    """

    def read(self, *, remote_root: str = GitHubAddress.WEB) -> Recommendations:
        """
        :param remote_root: Where the registry's notes are fetched from.
        :return: The ranking of the site's latest build, which holds the diverse day.
        :raises RegistryFileMissing: If the registry's notes hold no hub file.
        :raises RankingOutdated: If an older release made the site's ranking.
        :raises RankingUnreadable: If the hub file names no site, or the site gives no
            ranking.
        """
        hub = self.readable_hub(remote_root=remote_root)
        answer = SiteFileClient(
            api_root=SiteFileClient.requested_address(
                address=hub.site_address.hub_url
            ).rstrip("/"),
            retry_policy=self.retry_policy,
        ).attempt_get(path=SiteFile.RECOMMENDATIONS.as_posix())
        ranking = Recommendations.from_published_file(content=answer.body)
        if ranking is not None:
            return ranking
        dated = DatedRanking.from_published_file(content=answer.body)
        if dated is not None:
            raise RankingOutdated(
                registry=self.registry,
                site_url=hub.site_url,
                built_at=dated.built_at,
                build_command=PlanSiteCommand.BUILD_START,
            )
        raise RankingUnreadable(
            registry=self.registry, site_url=hub.site_url, failure=answer.failure
        )

    def readable_hub(self, *, remote_root: str) -> PlanHub:
        """
        :param remote_root: Where the registry's notes are fetched from.
        :return: The registry's hub file, naming a site that can be read.
        :raises RegistryFileMissing: If the registry's notes hold no hub file.
        :raises RankingUnreadable: If the hub file names no such site.
        """
        hub = PlanHub.from_registry(registry=self.registry, remote_root=remote_root)
        if hub is None:
            raise RegistryFileMissing(
                registry=self.registry, path=SiteProjectLocation.PLAN_HUB
            )
        if hub.site_address is None:
            raise RankingUnreadable(registry=self.registry, site_url=None)
        if not SiteFileClient.can_read(address=hub.site_url):
            raise RankingUnreadable(registry=self.registry, site_url=hub.site_url)
        return hub


@dataclass(frozen=True, kw_only=True)
class RankingSource:
    """
    Where a command reads the ranking: a file, else a registry's published site.
    """

    file: Path | None
    """
    A ``recommendations.json`` a site build wrote, ``None`` for the published one.
    """

    registry: Repository | None
    """
    The repository whose hub file names the site, ``None`` for the one the checkout's
    notes name.
    """

    remote_root: str
    """
    Where repositories are fetched from.
    """

    def read(self) -> Recommendations:
        """
        :return: The ranking.
        :raises NoRegistryNamed: If neither is named, nor by the checkout's notes.
        :raises RankingUnreadable: If the site gives no ranking this release reads.
        :raises RankingFileUnreadable: If the file holds no such ranking.
        """
        if self.file is not None:
            return Recommendations.from_file(path=self.file)
        return PublishedRanking(registry=named_registry(self.registry)).read(
            remote_root=self.remote_root
        )


# %% how the day is printed


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class DayListOptions:
    """
    What ``next`` reads the day from, and how it prints it.
    """

    ranking: ExistingFile | None = None
    """
    A ``recommendations.json`` a site build wrote, read in place of the published one.
    """

    answers: ExistingFile | None = None
    """
    The log of answers whose put-off tasks the day leaves out, by default the one in the
    user's configuration directory, if there is one.
    """

    is_json: Annotated[bool, Parameter(name="--json", negative="")] = False
    """
    Whether the day is printed as JSON, for other programs.
    """

    @property
    def answer_log(self) -> AnswerLog | None:
        """
        The log of :attr:`answers`, ``None`` when there is none.
        """
        if self.answers is not None:
            return AnswerLog.from_file(path=self.answers)
        store = AnswerStore.from_current_user()
        return store.read() if store.log_path.exists() else None

    def day_list_of(self, *, ranking: Recommendations) -> DayList:
        """
        :param ranking: A ranking.
        :return: Its diverse day, filled as :attr:`answer_log` asks.
        :raises AnswerLogUnreadable: If that file holds no log this release reads.
        """
        answer_log = self.answer_log
        if answer_log is None:
            return ranking.day_list_of(day=ranking.diverse_day)
        return AnsweredDay(
            recommendations=ranking,
            answer_log=answer_log,
            read_at=datetime.now(UTC),
        ).day_list

    def printed_form_of(self, *, day_list: DayList) -> str:
        """
        :param day_list: The day.
        :return: The day as :attr:`is_json` asks for it.
        """
        if self.is_json:
            return json.dumps(day_list.to_json(), indent=2)
        return day_list.text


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


@recommender_app.command(name="next")
def print_next_tasks(
    registry: RepositoryOption = None,
    remote_root: str = GitHubAddress.WEB.value,
    options: DayListOptions | None = None,
) -> RecommenderExitCode:
    """
    Print the day's tasks from the ranking the plan site publishes, in the order of the
    policy's slots, each with the command or the page that takes it up.

    :param registry: The repository whose hub file names the site, by default the
        registry the checkout's notes name.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :param options: Which ranking is read, and how the day is printed; ``None`` for the
        published one, printed as text.
    :raises NoRegistryNamed: If no registry is given and the checkout's notes name none.
    :raises RegistryFileMissing: If the registry's notes hold no hub file.
    :raises RankingUnreadable: If the registry's site gives no ranking this release
        reads.
    :raises RankingFileUnreadable: If the file named holds no such ranking.
    :raises AnswerLogUnreadable: If the file of answers holds no such log.
    """
    chosen = options or DayListOptions()
    ranking = RankingSource(
        file=chosen.ranking, registry=registry, remote_root=remote_root
    ).read()
    day_list = chosen.day_list_of(ranking=ranking)
    logger.info(chosen.printed_form_of(day_list=day_list))
    return RecommenderExitCode.SUCCESS


@recommender_app.command(name="show-policy")
def show_policy(
    registry: RepositoryOption = None, remote_root: str = GitHubAddress.WEB.value
) -> RecommenderExitCode:
    """
    Print the priority policy the registry's notes hold, once it reads as valid. Without
    a policy or a registry, print the default one and how to replace it.

    :param registry: The repository whose notes hold the policy and the hub file, by
        default the registry the checkout's notes name.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :raises RegistryUnreadableError: If the registry's notes branch cannot be fetched.
    :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
    """
    selection = RepositorySelection(
        registry=registry
        or ServeSettings.registry_of_checkout(project_root=Path.cwd()),
        remote_root=remote_root,
    )
    policy = selection.priority_policy()
    logger.info(policy.render().rstrip("\n"))
    if policy.default_policy_notice is not None:
        logger.warning(policy.default_policy_notice)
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
    :raises RegistryFileMissing: If the registry's notes lack the hub file.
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


if __name__ == "__main__":
    recommender_app()
