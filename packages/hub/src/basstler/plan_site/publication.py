"""
Publish a repository's plans on the user's plan site, and start the site's build on every
push to its notes branch and every change of a pull request's state.

Usage::

    "${BASSTLER_PYTHON}" -m basstler.plan_site.publication \\
        [--site-repository <owner/name>] [--branch-or-tag <branch or tag>]
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.git.base_and_head import BaseAndHead
from basstler.git.remote_branch import RemoteBranch
from basstler.git.branch import Branch
from basstler.exit_codes import CommandFailure, StackExitCode
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import RemoteSubcommand
from basstler.github.cron_expression import CronExpression
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.actions_settings import ActionsSecretRead, StoredSecretMetadata
from basstler.github.remote import GitHubRemote
from basstler.github.exceptions import GitHubCallFailed
from basstler.github.client import (
    GitHubFullClient,
    GitHubRestClient,
    RetryPolicy,
)
from basstler.github.repository import GitHubAddress, Repository
from basstler.github.repository_details import RepositoryDetails, RepositoryDetailsRead
from basstler.github.repository_resources import ResourceReading
from basstler.github.run_listing import RunListing
from basstler.locations import (
    ClaudeCodeVariable,
    ProjectLocation,
)
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.personal_notes.branch import NotesToSave
from basstler.plan_site.locations import SiteWorkflowLocation, SiteProjectLocation
from basstler.plan_site.environment import SiteBasstlerVariable
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan_site.build_start import SiteAccess
from basstler.plan_site.exceptions import (
    NotesRepositoryUnresolvedError,
    PublicationPushRefusedError,
    SiteRepositoryUnreachableError,
)
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.site_read import SiteReadFix
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.user_steps import (
    LocalSiteRecommendation,
    MergeWorkflowRemovalPullRequest,
    PendingStep,
    PrivateRepositoryAccess,
    UserStep,
    UserSteps,
)
from basstler.plan_site.workflows import (
    DailyBuildWorkflow,
    DispatchWorkflow,
    PlanSiteSecret,
    PlanSiteWorkflow,
    SiteWorkflow,
)
from basstler.review_triage.viewed_setup import MarkViewedSetup
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    RegularExpression,
    Separator,
)
from basstler.setup.steps import resolve_repository
from basstler.standard_streams import StandardStreamHandler
from basstler.upstream_reviews.action.branch import BasstlerSource
from basstler.git_option import GitOption

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

PUBLICATION_COMMAND = f'"${{{SiteBasstlerVariable.PYTHON}}}" -m {__spec__.name}'
"""
The command line that publishes again, once this session reaches the site repository.
"""

# %% the notes repository on GitHub


# %% publishing


class SymbolicReferenceListing(StrEnum):
    """
    The text of the line ``git ls-remote --symref`` lists a symbolic reference on.
    """

    BRANCH_GROUP = "branch"
    """
    The name the default branch is read back under.
    """

    @staticmethod
    def default_branch_line() -> re.Pattern[str]:
        r"""
        >>> pattern = SymbolicReferenceListing.default_branch_line()
        >>> line = pattern.search("ref: refs/heads/main\tHEAD")
        >>> line[SymbolicReferenceListing.BRANCH_GROUP]
        'main'

        :return: The line naming the branch a remote's ``HEAD`` points at.
        """
        return RegularExpression.sequence(
            Anchor.LINE_START,
            f"ref: {ReferenceNamespace.BRANCHES}/",
            CharacterClass.NON_WHITESPACE.one_or_more().captured_as(
                group=SymbolicReferenceListing.BRANCH_GROUP
            ),
            Separator.WHITESPACE.one_or_more(),
            SymbolicReference.HEAD,
            Anchor.LINE_END,
        ).compiled()


@dataclass(frozen=True, kw_only=True)
class RepositoryVisibilities:
    """
    The repositories the site's build reads that are not known to be public.
    """

    private_repositories: tuple[Repository, ...]
    """
    Those GitHub says are private.
    """

    unreadable_repositories: dict[Repository, GitHubCallFailed]
    """
    Those whose visibility could not be read, with why.
    """


@dataclass(kw_only=True)
class PublicationReport:
    """
    What one run of :meth:`PlanSitePublication.publish` changed and left to the user.
    """

    site_url: str
    """
    The address the site is served from.
    """

    written: list[str] = field(default_factory=list)
    """
    What was written, one line each.
    """

    pending: list[PendingStep] = field(default_factory=list)
    """
    The steps left to the user, in the order to take them.
    """

    skipped: list[str] = field(default_factory=list)
    """
    What was left out on purpose, one line each, with why.
    """

    recommendations: list[str] = field(default_factory=list)
    """
    What is worth doing but not needed to publish, one line each.
    """

    mark_viewed: MarkViewedSetup | None = None
    """
    Setting the notes repository's Actions up to mark files viewed, once run; ``None``
    when that was not asked for.
    """

    mark_viewed_report: str = ""
    """
    What setting it up came to, as Markdown, empty when it was not asked for.
    """

    @property
    def complete(self) -> bool:
        """
        :return: Whether nothing is left to the user and every step of marking files
            viewed that was asked for is in place.
        """
        return not self.pending and (
            self.mark_viewed is None or self.mark_viewed.is_complete
        )

    def add_pending(self, *, step: PendingStep | None) -> None:
        """
        :param step: A step to leave to the user, ``None`` where there is none to add.
        """
        if step is not None:
            self.pending.append(step)

    def render(self) -> str:
        """:return: The report as it is printed."""
        lines = [f"Plan site: {self.site_url}"]
        lines.extend(f"- {line}" for line in self.written or ["nothing to write"])
        lines.extend(f"- skipped: {line}" for line in self.skipped)
        lines.extend(f"Recommended: {line}" for line in self.recommendations)
        if self.pending:
            lines.append("Left to you - run this command again once they are done:")
            lines.extend(step.render() for step in self.pending)
        if self.mark_viewed_report:
            lines.extend(["", self.mark_viewed_report])
        return "\n".join(lines)


@dataclass(frozen=True, kw_only=True)
class PlanSitePublication:
    """
    Publishing one repository's plans on the user's plan site.
    """

    git: GitCommandRunner
    """
    The clone to work in.
    """

    notes_remote: str
    """
    The remote the notes branch lives on, as a remote name or a URL, pointing at
    :attr:`DispatchWorkflow.notes_repository`.
    """

    dispatch_workflow: DispatchWorkflow
    """
    The notes branch's workflow, naming the notes repository, its notes branch and the
    site repository.
    """

    site_workflow: SiteWorkflow
    """
    The site repository's workflow, whose registry an existing one's replaces.
    """

    github: GitHubFullClient
    """
    What reads repositories, their workflow runs and the site's secrets from GitHub, and
    opens the pull request removing the merge workflow.
    """

    remote_root: str = GitHubAddress.WEB
    """
    Where repositories other than the notes repository are fetched from and pushed to,
    as :meth:`Repository.clone_url_under` takes it.
    """

    initial_branch: str = "main"
    """
    The branch the site workflow goes on when the site repository has none yet.
    """

    merge_workflow_branch: str = "basstler/plan-site-merge"
    """
    The branch the merge workflow's removal waits on until its pull request merges.
    """

    in_cloud_session: bool = False
    """
    Whether this runs in a Claude Code cloud session, whose user has no terminal on it.
    """

    mark_viewed_on: Repository | None = None
    """
    The repository whose pull requests' mechanical files the notes repository's
    Actions are also set up to mark viewed; without a :attr:`reviews_schedule` either,
    ``None`` sets nothing up for it.
    """

    reviews_schedule: CronExpression | None = None
    """
    When those Actions also mark every pull request the token's owner reviews, ``None``
    for only when asked.
    """

    github_retry_policy: RetryPolicy = RetryPolicy(
        retries=4, first_delay=timedelta(seconds=2)
    )
    """
    How the command's GitHub client asks a read again after a server error: it runs
    once, by hand, so it waits longer for GitHub to recover than the client's default.
    """

    site_attachment_benefit: str = (
        "publication then tells whether the site repository exists and writes its "
        "workflow"
    )
    """
    What attaching the site repository to a cloud session gives the user, said when
    asking them to allow it.
    """

    @classmethod
    def from_notes(
        cls,
        *,
        notes: PersonalNotesBranch,
        branch_or_tag: str,
        site: SiteRepository | None,
        mark_viewed_on: Repository | None = None,
        reviews_schedule: CronExpression | None = None,
    ) -> PlanSitePublication:
        """
        :param notes: The notes branch to publish.
        :param branch_or_tag: The basstler branch or release tag the site's build runs.
        :param site: The site it is published on, ``None`` for its owner's default one.
        :param mark_viewed_on: The repository whose pull requests' files the notes
            repository's Actions also mark viewed, with one token for that and the build
            where the owners match.
        :param reviews_schedule: When those Actions also mark every pull request the
            token's owner reviews.
        :return: Publishing the notes' repository on that site.
        :raises NotesRepositoryUnresolvedError: If the notes remote is not on GitHub.
        """
        notes_remote = notes.location.remote
        notes_repository = resolve_repository(notes.git.working_directory, notes_remote)
        if notes_repository is None:
            raise NotesRepositoryUnresolvedError(notes_remote=notes_remote)
        return cls(
            git=notes.git,
            notes_remote=notes_remote,
            dispatch_workflow=DispatchWorkflow(
                notes_repository=notes_repository,
                notes_branch=notes.location.branch,
                site=site
                or SiteRepository.default_for(notes_repository=notes_repository),
            ),
            site_workflow=SiteWorkflow(
                branch_or_tag=branch_or_tag, registry=notes_repository
            ),
            github=GitHubRestClient(retry_policy=cls.github_retry_policy),
            remote_root=GitHubAddress.clone_root_for(
                remote_url=GitHubRemote(git=notes.git, location=notes_remote).url
            ),
            in_cloud_session=ClaudeCodeVariable.REMOTE.is_true(),
            mark_viewed_on=mark_viewed_on,
            reviews_schedule=reviews_schedule,
        )

    def notes_branch_of(self, *, repository: Repository) -> RemoteBranch[GitHubRemote]:
        """
        :param repository: A repository the site publishes.
        :return: Its notes branch.
        """
        remote = (
            self.notes_remote
            if repository == self.dispatch_workflow.notes_repository
            else repository.clone_url_under(root=self.remote_root)
        )
        return RemoteBranch(
            repository=GitHubRemote(git=self.git, location=remote),
            name=self.dispatch_workflow.notes_branch,
        )

    def default_branch_of(self, *, remote: str) -> RemoteBranch[GitHubRemote]:
        """
        :param remote: A remote, as a remote name or a URL.
        :return: Its default branch, :attr:`initial_branch` when it has none yet.
        :raises GitCommandFailed: If git cannot reach it.
        """
        listed = self.git.run(
            RemoteSubcommand.LIST_REMOTE,
            GitOption.SYMBOLIC_REFERENCES,
            GitOption.END_OF_OPTIONS,
            remote,
            SymbolicReference.HEAD,
        )
        match = SymbolicReferenceListing.default_branch_line().search(listed)
        return RemoteBranch(
            repository=GitHubRemote(git=self.git, location=remote),
            name=match[SymbolicReferenceListing.BRANCH_GROUP]
            if match
            else self.initial_branch,
        )

    def site_branch(self) -> RemoteBranch[GitHubRemote] | None:
        """
        :return: The site repository's default branch, ``None`` when GitHub has no such
            repository.
        :raises SiteRepositoryUnreachableError: If GitHub refuses to show it.
        :raises GitCommandFailed: If git cannot reach it.
        """
        site = self.dispatch_workflow.site
        access = SiteAccess(
            site=site,
            retry_command=PUBLICATION_COMMAND,
            attachment_benefit=self.site_attachment_benefit,
        )
        read = access.read(client=self.github)
        if read.is_not_found:
            return None
        if read.failure is not None:
            raise SiteRepositoryUnreachableError(
                site_repository=site.repository,
                refusal=read.failure,
                fix=SiteReadFix.from_failed_read(
                    read=read, access=access, in_cloud_session=self.in_cloud_session
                ),
            )
        return self.default_branch_of(
            remote=site.repository.clone_url_under(root=self.remote_root)
        )

    def publish(self) -> PublicationReport:
        """
        Write every file publishing needs, then re-check the steps left to the user.

        :return: What was written and what is left.
        :raises GitCommandFailed: If what a repository already holds cannot be read.
        """
        notes_repository = self.dispatch_workflow.notes_repository
        site = self.dispatch_workflow.site
        report = PublicationReport(site_url=site.site_url)
        notes_details = RepositoryDetailsRead(repository=notes_repository).parse(
            body=self.github.get(path=notes_repository.api_path)
        )
        site_branch = self.site_branch()
        existing = (
            site_branch.read_file(path=SiteWorkflow.location) if site_branch else None
        )
        site_workflow = (
            replace(
                self.site_workflow,
                registry=SiteWorkflow.from_yaml(workflow_text=existing).registry,
            )
            if existing
            else self.site_workflow
        )
        registered = self.repositories_with_plans_of(
            notes_repositories=[notes_repository]
        )
        visibility = self.visibility_of(
            repositories=self.repositories_read_by_build(
                registry=site_workflow.registry, registered=registered
            ),
            notes_details=notes_details,
        )
        if visibility.private_repositories:
            report.recommendations.append(LocalSiteRecommendation.text)
        access = self.private_repository_access(visibility=visibility)
        if site_branch is None:
            report.pending.extend(self.site_repository_creation(access=access))
            return report
        site_runs = RunListing.read(
            client=self.github, repository=site.repository, branch_name=site_branch.name
        )
        notes_runs = RunListing.read(
            client=self.github,
            repository=notes_repository,
            branch_name=self.dispatch_workflow.notes_branch,
        )
        if access is not None and access.holds_back(registered=registered):
            report.pending.append(access.pending)
            return report
        self.write(
            branch=site_branch,
            workflow=site_workflow,
            message=f"Build the plan site with basstler {site_workflow.branch_or_tag}",
            report=report,
        )
        self.write(
            branch=site_branch,
            workflow=DailyBuildWorkflow(),
            message="Build the plan site daily",
            report=report,
        )
        hub = self.register(registry=site_workflow.registry, report=report)
        self.write(
            branch=self.notes_branch_of(repository=notes_repository),
            workflow=self.dispatch_workflow,
            message=f"Start the plan site build in {site.repository.full_name} on every push",
            report=report,
        )
        removal = self.remove_merge_workflow(notes_details=notes_details)
        viewed = self.set_up_mark_viewed(
            notes_details=notes_details, hub=hub, report=report
        )
        user_steps = UserSteps(
            notes_repository=notes_repository,
            site=site,
            registered=hub.repositories,
            in_cloud_session=self.in_cloud_session,
            shared_uses=()
            if viewed is None
            else (viewed.token_use(details=notes_details),),
        )
        report.add_pending(step=None if access is None else access.pending)
        report.pending.extend(
            user_steps.pending_until_success(
                steps=[UserStep.TURN_ON_PAGES],
                runs=site_runs,
                workflow=SiteWorkflow.location,
                repository=site.repository,
            )
        )
        token_in_viewed_steps = (
            viewed is not None
            and viewed.token_left
            and user_steps.shared_token is not None
        )
        if token_in_viewed_steps:
            report.skipped.append(
                "the plan site's token steps, because one token starts the build and "
                "marks files viewed: its steps are in the mark-viewed part below"
            )
        else:
            report.pending.extend(
                self.pending_token_steps(user_steps=user_steps, runs=notes_runs)
            )
        report.add_pending(step=removal)
        return report

    def pending_token_steps(
        self, *, user_steps: UserSteps, runs: RunListing
    ) -> list[PendingStep]:
        """
        :param user_steps: The steps left to the user.
        :param runs: The notes branch's runs.
        :return: The steps creating and storing the token that starts the build, or
            waiting for the run that tells whether it works, and none once it does.
        """
        token = self.token_reading(runs=runs)
        steps = [UserStep.CREATE_TOKEN, UserStep.STORE_TOKEN]
        pending = user_steps.pending_until_success(
            steps=steps,
            runs=runs,
            workflow=DispatchWorkflow.location,
            repository=self.dispatch_workflow.notes_repository,
            not_before=None
            if token is None or token.resource is None
            else token.resource.updated_at,
        )
        if pending or token is None or not token.response.is_not_found:
            return pending
        warning = (
            f"{self.dispatch_workflow.notes_repository.full_name} stores no "
            f"{PlanSiteSecret.TOKEN} itself; one stored there is used instead of one "
            "its organization stores."
        )
        return [
            replace(user_steps.pending(step=step), warning=warning) for step in steps
        ]

    def token_reading(
        self, *, runs: RunListing
    ) -> ResourceReading[StoredSecretMetadata[PlanSiteSecret]] | None:
        """
        :param runs: The notes branch's runs.
        :return: GitHub's answer on the stored token that starts the build, ``None``
            when the latest run or no run decides whatever token it used.
        """
        workflow = DispatchWorkflow.location
        if runs.deciding_run(workflow=workflow) in (
            None,
            runs.latest(workflow=workflow),
        ):
            return None
        return ActionsSecretRead(
            repository=self.dispatch_workflow.notes_repository,
            secret=PlanSiteSecret.TOKEN,
        ).attempt(client=self.github)

    def set_up_mark_viewed(
        self,
        *,
        notes_details: RepositoryDetails,
        hub: PlanHub,
        report: PublicationReport,
    ) -> MarkViewedSetup | None:
        """
        Set the notes repository's Actions up to mark files viewed, when a repository
        or a schedule for it is given, sharing the token that starts the build where
        one token can do both.

        :param notes_details: The notes repository.
        :param hub: The repositories the site publishes, which store the build's token.
        :param report: Where the setup's report goes.
        :return: The setup once run, ``None`` when it was not asked for.
        """
        if self.mark_viewed_on is None and self.reviews_schedule is None:
            return None
        site = self.dispatch_workflow.site
        setup = MarkViewedSetup(
            workflow_repository=self.dispatch_workflow.notes_repository,
            pull_request_repository=self.mark_viewed_on,
            reviews_schedule=self.reviews_schedule,
            shared_uses=(site.token_use(stored_on=list(hub.listed_repositories)),),
        )
        report.mark_viewed = setup
        report.mark_viewed_report = setup.run(client=self.github)
        return setup

    def site_repository_creation(
        self, *, access: PrivateRepositoryAccess | None
    ) -> list[PendingStep]:
        """
        :param access: The private repositories the build reads, ``None`` when it needs
            no token for them.
        :return: The step creating the site repository, carrying the warning of the
            read access step that follows it when the build needs one.
        """
        creation = UserSteps(
            notes_repository=self.dispatch_workflow.notes_repository,
            site=self.dispatch_workflow.site,
            registered=[],
        ).pending(step=UserStep.CREATE_SITE_REPOSITORY)
        if access is None:
            return [creation]
        read_access = access.pending
        return [replace(creation, warning=read_access.warning), read_access]

    def run(self) -> int:
        """
        Publish and print what was written and what is left.

        :return: 0 when the report is :attr:`PublicationReport.complete`, 1 otherwise,
            and a failure's own exit status when GitHub or the credential stopped the
            publication.
        """
        try:
            report = self.publish()
        except CommandFailure as error:
            logger.error(f"{error}")
            return error.exit_code
        logger.info(report.render())
        return 0 if report.complete else 1

    def write(
        self,
        *,
        branch: RemoteBranch[GitHubRemote],
        workflow: PlanSiteWorkflow,
        message: str,
        report: PublicationReport,
    ) -> None:
        """
        Write a workflow onto a branch unless the branch already has it as it is.

        :param branch: The branch to write onto.
        :param workflow: The workflow.
        :param message: The commit message.
        :param report: Where to record the write.
        :raises PublicationPushRefusedError: If the branch refuses the workflow.
        """
        if branch.read_latest(path=workflow.location) == workflow.text:
            return
        self.write_file(
            branch=branch,
            path=workflow.location.as_posix(),
            text=workflow.text,
            message=message,
        )
        report.written.append(f"{workflow.location} on {branch.repository.description}")

    def write_file(
        self, *, branch: RemoteBranch[GitHubRemote], path: str, text: str, message: str
    ) -> None:
        """
        Commit one file onto a branch and push it.

        :param branch: The branch to write onto.
        :param path: The file's path from the branch's root.
        :param text: The file's text, without its final newline.
        :param message: The commit message.
        :raises PublicationPushRefusedError: If the branch refuses the push.
        """
        self.raise_if_refused(
            push=branch.attempt_write(files={path: text}, message=message).push
        )

    def raise_if_refused(self, *, push: GitCommandResult) -> None:
        """
        :param push: A push publishing the plan site.
        :raises PublicationPushRefusedError: If the remote refused it.
        """
        if not push.succeeded:
            raise PublicationPushRefusedError.from_push(
                push=push,
                notes_remote=self.notes_remote,
                notes_repository=self.dispatch_workflow.notes_repository,
            )

    def repositories_read_by_build(
        self, *, registry: Repository, registered: list[Repository]
    ) -> list[Repository]:
        """
        :param registry: The repository whose notes hold the complete hub file.
        :param registered: The repositories the registration adds.
        :return: Those, followed by every other repository the site's build reads,
            each once.
        :raises GitCommandFailed: If the registry's hub file cannot be read.
        """
        hub = PlanHub.from_yaml(
            text=self.notes_branch_of(repository=registry).read_file(
                path=SiteProjectLocation.PLAN_HUB
            )
        )
        already_on_site = [
            repository
            for repository in dict.fromkeys(
                [
                    registry,
                    *(hub.listed_repositories if hub else ()),
                ]
            )
            if repository != self.dispatch_workflow.notes_repository
        ]
        return list(
            dict.fromkeys(
                [
                    *registered,
                    *self.repositories_with_plans_of(
                        notes_repositories=already_on_site
                    ),
                ]
            )
        )

    def repositories_with_plans_of(
        self, *, notes_repositories: list[Repository]
    ) -> list[Repository]:
        """
        :param notes_repositories: The repositories whose notes branches hold plans.
        :return: Those, and every repository their plans' pull requests are on, each
            once. The plans of a repository that cannot be read are warned about.
        :raises GitCommandFailed: If a repository that answered stops answering.
        """
        manifests = []
        for repository in notes_repositories:
            notes_branch = self.notes_branch_of(repository=repository)
            listing = notes_branch.listing_attempt()
            if not listing.succeeded:
                logger.warning(
                    f"Whether the plans of {repository.full_name} name a private "
                    f"repository could not be checked: {listing.error_output}"
                )
                continue
            manifests.extend(
                PlanManifest.from_yaml(text=text)
                for text in notes_branch.read_every_latest(
                    directory=ProjectLocation.PLANS, file_name=PlanDocument.MANIFEST
                )
            )
        return list(
            dict.fromkeys(
                [
                    *notes_repositories,
                    *(
                        repository
                        for manifest in manifests
                        for repository in manifest.repositories
                    ),
                ]
            )
        )

    def visibility_of(
        self, *, repositories: list[Repository], notes_details: RepositoryDetails
    ) -> RepositoryVisibilities:
        """
        :param repositories: The repositories the build reads.
        :param notes_details: The notes repository's details.
        :return: Those that are private, and those whose visibility cannot be read.
        """
        notes_repository = self.dispatch_workflow.notes_repository
        private = [notes_repository] if notes_details.is_private else []
        unreadable = {}
        for repository in repositories:
            if repository == notes_repository:
                continue
            answer = self.github.attempt_get(path=repository.api_path)
            if answer.failure is not None:
                unreadable[repository] = answer.failure
            elif (
                RepositoryDetailsRead(repository=repository)
                .parse(body=answer.body)
                .is_private
            ):
                private.append(repository)
        return RepositoryVisibilities(
            private_repositories=tuple(private), unreadable_repositories=unreadable
        )

    def private_repository_access(
        self, *, visibility: RepositoryVisibilities
    ) -> PrivateRepositoryAccess | None:
        """
        :param visibility: Which repositories the build reads are not known to be
            public.
        :return: Those, unless there are none or the site repository stores the token
            that reads them.
        """
        private = visibility.private_repositories
        unreadable = visibility.unreadable_repositories
        if not private and not unreadable:
            return None
        site = self.dispatch_workflow.site
        secret = self.github.attempt_get(
            path=PlanSiteSecret.READ_TOKEN.path_on(repository=site.repository)
        )
        if secret.failure is None:
            return None
        if secret.is_not_found:
            return PrivateRepositoryAccess(
                site=site,
                private_repositories=private,
                unreadable_repositories=unreadable,
            )
        return PrivateRepositoryAccess(
            site=site,
            private_repositories=private,
            secret_refusal=secret.failure,
            unreadable_repositories=unreadable,
        )

    def remove_merge_workflow(
        self, *, notes_details: RepositoryDetails | None = None
    ) -> PendingStep | None:
        """
        Make the proposal of :meth:`prepare_merge_workflow_removal`.

        :param notes_details: The notes repository's details, read when not given.
        :return: The step merging the proposal, ``None`` when there is none to make.
        """
        propose = self.prepare_merge_workflow_removal(notes_details=notes_details)
        return None if propose is None else propose()

    def prepare_merge_workflow_removal(
        self, *, notes_details: RepositoryDetails | None = None
    ) -> Callable[[], PendingStep] | None:
        """
        Read whether an earlier release put a merge workflow on the notes repository's
        default branch, changing nothing.

        :param notes_details: The notes repository's details, read when not given.
        :return: What proposes its removal and answers the step merging the proposal,
            ``None`` when the default branch holds no merge workflow or belongs to a
            fork, whose default branch stays as its upstream's, or when the user
            declined the removal.
        """
        notes_repository = self.dispatch_workflow.notes_repository
        location = SiteWorkflowLocation.PLAN_SITE_MERGE.as_posix()
        default_branch = self.default_branch_of(remote=self.notes_remote)
        default_tip = default_branch.fetch()
        if (
            not default_tip
            or self.git.file_at(revision=default_tip, path=location) is None
        ):
            return None
        if notes_details is None:
            notes_details = RepositoryDetailsRead(repository=notes_repository).parse(
                body=self.github.get(path=notes_repository.api_path)
            )
        if notes_details.is_fork:
            return None
        removal = MergeWorkflowRemovalPullRequest(
            branches=BaseAndHead(
                base=Branch(repository=notes_repository, name=default_branch.name),
                head=Branch(
                    repository=notes_repository, name=self.merge_workflow_branch
                ),
            )
        )
        if removal.is_declined(github=self.github):
            return None
        return lambda: self.propose_merge_workflow_removal(
            removal=removal, default_tip=default_tip
        )

    def propose_merge_workflow_removal(
        self, *, removal: MergeWorkflowRemovalPullRequest, default_tip: GitCommit
    ) -> PendingStep:
        """
        Propose the removal in a pull request from :attr:`merge_workflow_branch`, so it
        passes the repository's checks like any other change.

        :param removal: The pull request to propose it in.
        :param default_tip: The default branch's tip, which holds the merge workflow.
        :return: The step merging the proposal.
        """
        location = SiteWorkflowLocation.PLAN_SITE_MERGE.as_posix()
        head = RemoteBranch(
            repository=GitHubRemote(git=self.git, location=self.notes_remote),
            name=removal.branches.head.name,
        )
        head_tip = head.fetch()
        removed_on_head = (
            head_tip is not None
            and self.git.share_history(first=head_tip, second=default_tip)
            and self.git.file_at(revision=head_tip, path=location) is None
        )
        if not removed_on_head:
            if head_tip is not None:
                self.raise_if_refused(push=head.delete(tip=head_tip))
            self.raise_if_refused(
                push=head.attempt_create(
                    parent=default_tip,
                    files={},
                    message="Stop starting the plan site build on every merge",
                    removed_paths=(location,),
                ).push
            )
        return removal.pending(github=self.github)

    def refresh_site_workflow(self) -> bool:
        """
        Make the change of :meth:`prepare_site_workflow_refresh`.

        :return: Whether there was one to make.
        """
        write = self.prepare_site_workflow_refresh()
        if write is None:
            return False
        write()
        return True

    def prepare_site_workflow_refresh(self) -> SiteWorkflowsWrite | None:
        """
        Read whether the site repository holds the site workflow and the daily one as
        this release writes them, changing nothing.

        :return: What writes those it does not, keeping the branch or tag the site
            workflow runs and its registry; ``None`` when there are none, or when the
            repository or its site workflow is missing, which publishing writes.
        """
        site_branch = self.site_branch()
        if site_branch is None:
            return None
        installed = site_branch.read_latest(path=SiteWorkflow.location)
        if not installed:
            return None
        outdated = tuple(
            workflow
            for workflow in (
                SiteWorkflow.from_yaml(workflow_text=installed),
                DailyBuildWorkflow(),
            )
            if site_branch.read_latest(path=workflow.location) != workflow.text
        )
        if not outdated:
            return None
        return SiteWorkflowsWrite(
            publication=self, branch=site_branch, workflows=outdated
        )

    def register(self, *, registry: Repository, report: PublicationReport) -> PlanHub:
        """
        List the notes repository in the registry's hub file, and give the notes branch
        the same copy.

        :param registry: The repository whose notes hold the complete hub file.
        :param report: Where to record the writes.
        :return: The hub file as written.
        :raises GitCommandFailed: If the registry's hub file cannot be read.
        """
        notes_repository = self.dispatch_workflow.notes_repository
        path = SiteProjectLocation.PLAN_HUB.as_posix()
        hub = PlanHub.from_yaml(
            text=self.notes_branch_of(repository=registry).read_file(path=path)
        )
        if hub is None:
            hub = PlanHub(registry=registry.full_name)
        hub.register(repository=notes_repository.full_name)
        hub.site_url = self.dispatch_workflow.site.site_url
        text = hub.to_text().rstrip("\n")
        for repository in dict.fromkeys([registry, notes_repository]):
            branch = self.notes_branch_of(repository=repository)
            if branch.read_latest(path=path) == text:
                continue
            self.write_file(
                branch=branch,
                path=path,
                text=text,
                message=f"List {notes_repository.full_name} on the plan site",
            )
            report.written.append(f"{path} on {branch.repository.description}")
        return hub


# %% bringing the site's workflows up to date


@dataclass(frozen=True, kw_only=True)
class SiteWorkflowsWrite:
    """
    Writing workflows of the site repository as this release writes them, in one commit.
    """

    publication: PlanSitePublication
    """
    The publication they belong to.
    """

    branch: RemoteBranch[GitHubRemote]
    """
    The site repository's default branch.
    """

    workflows: tuple[PlanSiteWorkflow, ...]
    """
    The workflows to write.
    """

    @property
    def replaces_the_build(self) -> bool:
        """
        :return: Whether the workflow that builds the site is among them.
        """
        return any(isinstance(workflow, SiteWorkflow) for workflow in self.workflows)

    def __call__(self) -> None:
        """
        Commit and push them.

        :raises PublicationPushRefusedError: If the branch refuses the push.
        """
        self.publication.raise_if_refused(push=self.attempt())

    def attempt(self) -> GitCommandResult:
        """
        Commit and push them, leaving a refusal to the caller.

        :return: The push.
        """
        return self.branch.attempt_write(
            files={
                workflow.location.as_posix(): workflow.text
                for workflow in self.workflows
            },
            message="Build the plan site as this release of basstler does",
        ).push


# %% command line


class PublicationOption(StrEnum):
    """
    Every option the command takes, named once so no caller spells one out.
    """

    BRANCH_OR_TAG = "--branch-or-tag"
    """
    The basstler branch or release tag the site's build runs, the latest release when
    not given.
    """

    SITE_REPOSITORY = "--site-repository"
    """
    The ``owner/name`` repository that builds and serves the site, the one the notes
    branch records when not given.
    """

    MARK_VIEWED_ON = "--mark-viewed-on"
    """
    The ``owner/name`` repository whose pull requests' mechanical files the notes
    repository's Actions also mark viewed; the notes repository's parent, or itself,
    when only :attr:`MARK_VIEWED_IN_REVIEWS` is given, and nothing without either.
    """

    MARK_VIEWED_IN_REVIEWS = "--mark-viewed-in-reviews"
    """
    The cron expression, in UTC, on which they also mark every open pull request on that
    repository that the token's owner reviews.
    """


app = App(help=__doc__)
"""
The command.
"""


def notes_of_this_clone() -> PersonalNotesBranch:
    """
    :return: The notes branch of the session's project, with where it is kept resolved.
    """
    return PersonalNotesBranch.from_clone(
        git=GitHubLoginLendingRunner(
            working_directory=Path(
                os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())
            )
        ),
        environment=os.environ,
    )


def clone_publication(branch_or_tag: str, site_repository: str) -> PlanSitePublication:
    """
    :param branch_or_tag: The basstler branch or release tag the site's build runs.
    :param site_repository: The ``owner/name`` repository that builds and serves the
        site.
    :return: Publishing this clone's notes repository on that site.
    :raises NotesRepositoryUnresolvedError: If the notes remote is not on GitHub.
    """
    return PlanSitePublication.from_notes(
        notes=notes_of_this_clone(),
        branch_or_tag=branch_or_tag,
        site=SiteRepository(repository=Repository.parse(text=site_repository)),
    )


@app.default
def publish(
    *,
    branch_or_tag: Annotated[
        str, Parameter(name=PublicationOption.BRANCH_OR_TAG)
    ] = BasstlerSource.LATEST_RELEASE.value,
    site_repository: Annotated[
        str | None, Parameter(name=PublicationOption.SITE_REPOSITORY)
    ] = None,
    mark_viewed_on: Annotated[
        str | None, Parameter(name=PublicationOption.MARK_VIEWED_ON)
    ] = None,
    mark_viewed_in_reviews: Annotated[
        str | None, Parameter(name=PublicationOption.MARK_VIEWED_IN_REVIEWS)
    ] = None,
) -> int:
    """
    Publish this clone's notes repository on the plan site. See the module docstring.

    :param branch_or_tag: The basstler branch or release tag the site's build runs.
    :param site_repository: The ``owner/name`` repository that builds and serves the
        site, the one the notes branch records when not given.
    :param mark_viewed_on: The ``owner/name`` repository whose pull requests' files
        the notes repository's Actions also mark viewed, with one token for that and
        the build where the owners match.
    :param mark_viewed_in_reviews: The cron expression, in UTC, on which they also mark
        every open pull request on *mark_viewed_on*, by default the notes repository's
        parent or itself, that the token's owner reviews.
    :return: The status :meth:`PlanSitePublication.run` ends with, or
        :attr:`StackExitCode.GITHUB_REQUEST_FAILED` where the notes cannot be read or
        published to.
    :raises NotesRepositoryUnresolvedError: If the notes remote is not on GitHub.
    :raises InvalidCronExpression: If *mark_viewed_in_reviews* is not a cron
        expression.
    """
    reviews_schedule = (
        CronExpression.parse(text=mark_viewed_in_reviews)
        if mark_viewed_in_reviews
        else None
    )
    notes = notes_of_this_clone()
    fetch = NotesToSave(branch=notes).attempt_fetch_from(remote=notes.location.remote)
    if fetch.refusal is not None:
        logger.error(f"{fetch.refusal}")
        return StackExitCode.GITHUB_REQUEST_FAILED
    site = None
    if site_repository is not None:
        site = SiteRepository(repository=Repository.parse(text=site_repository))
    elif fetch.notes is not None:
        site = SiteRepository.recorded_in(
            read_file=lambda path: notes.git.read_file_at(
                revision=fetch.notes.commit, path=path
            )
        )
    return PlanSitePublication.from_notes(
        notes=notes,
        branch_or_tag=branch_or_tag,
        site=site,
        mark_viewed_on=(
            Repository.parse(text=mark_viewed_on) if mark_viewed_on else None
        ),
        reviews_schedule=reviews_schedule,
    ).run()


if __name__ == "__main__":
    app()
