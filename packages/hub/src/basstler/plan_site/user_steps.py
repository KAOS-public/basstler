"""
The steps of publishing that only the user can take, and the lines and browser steps that take them.
"""

from __future__ import annotations

import sys
import textwrap
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

from basstler.markdown_code_block import CodeBlockLanguage
from basstler.class_property import classproperty
from basstler.environment import GitHubCredentialVariable
from basstler.locations import ActionsWorkflowFile, ClaudeCodeVariable
from basstler.personal_notes.contribution import SetupPersonalNotesSkill
from basstler.github.client import (
    GitHubClient,
    GitHubReader,
)
from basstler.github.exceptions import GitHubCallFailed
from basstler.github.pull_request import NewPullRequest
from basstler.github.pull_request_ends import PullRequestOpening
from basstler.github.repository_access import PullRequestListState
from basstler.github.basstler_project import BasstlerProject
from basstler.github.repository import NewTokenPage, GitHubAddress, Repository
from basstler.github.rest_models import RestPullRequestSummary
from basstler.github.run_listing import ListedRun, RunListing
from basstler.github.states import CheckOutcome, RestPullRequestState
from basstler.github.token_form import (
    CreateToken,
    SharedToken,
    StoreToken,
    TokenUse,
)
from basstler.plan_site import local_commands, token_storage
from basstler.plan_site.desktop_launcher import SiteLauncher
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import (
    GitHubCommandLineOption,
    PlanSiteSecret,
    PlanSiteTemplate,
    SiteWorkflow,
)
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% what is left to the user


class UserStep(StrEnum):
    """
    The steps of publishing that only the user can take.
    """

    CREATE_SITE_REPOSITORY = "create the site repository"
    """
    GitHub has no site repository, or none this credential may see.
    """

    TURN_ON_PAGES = "turn on GitHub Pages for the site repository"
    """
    No build in the site repository has succeeded yet.
    """

    CREATE_TOKEN = "create, or regenerate, the token that starts the build"
    """
    No dispatch from the notes branch has succeeded yet, so the token it needs may not
    exist.
    """

    STORE_TOKEN = "store the token as a secret in every notes repository"
    """
    No dispatch from the notes branch has succeeded yet. Actions secrets belong to one
    repository, so each repository the site publishes needs its own copy.
    """

    WAIT_FOR_RUN = "wait for the workflow run to end"
    """
    No run of a workflow has told whether it works, and its latest has not ended yet.
    """

    GIVE_BUILD_READ_ACCESS = (
        "let the build read the private repositories, or make them public"
    )
    """
    A repository the build reads - a notes repository or one a plan's pull requests
    are on - is private, and the build's own credential cannot read it.
    """

    REMOVE_MERGE_WORKFLOW = "merge the pull request removing the workflow that starts the build on every merge"
    """
    An earlier release put the merge workflow on the notes repository's default branch;
    its removal waits on a branch of its own until its pull request merges.
    """


@dataclass(frozen=True, kw_only=True)
class PendingStep:
    """
    One step left to the user, with the command line and the browser steps that take it.
    """

    step: UserStep
    """
    The step.
    """

    line: str | None
    """
    The copyable command that takes it, ``None`` when GitHub offers no command for it.
    """

    browser_steps: tuple[str, ...]
    """
    The same step taken on github.com, one click or entry each, in order.
    """

    latest_run: ListedRun | None = None
    """
    The latest run of the workflow whose failure to succeed makes the step necessary,
    ``None`` when it has not run.
    """

    newer_run: ListedRun | None = None
    """
    The run started after :attr:`latest_run` that has not ended, ``None`` when there is
    none.
    """

    failure: str | None = None
    """
    Why publishing could not take the step itself, ``None`` when it does not try.
    """

    warning: str | None = None
    """
    What taking the step exposes or risks, read before the command that takes it.
    """

    def render(self) -> str:
        """:return: The step as it is printed."""
        numbered = "\n".join(
            f"    {number}. {text}"
            for number, text in enumerate(self.browser_steps, start=1)
        )
        lines = [f"- {self.step}:"]
        if self.warning:
            lines.append(textwrap.indent(f"Warning: {self.warning}", "    "))
        if self.failure:
            lines.append(
                textwrap.indent(
                    f"Could not be done automatically: {self.failure}", "    "
                )
            )
        if self.newer_run is not None:
            lines.append(
                f"  Latest run with a result, {self.latest_run.outcome}: "
                f"{self.latest_run.web_url}; {self.newer_run.web_url} has not ended"
            )
        elif self.latest_run is not None:
            lines.append(
                f"  Latest run, {self.latest_run.outcome}: {self.latest_run.web_url}"
            )
        if self.line is None:
            lines.append("  GitHub offers no command for this; in the browser:")
        else:
            command = CodeBlockLanguage.BASH.fenced(content=self.line)
            lines.extend([textwrap.indent(command, "    "), "  Or in the browser:"])
        lines.append(numbered)
        return "\n".join(lines)


@dataclass(frozen=True, kw_only=True)
class UserSteps:
    """
    The command line and the browser steps for each step left to the user.
    """

    notes_repository: Repository
    """
    The repository whose notes branch starts the build.
    """

    site: SiteRepository
    """
    The site repository.
    """

    registered: Sequence[str]
    """
    Every ``owner/name`` the site publishes, which the token has to read.
    """

    in_cloud_session: bool = False
    """
    Whether this runs in a Claude Code cloud session, whose user has no terminal on it.
    """

    shared_uses: tuple[TokenUse, ...] = ()
    """
    Other jobs of basstler's the person's token may do too; those on the site owner's
    repositories share the token that starts the build.
    """

    @property
    def shared_token(self) -> SharedToken | None:
        """
        The token starting the build and doing the jobs of :attr:`shared_uses` it can
        share, ``None`` when it shares none.
        """
        token = SharedToken.from_requested_use(
            name=BasstlerProject.name,
            requested_use=self.site.token_use(
                stored_on=[Repository.parse(text=name) for name in self.registered]
            ),
            candidate_uses=self.shared_uses,
        )
        return token if len(token.uses) > 1 else None

    def pending_until_success(
        self,
        *,
        steps: Sequence[UserStep],
        runs: RunListing,
        workflow: ActionsWorkflowFile,
        repository: Repository,
        not_before: datetime | None = None,
    ) -> list[PendingStep]:
        """
        :param steps: The steps the workflow needs before it can succeed.
        :param runs: The runs of the branch the workflow runs on.
        :param workflow: The workflow.
        :param repository: The repository it runs in.
        :param not_before: When what the steps set up last changed, ``None`` when not
            known.
        :return: The steps while the workflow does not succeed, waiting for its latest
            run where no run tells yet, and none once it succeeds.
        """
        latest = runs.latest(workflow=workflow)
        deciding = runs.deciding_run(workflow=workflow, not_before=not_before)
        if deciding is not None and deciding.outcome is CheckOutcome.SUCCESS:
            return []
        if latest is not None and deciding is None:
            return [
                PendingStep(
                    step=UserStep.WAIT_FOR_RUN,
                    line=f"gh run watch {latest.identifier} "
                    f"{GitHubCommandLineOption.REPOSITORY} {repository.full_name}",
                    browser_steps=(
                        f"Open {latest.web_url} and wait until the run has ended.",
                    ),
                    latest_run=latest,
                )
            ]
        return [
            replace(
                self.pending(step=step, latest_run=deciding),
                newer_run=None if deciding == latest else latest,
            )
            for step in steps
        ]

    def pending(
        self, *, step: UserStep, latest_run: ListedRun | None = None
    ) -> PendingStep:
        """
        :param step: The step.
        :param latest_run: The latest run of the workflow that makes the step
            necessary, ``None`` when it has not run.
        :return: The step with its line and its browser steps.
        """
        site = self.site.repository
        steps = {
            UserStep.CREATE_SITE_REPOSITORY: PendingStep(
                step=step,
                line=f"gh repo create {site.full_name} --public",
                browser_steps=(
                    f"Open {GitHubAddress.WEB}/new.",
                    f"Set the owner to {site.owner} and the repository name to "
                    f"{site.name}.",
                    "Choose Public, then click Create repository.",
                ),
            ),
            UserStep.TURN_ON_PAGES: PendingStep(
                step=step,
                line=f"gh api -X POST {site.api_path}/pages -f build_type=workflow",
                browser_steps=(
                    f"Open {site.settings_url}/pages.",
                    "Under Build and deployment, set Source to GitHub Actions.",
                ),
                latest_run=latest_run,
            ),
            UserStep.CREATE_TOKEN: PendingStep(
                step=step,
                line=None,
                browser_steps=(
                    f"Open {self.site.token_form_url()} - its name, owner "
                    "and Actions write access are filled in. To reuse the token you "
                    "already have for the plan site, open it instead and click "
                    "Regenerate token.",
                    "Under Repository access, choose Only select repositories and "
                    f"select {site.full_name} alone.",
                    "Click Generate token and copy the token now; GitHub shows it "
                    "once.",
                ),
                latest_run=latest_run,
            ),
            UserStep.STORE_TOKEN: PendingStep(
                step=step,
                line=self.store_token_command,
                browser_steps=tuple(
                    f"Open {Repository.parse(text=repository).new_actions_secret_url}, "
                    f"set the name to {PlanSiteSecret.TOKEN}, paste the token as the "
                    "secret, then click Add secret."
                    for repository in self.registered
                ),
                latest_run=latest_run,
            ),
        }
        shared = self.shared_token
        if shared is not None:
            steps |= self.shared_token_steps(token=shared, latest_run=latest_run)
        return steps[step]

    def shared_token_steps(
        self, *, token: SharedToken, latest_run: ListedRun | None
    ) -> dict[UserStep, PendingStep]:
        """
        :param token: The token shared with other jobs.
        :param latest_run: The latest run of the dispatch workflow, ``None`` when it
            has not run.
        :return: Creating that token and storing it as every job's secret.
        """
        creating, storing = CreateToken(token=token), StoreToken(token=token)
        return {
            UserStep.CREATE_TOKEN: PendingStep(
                step=UserStep.CREATE_TOKEN,
                line=None,
                browser_steps=creating.browser_steps,
                latest_run=latest_run,
            ),
            UserStep.STORE_TOKEN: PendingStep(
                step=UserStep.STORE_TOKEN,
                line=storing.command,
                browser_steps=storing.browser_steps,
                latest_run=latest_run,
            ),
        }

    @property
    def store_token_command(self) -> str:
        """
        :return: The command that proves the token by starting the site's build with
            it, then stores it in every registered repository; in a cloud session, one
            the user runs on their own computer with only ``gh``.
        """
        if not self.in_cloud_session:
            return f"{sys.executable} -m {token_storage.__name__}"
        return PlanSiteTemplate.STORE_TOKEN_COMMAND.render(
            token_secret=PlanSiteSecret.TOKEN,
            token_variable=GitHubCredentialVariable.GH_TOKEN,
            site_workflow_name=SiteWorkflow.location.name,
            repository_option=GitHubCommandLineOption.REPOSITORY,
            site_repository=self.site.repository.full_name,
            repositories=" ".join(self.registered),
        )


@dataclass(frozen=True, kw_only=True)
class LocalSiteRecommendation:
    """
    The advice to serve private repositories' plans on the user's own computer.
    """

    @classproperty
    def text(cls) -> str:
        """
        What publishing says when the site covers a private repository; in a cloud
        session, whose computer is not the user's, to set it up from their own.
        """
        left_out = "the published site leaves private repositories' plans out; "
        if ClaudeCodeVariable.REMOTE.is_true():
            return (
                f"{left_out}a cloud session cannot serve them on your computer, so run "
                f"`/{SetupPersonalNotesSkill.skill_name}` in Claude Code on your own "
                "computer, which offers to serve the site there."
            )
        return (
            f"{left_out}to see them, serve the site on your own computer and keep it "
            f"running with `{cls.install_command}`, then open it from your apps as "
            f"'{SiteLauncher.listed_name}'."
        )

    @classmethod
    def advise_on_private(cls, *repositories: Repository) -> str:
        """
        :param repositories: The private repositories, at least one.
        :return: The advice, saying which repositories it is for.
        """
        names = ", ".join(repository.full_name for repository in repositories)
        verb = "is" if len(repositories) == 1 else "are"
        return f"{names} {verb} private, so {cls.text}"

    @classproperty
    def install_command(cls) -> str:
        """
        The command that keeps the site served on this computer, with its launcher.
        """
        return (
            f"{sys.executable} -m {local_commands.__name__} "
            f"{local_commands.LocalSiteCommand.INSTALL_SERVICE}"
        )


@dataclass(frozen=True, kw_only=True)
class PrivateRepositoryAccess:
    """
    The repositories the site's build reads that it may need a read-only token for.
    """

    site: SiteRepository
    """
    The site repository, which stores the token for its build.
    """

    private_repositories: tuple[Repository, ...]
    """
    The private repositories the build reads, which the token has to read.
    """

    secret_refusal: GitHubCallFailed | None = None
    """
    Why it could not be read whether the site repository stores the token, ``None``
    when it is known not to.
    """

    unreadable_repositories: dict[Repository, GitHubCallFailed] = field(
        default_factory=dict
    )
    """
    The repositories the build reads whose visibility could not be read, with why.
    """

    @classproperty
    def classic_token_warning(cls) -> str:
        """
        What a classic token allows beyond what the build needs.
        """
        return (
            "A classic token's repo scope has no read-only form: it can also write to "
            "every private repository you can reach, and lasts until it expires or is "
            "revoked. Give it an expiry and revoke it once the build no longer needs it."
        )

    def holds_back(self, *, registered: Collection[Repository]) -> bool:
        """
        :param registered: The repositories a registration adds to the site.
        :return: Whether one of them is known to be private and the token known to be
            missing, so nothing written for it now could build.
        """
        return self.secret_refusal is None and any(
            repository in registered for repository in self.private_repositories
        )

    @property
    def pending(self) -> PendingStep:
        """:return: The step storing the token, or making the repositories public."""
        site = self.site.repository
        repositories = [*self.private_repositories, *self.unreadable_repositories]
        names = ", ".join(repository.full_name for repository in repositories)
        owners = [
            repository.owner
            for position, repository in enumerate(repositories)
            if not any(
                repository.has_same_owner(other=earlier)
                for earlier in repositories[:position]
            )
        ]
        token_steps = (
            (
                f"Open {NewTokenPage.CLASSIC.url}.",
                "A fine-grained token reads the repositories of one owner only, and "
                f"these belong to {', '.join(owners)}: name the token and select "
                "the repo scope.",
                "Click Generate token and copy the token now; GitHub shows it once.",
            )
            if len(owners) > 1
            else (
                f"Open {NewTokenPage.FINE_GRAINED.url}.",
                f"Name the token and set Resource owner to {owners[0]}.",
                "Under Repository access, choose Only select repositories and "
                f"select {names}.",
                "Under Permissions, open Repository permissions and set Contents, "
                "Issues, Pull requests, Commit statuses and Checks to Read-only.",
                "Click Generate token and copy the token now; GitHub shows it once.",
            )
        )
        failures = [
            f"whether {repository.full_name} is private could not be read: {refusal}"
            for repository, refusal in self.unreadable_repositories.items()
        ]
        if self.secret_refusal is not None:
            failures.append(
                f"whether {site.full_name} stores {PlanSiteSecret.READ_TOKEN} could "
                f"not be read: {self.secret_refusal}"
            )
        return PendingStep(
            step=UserStep.GIVE_BUILD_READ_ACCESS,
            line=f'read -rsp "Token: " token; printf %s "$token" | gh secret set '
            f"{PlanSiteSecret.READ_TOKEN} --repo {site.full_name}",
            browser_steps=(
                *token_steps,
                f"Open {site.new_actions_secret_url}, set the name to "
                f"{PlanSiteSecret.READ_TOKEN}, paste the token as the secret, then "
                "click Add secret.",
                "Or, instead of the token, make each of them public: open "
                + ", ".join(repository.settings_url for repository in repositories)
                + ", and under Danger Zone click Change visibility.",
            ),
            failure="; ".join(failures) or None,
            warning=" ".join(
                [
                    f"the plan site at {self.site.site_url} is public, so with the "
                    f"token it shows what the build reads from {names}: plan and item "
                    "titles, notes, and their pull requests' titles and state. Store "
                    "it only if that may be public.",
                    *([self.classic_token_warning] if len(owners) > 1 else []),
                ]
            ),
        )


@dataclass(frozen=True, kw_only=True)
class MergeWorkflowRemovalPullRequest(PullRequestOpening):
    """
    The merge workflow's removal waiting on a branch of its own, for the user to merge
    into the notes repository's default branch.
    """

    title: str = "Stop starting the plan site build on every merge"
    """
    The title of the pull request proposing it, which :meth:`is_declined` recognises.

    .. warning::
        Once it is reworded, every removal closed under the old title is proposed again.
    """

    body: str = (
        "Plan pages read every pull request's state live, and every push to the notes "
        "branch rebuilds the plan site, so this workflow is no longer needed. GitHub "
        "also blocks its `pull_request_target` trigger on public repositories, so it "
        "fails to start on every pull request."
    )
    """
    Why the workflow goes.
    """

    @property
    def opening(self) -> NewPullRequest:
        """:return: The pull request proposing the removal, opened ready to merge."""
        return NewPullRequest(
            branches=self.branches,
            title=self.title,
            body=self.body,
            draft=False,
        )

    @property
    def open_pull_requests_path(self) -> str:
        """
        The REST path listing the open pull requests joining :attr:`branches`.
        """
        return PullRequestListState.OPEN.path_between(ends=self)

    def is_declined(self, *, github: GitHubReader) -> bool:
        """
        :param github: What reads pull requests.
        :return: Whether the last removal proposed was closed without merging.

        .. note::
            Recognised by :attr:`title`, since an earlier release's pull request adding
            the workflow came from the same branch, and rebuilding the branch closes it.
        """
        newest_first = (
            RestPullRequestSummary.from_json(data=listed)
            for listed in github.get(
                path=PullRequestListState.ALL.path_between(ends=self)
            )
        )
        last_proposed = next(
            (
                pull_request
                for pull_request in newest_first
                if pull_request.state is RestPullRequestState.OPEN
                or pull_request.title == self.title
            ),
            None,
        )
        return (
            last_proposed is not None
            and last_proposed.state is RestPullRequestState.CLOSED
            and not last_proposed.merged
        )

    def pending(self, *, github: GitHubClient) -> PendingStep:
        """
        :param github: What reads and opens pull requests.
        :return: The step merging the pull request proposing the removal, opened unless
            one already is, or, when it cannot be opened, the step opening and
            merging it, with why it could not be opened.
        """
        listed = github.get(path=self.open_pull_requests_path)
        if listed:
            return self.merging(
                pull_request=RestPullRequestSummary.from_json(data=listed[0])
            )
        opened = github.attempt_send(write=self.opening)
        if opened.failure is not None:
            return PendingStep(
                step=UserStep.REMOVE_MERGE_WORKFLOW,
                line=f"gh pr create --repo {self.branches.base.repository.full_name} "
                f"--base {self.branches.base.name} --head {self.branches.head.name} "
                "--fill, then merge it",
                browser_steps=(
                    f"Open {self.compare_url}?expand=1.",
                    "Click Create pull request.",
                    "Merge the pull request.",
                ),
                failure=str(opened.failure),
            )
        return self.merging(
            pull_request=RestPullRequestSummary.from_json(data=opened.body)
        )

    @staticmethod
    def merging(*, pull_request: RestPullRequestSummary) -> PendingStep:
        """
        :param pull_request: The pull request proposing the removal.
        :return: The step that merges it.
        """
        return PendingStep(
            step=UserStep.REMOVE_MERGE_WORKFLOW,
            line=f"gh pr merge {pull_request.web_url} --merge",
            browser_steps=(
                f"Open {pull_request.web_url}.",
                "Click Merge pull request.",
            ),
        )
