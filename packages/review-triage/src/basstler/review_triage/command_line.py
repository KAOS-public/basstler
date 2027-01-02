"""
The ``basstler review-triage`` commands: reporting which files of a pull request need
review, marking the others viewed, and writing a rename declaration.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Annotated

from cyclopts import App, Group, Parameter, validators

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_subcommand import GitSubcommand
from basstler.github.cron_expression import CronExpression
from basstler.github.basstler_project import BasstlerProject
from basstler.github.client import GitHubRestClient
from basstler.github.pull_request import PullRequestDescription
from basstler.github.pull_request_changes import (
    CommitStart,
    ComparisonStart,
    LastCommitsStart,
    LastReviewStart,
    MergeBaseStart,
    PullRequestChanges,
    PullRequestChangesReader,
)
from basstler.github.repository import (
    GitHubAddress,
    PullRequestReference,
    Repository,
)
from basstler.locations import ClaudeCodeVariable
from basstler.review_triage.command_names import ReviewTriageCommand
from basstler.review_triage.declaration import ArgumentDeclaration, TriageDeclaration
from basstler.review_triage.exceptions import MissingHeadRepositoryError
from basstler.review_triage.file_listing import (
    FileListingReader,
    RepeatableRequestSender,
)
from basstler.review_triage.mechanical_split import MechanicalSplitter
from basstler.review_triage.outputs import (
    MarkdownReport,
    TriageOutput,
    TriageSummary,
    ViewedMarking,
)
from basstler.review_triage.recorded_plans import PlanRecord
from basstler.review_triage.review_samples import ReviewSampling
from basstler.review_triage.reviewed_pull_requests import (
    ReviewedPullRequests,
    ReviewsMarking,
)
from basstler.review_triage.rules import (
    ReviewTriageSettings,
    RuleSelection,
    TriageRule,
)
from basstler.review_triage.triage import PullRequestTriager, TriageOutcome
from basstler.review_triage.viewed_checkpoints import ViewedCheckpoints
from basstler.review_triage.viewed_request import (
    MarkViewedRequest,
    ViewedMarkingRoutes,
)
from basstler.review_triage.viewed_setup import MarkViewedSetup
from basstler.review_triage.viewed_states import ViewedFilesTriage, ViewedStateStart
from basstler.standard_streams import StandardStreamHandler
from basstler.git_option import GitOption

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% names and exit statuses


class ReviewTriageExitCode(ExitCode):
    """
    What a ``basstler review-triage`` command's exit status means.
    """

    SUCCESS = 0
    """
    The command did what it was asked.
    """


# %% publishing the triage


@dataclass(frozen=True, kw_only=True)
class TriagePublication:
    """
    Triages one pull request in the current checkout and hands the outcome to outputs.
    """

    pull_request: int
    """
    The pull request's number.
    """

    repository: str | None = None
    """
    Its repository as ``owner/name``, the repository of :attr:`remote` when ``None``.
    """

    declaration: TriageDeclaration = field(default_factory=TriageDeclaration)
    """
    Renames given and rejected beyond the description's, outranking them.
    """

    start: ComparisonStart = ViewedStateStart()
    """
    Where the changes are triaged from.
    """

    remote: str = "origin"
    """
    The remote whose repository the pull request is looked up in when
    :attr:`repository` is ``None``.
    """

    rule_options: RuleSelection = RuleSelection()
    """
    The rules turned on and off on the command line, outranking the project's settings.
    """

    plan_records: tuple[PlanRecord, ...] = ()
    """
    Plans commits applied beyond those their messages record.
    """

    leaves_samples: bool = True
    """
    Whether one mechanical file showing each rename is left for review.
    """

    has_type_checker: bool = True
    """
    Whether Pyrefly is asked for the receivers basstler's own inference leaves open.
    """

    @classmethod
    def from_arguments(
        cls,
        *,
        pull_request: int,
        repository: str | None,
        declaration: TriageDeclaration,
        since: str | None,
        last: int | None,
        select_rules: tuple[TriageRule, ...] = (),
        ignore_rules: tuple[TriageRule, ...] = (),
        from_merge_base: bool = False,
        plans: tuple[str, ...] = (),
        leaves_samples: bool = True,
        has_type_checker: bool = True,
        default_start: ComparisonStart | None = None,
    ) -> TriagePublication:
        """
        :param pull_request: The pull request's number.
        :param repository: Its repository as ``owner/name``, or ``None``.
        :param declaration: Renames given and rejected on the command line.
        :param since: The commit to triage from, or ``None``.
        :param last: How many of the last commits to triage, or ``None``.
        :param select_rules: The rules to turn on.
        :param ignore_rules: The rules to turn off.
        :param from_merge_base: Whether to triage the whole change.
        :param plans: Plans commits applied, each as ``commit=plan``.
        :param leaves_samples: Whether to leave one mechanical file showing each rename
            for review.
        :param has_type_checker: Whether to ask Pyrefly for the receivers left open.
        :param default_start: Where to triage from when no other argument says, ``None``
            for where the viewer last viewed each file.
        :return: The publication triaging from *since*, else from before the *last*
            commits, else from the merge base if *from_merge_base*, else from
            *default_start*.
        """
        if since is not None:
            start: ComparisonStart = CommitStart(
                revision=UnresolvedRevision(expression=since)
            )
        elif last is not None:
            start = LastCommitsStart(count=last)
        elif from_merge_base:
            start = MergeBaseStart()
        else:
            start = default_start or ViewedStateStart()
        return cls(
            pull_request=pull_request,
            repository=repository,
            declaration=declaration,
            start=start,
            rule_options=RuleSelection(
                select=frozenset(select_rules), ignore=frozenset(ignore_rules)
            ),
            plan_records=tuple(
                PlanRecord.from_argument(argument=plan) for plan in plans
            ),
            leaves_samples=leaves_samples,
            has_type_checker=has_type_checker,
        )

    def outcome(self) -> TriageOutcome:
        """
        :return: The triage of the pull request.
        """
        git = GitCommandRunner(working_directory=Path.cwd())
        triager = self.triager(git=git)
        if not isinstance(self.start, ViewedStateStart):
            return triager.triage(changes=self.changes(git=git))
        pull_request = PullRequestReference(
            repository=self.named_repository(git=git), number=self.pull_request
        )
        return ViewedFilesTriage(
            triager=triager,
            reader=PullRequestChangesReader(git=git, github=GitHubRestClient()),
            pull_request=pull_request,
            listing_reader=FileListingReader(
                request_sender=RepeatableRequestSender(github=GitHubRestClient())
            ),
            checkpoints=self.checkpoints,
        ).outcome()

    @cached_property
    def checkpoints(self) -> ViewedCheckpoints:
        """
        The heads the pull request's files were last seen viewed at.
        """
        git = GitCommandRunner(working_directory=Path.cwd())
        return ViewedCheckpoints.from_clone(
            git=git,
            pull_request=PullRequestReference(
                repository=self.named_repository(git=git), number=self.pull_request
            ),
        )

    def publish(self, *, outputs: tuple[TriageOutput, ...]) -> None:
        """
        :param outputs: Where the outcome goes, in order.
        """
        outcome = self.outcome()
        for output in outputs:
            output.publish(outcome=outcome)

    def changes(self, *, git: GitCommandRunner) -> PullRequestChanges:
        """
        :param git: The checkout the pull request is read in.
        :return: The pull request and its changes since :attr:`start`.
        """
        return PullRequestChangesReader(git=git, github=GitHubRestClient()).read(
            repository=self.named_repository(git=git),
            number=self.pull_request,
            start=self.start,
        )

    def named_repository(self, *, git: GitCommandRunner) -> Repository:
        """
        :param git: The checkout whose :attr:`remote` stands in for no name.
        :return: The repository the pull request is opened on.
        """
        return Repository.from_name_or_remote(
            name=self.repository, git=git, remote=self.remote
        )

    def triager(self, *, git: GitCommandRunner) -> PullRequestTriager:
        """
        :param git: The checkout whose settings choose the rules.
        :return: The triager judging with the declared renames, the chosen rules and
            the plans given.
        """
        checkout = Path(git.run(GitSubcommand.REVISION_PARSE, GitOption.SHOW_TOP_LEVEL))
        default = PullRequestTriager()
        return replace(
            default,
            rename_sources=(
                *default.rename_sources,
                ArgumentDeclaration(declaration=self.declaration),
            ),
            rules=self.rule_options.applied_to(
                base=ReviewTriageSettings.from_checkout(root=checkout).selection
            ),
            plan_records=self.plan_records,
            sampling=ReviewSampling() if self.leaves_samples else None,
            type_checker=default.type_checker if self.has_type_checker else None,
        )


# %% the commands


class OptionGroupTitle(StrEnum):
    """
    The titles the help of the triage commands groups their options under.
    """

    COMPARISON_START = "Where to triage from"
    """
    The options choosing the commit a triage starts from.
    """


COMPARISON_START_GROUP = Group(
    OptionGroupTitle.COMPARISON_START, validator=validators.MutuallyExclusive()
)
"""
The options choosing the commit a triage starts from, at most one of them given.
"""

review_triage_app = App(
    name=ReviewTriageCommand.group,
    help="Tell a pull request's mechanical files from those a reviewer has to read.",
)
"""
The ``review-triage`` command group.
"""


@review_triage_app.command(name=ReviewTriageCommand.REPORT)
def report(
    pull_request: int,
    *,
    repository: str | None = None,
    rename: tuple[str, ...] = (),
    rejected_rename: tuple[str, ...] = (),
    since: Annotated[str | None, Parameter(group=COMPARISON_START_GROUP)] = None,
    last: Annotated[
        int | None,
        Parameter(group=COMPARISON_START_GROUP, validator=validators.Number(gte=1)),
    ] = None,
    from_merge_base: Annotated[
        bool, Parameter(group=COMPARISON_START_GROUP, negative=())
    ] = False,
    select_rule: tuple[TriageRule, ...] = (),
    ignore_rule: tuple[TriageRule, ...] = (),
    plan: tuple[str, ...] = (),
    samples: bool = True,
    type_checker: bool = True,
) -> ReviewTriageExitCode:
    """
    Print which files of a pull request need review, as Markdown; by default each file
    from where you last viewed it, leaving out the files you viewed as they are.

    :param pull_request: The pull request's number.
    :param repository: Its repository as ``owner/name``; the checkout's ``origin`` by
        default.
    :param rename: A rename as ``old=new``, outranking the description's; repeatable.
    :param rejected_rename: An old identifier whose rename is rejected; repeatable.
    :param since: The commit to triage from, such as the head commit you last reviewed;
        a file only merges of the base branch changed since is mechanical.
    :param last: How many of the pull request's last commits to triage, a merge counting
        as one, as GitHub's view of its last commits shows them.
    :param from_merge_base: Triage the whole change, not each file from where you last
        viewed it.
    :param select_rule: A rule to turn on, adding to the checkout's
        ``[tool.basstler.review-triage]`` settings in ``pyproject.toml``; repeatable.
    :param ignore_rule: A rule to turn off, one on by default included, outranking
        those settings; repeatable.
    :param plan: A code modification plan a commit applied, as ``commit=plan``, for a
        commit whose message does not record it; repeatable.
    :param samples: Leave one mechanical file showing each rename for review, the file
        defining the new name where it can; ``--no-samples`` leaves none.
    :param type_checker: Ask Pyrefly for the class of each object a method is called on
        that basstler does not find itself; ``--no-type-checker`` leaves such calls for
        review.
    :return: :attr:`ReviewTriageExitCode.SUCCESS`; a failure raises instead.
    """
    TriagePublication.from_arguments(
        pull_request=pull_request,
        repository=repository,
        declaration=TriageDeclaration.from_arguments(
            renames=rename, rejected_renames=rejected_rename
        ),
        since=since,
        last=last,
        select_rules=select_rule,
        ignore_rules=ignore_rule,
        from_merge_base=from_merge_base,
        plans=plan,
        leaves_samples=samples,
        has_type_checker=type_checker,
    ).publish(outputs=(MarkdownReport(),))
    return ReviewTriageExitCode.SUCCESS


@review_triage_app.command(name=ReviewTriageCommand.MARK_VIEWED)
def mark_viewed(
    pull_request: int,
    *,
    repository: str | None = None,
    workflow_repository: str | None = None,
    directly: bool = False,
    summary_only: bool = False,
    rename: tuple[str, ...] = (),
    rejected_rename: tuple[str, ...] = (),
    since: Annotated[str | None, Parameter(group=COMPARISON_START_GROUP)] = None,
    last: Annotated[
        int | None,
        Parameter(group=COMPARISON_START_GROUP, validator=validators.Number(gte=1)),
    ] = None,
    from_merge_base: Annotated[
        bool, Parameter(group=COMPARISON_START_GROUP, negative=())
    ] = False,
    select_rule: tuple[TriageRule, ...] = (),
    ignore_rule: tuple[TriageRule, ...] = (),
    plan: tuple[str, ...] = (),
    samples: bool = True,
    type_checker: bool = True,
) -> ReviewTriageExitCode:
    """
    Mark a pull request's mechanical files viewed for the logged-in account, or, where
    that fails, ask a repository's Actions to; then print the triage. By default each
    file from where that account last viewed it.

    :param pull_request: The pull request's number.
    :param repository: Its repository as ``owner/name``; the checkout's ``origin`` by
        default.
    :param workflow_repository: The repository whose Actions are asked when marking
        directly fails, as ``owner/name``; the checkout's ``origin`` by default.
    :param directly: Only mark them directly, never through Actions, as the workflow
        that marks them does.
    :param summary_only: Print only how many files need review, not the whole triage.
    :param rename: A rename as ``old=new``, outranking the description's; repeatable.
    :param rejected_rename: An old identifier whose rename is rejected; repeatable.
    :param since: The commit to triage from, such as the head commit you last reviewed;
        a file only merges of the base branch changed since is mechanical.
    :param last: How many of the pull request's last commits to triage, a merge counting
        as one, as GitHub's view of its last commits shows them.
    :param from_merge_base: Triage the whole change, not each file from where you last
        viewed it.
    :param select_rule: A rule to turn on, adding to the checkout's
        ``[tool.basstler.review-triage]`` settings in ``pyproject.toml``; repeatable.
    :param ignore_rule: A rule to turn off, one on by default included, outranking
        those settings; repeatable.
    :param plan: A code modification plan a commit applied, as ``commit=plan``, for a
        commit whose message does not record it; repeatable.
    :param samples: Leave one mechanical file showing each rename for review, the file
        defining the new name where it can; ``--no-samples`` leaves none.
    :param type_checker: Ask Pyrefly for the class of each object a method is called on
        that basstler does not find itself; ``--no-type-checker`` leaves such calls for
        review.
    :return: :attr:`ReviewTriageExitCode.SUCCESS`; a failure raises instead.
    :raises GraphQLErrorsReturned: If marking them directly, alone, fails.
    :raises FilesNotMarkedViewed: If neither way marks them.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    publication = TriagePublication.from_arguments(
        pull_request=pull_request,
        repository=repository,
        declaration=TriageDeclaration.from_arguments(
            renames=rename, rejected_renames=rejected_rename
        ),
        since=since,
        last=last,
        select_rules=select_rule,
        ignore_rules=ignore_rule,
        from_merge_base=from_merge_base,
        plans=plan,
        leaves_samples=samples,
        has_type_checker=type_checker,
    )
    outcome = publication.outcome()
    (TriageSummary() if summary_only else MarkdownReport()).publish(outcome=outcome)
    reference = PullRequestReference(
        repository=Repository.from_name_or_remote(name=repository, git=git),
        number=pull_request,
    )
    routes = ViewedMarkingRoutes(
        marking=ViewedMarking(
            github=GitHubRestClient(),
            checkpoints=publication.checkpoints,
        ),
        request=MarkViewedRequest(
            workflow_repository=Repository.from_name_or_remote(
                name=workflow_repository, git=git
            ),
            pull_request=reference,
        ),
        client=GitHubRestClient(),
        in_cloud_session=ClaudeCodeVariable.REMOTE.is_true(),
        directly=directly,
    )
    logger.info(routes.mark(outcome=outcome))
    return ReviewTriageExitCode.SUCCESS


@review_triage_app.command(name=ReviewTriageCommand.MARK_VIEWED_IN_REVIEWS)
def mark_viewed_in_reviews(
    *,
    repository: str | None = None,
    select_rule: tuple[TriageRule, ...] = (),
    ignore_rule: tuple[TriageRule, ...] = (),
    samples: bool = True,
    type_checker: bool = True,
) -> ReviewTriageExitCode:
    """
    Mark viewed, for the logged-in account, the mechanical files of every open pull
    request on a repository that asks it for a review or that it reviewed, each file
    from where that account last viewed it.

    :param repository: The repository as ``owner/name``; the checkout's ``origin`` by
        default.
    :param select_rule: A rule to turn on, adding to the checkout's
        ``[tool.basstler.review-triage]`` settings in ``pyproject.toml``; repeatable.
    :param ignore_rule: A rule to turn off, one on by default included, outranking
        those settings; repeatable.
    :param samples: Leave one mechanical file showing each rename for review;
        ``--no-samples`` leaves none.
    :param type_checker: Ask Pyrefly for the class of each object a method is called on
        that basstler does not find itself; ``--no-type-checker`` leaves such calls for
        review.
    :return: :attr:`ReviewTriageExitCode.SUCCESS`; a failure raises instead.
    :raises GraphQLErrorsReturned: Once every pull request was tried, if any was
        refused.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    github = GitHubRestClient()
    reviewed = ReviewedPullRequests(
        repository=Repository.from_name_or_remote(name=repository, git=git)
    )
    ReviewsMarking(repository=reviewed.repository, github=github, git=git).mark(
        outcomes=(
            TriagePublication(
                pull_request=reference.number,
                repository=reference.repository.full_name,
                rule_options=RuleSelection(
                    select=frozenset(select_rule), ignore=frozenset(ignore_rule)
                ),
                leaves_samples=samples,
                has_type_checker=type_checker,
            ).outcome()
            for reference in reviewed.references(github=github)
        )
    )
    return ReviewTriageExitCode.SUCCESS


@review_triage_app.command(name=ReviewTriageCommand.REQUEST_MARK_VIEWED)
def request_mark_viewed(
    pull_request: int,
    *,
    repository: str | None = None,
    workflow_repository: str | None = None,
) -> ReviewTriageExitCode:
    """
    Ask a repository's mark-viewed workflow to mark a pull request's mechanical files
    viewed, for the account whose token that repository stores.

    :param pull_request: The pull request's number.
    :param repository: Its repository as ``owner/name``; the checkout's ``origin`` by
        default.
    :param workflow_repository: The repository whose workflow marks the files, as
        ``owner/name``; the checkout's ``origin`` by default.
    :return: :attr:`ReviewTriageExitCode.SUCCESS`; a failure raises instead.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    reference = PullRequestReference(
        repository=Repository.from_name_or_remote(name=repository, git=git),
        number=pull_request,
    )
    request = MarkViewedRequest(
        workflow_repository=Repository.from_name_or_remote(
            name=workflow_repository, git=git
        ),
        pull_request=reference,
    )
    runs = request.send(client=GitHubRestClient())
    logger.info(
        f"Asked {request.workflow_repository.full_name}'s Actions to mark the "
        f"mechanical files of {reference.url} viewed; the run shows at {runs}"
    )
    return ReviewTriageExitCode.SUCCESS


@review_triage_app.command(name=ReviewTriageCommand.SET_UP_MARK_VIEWED)
def set_up_mark_viewed(
    *,
    workflow_repository: str | None = None,
    repository: str | None = None,
    branch_or_tag: str = BasstlerProject.default_branch.name,
    in_reviews_schedule: str | None = None,
) -> ReviewTriageExitCode:
    """
    Set a repository's Actions up to mark files viewed, as far as a command can, and
    print what each step came to and the steps left to you.

    :param workflow_repository: The repository whose Actions mark the files, as
        ``owner/name``; the checkout's ``origin`` by default.
    :param repository: The repository the pull requests are opened on; the workflow
        repository's parent, or itself, by default.
    :param branch_or_tag: The basstler branch or tag the installed workflow runs.
    :param in_reviews_schedule: A cron expression, in UTC, on which the workflow also
        marks every open pull request on *repository* that the token's owner reviews.
    :return: :attr:`ReviewTriageExitCode.SUCCESS`; a failure raises instead.
    :raises InvalidCronExpression: If the schedule is not a cron expression.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    setup = MarkViewedSetup(
        workflow_repository=Repository.from_name_or_remote(
            name=workflow_repository, git=git
        ),
        pull_request_repository=(
            Repository.parse(text=repository) if repository else None
        ),
        branch_or_tag=branch_or_tag,
        reviews_schedule=(
            CronExpression.parse(text=in_reviews_schedule)
            if in_reviews_schedule
            else None
        ),
    )
    logger.info(setup.run(client=GitHubRestClient()))
    return ReviewTriageExitCode.SUCCESS


@review_triage_app.command(name=ReviewTriageCommand.DECLARE)
def declare(
    *, rename: tuple[str, ...] = (), rejected_rename: tuple[str, ...] = ()
) -> ReviewTriageExitCode:
    """
    Print the comment declaring renames, to paste into a pull request's description.

    :param rename: A rename as ``old=new``; repeatable.
    :param rejected_rename: An old identifier whose detected rename is rejected;
        repeatable.
    :return: :attr:`ReviewTriageExitCode.SUCCESS`; a failure raises instead.
    """
    logger.info(
        TriageDeclaration.from_arguments(
            renames=rename, rejected_renames=rejected_rename
        ).comment()
    )
    return ReviewTriageExitCode.SUCCESS


@Parameter(name="*")
@dataclass(frozen=True, kw_only=True)
class SplitSettings:
    """
    Which commits a split replaces, and which renames count as mechanical in it.
    """

    rename: tuple[str, ...] = ()
    """
    A rename as old=new, outranking the description's; repeatable.
    """

    rejected_rename: tuple[str, ...] = ()
    """
    An old identifier whose rename is rejected; repeatable.
    """

    since: Annotated[str | None, Parameter(group=COMPARISON_START_GROUP)] = None
    """
    The commit to split from, keeping the commits up to it.
    """

    last: Annotated[
        int | None,
        Parameter(group=COMPARISON_START_GROUP, validator=validators.Number(gte=1)),
    ] = None
    """
    How many of the pull request's last commits to split.
    """

    from_merge_base: Annotated[
        bool, Parameter(group=COMPARISON_START_GROUP, negative=())
    ] = False
    """
    Split the whole change, not only what changed since your last review.
    """


@review_triage_app.command(name=ReviewTriageCommand.SPLIT_MECHANICAL)
def split_mechanical(
    pull_request: int,
    *,
    repository: str | None = None,
    settings: Annotated[SplitSettings | None, Parameter()] = None,
) -> ReviewTriageExitCode:
    """
    Replace a pull request's commits since your last review with one making the changes
    the triage proves mechanical and one making every other change, whose tree is the
    former head's, and summarise the first in the description. Nothing is pushed unless
    the proof holds.

    :param pull_request: The pull request's number.
    :param repository: Its repository as ``owner/name``; the checkout's ``origin`` by
        default.
    :param settings: The commits split, and the renames given and rejected.
    :return: :attr:`ReviewTriageExitCode.SUCCESS`; a failure raises instead.
    :raises MissingHeadRepositoryError: If the repository holding its branch is deleted.
    """
    chosen = settings or SplitSettings()
    publication = TriagePublication.from_arguments(
        pull_request=pull_request,
        repository=repository,
        declaration=TriageDeclaration.from_arguments(
            renames=chosen.rename, rejected_renames=chosen.rejected_rename
        ),
        since=chosen.since,
        last=chosen.last,
        from_merge_base=chosen.from_merge_base,
        leaves_samples=False,
        default_start=LastReviewStart(),
    )
    git = GitCommandRunner(working_directory=Path.cwd())
    changes = publication.changes(git=git)
    head_repository = changes.pull_request.tips.head.named_repository
    if head_repository is None:
        raise MissingHeadRepositoryError(pull_request=pull_request)
    split = MechanicalSplitter(git=git, triager=publication.triager(git=git)).split(
        changes=changes
    )
    if split is None:
        logger.info(
            f"#{pull_request} changes wholly mechanically, or nothing mechanically, "
            f"since {changes.start.reason}; its branch is unchanged."
        )
        return ReviewTriageExitCode.SUCCESS
    clone_root = GitHubAddress.clone_root_for(
        remote_url=git.remote_address(remote=publication.remote)
    )
    split.publish(
        git=git,
        location=head_repository.repository.clone_url_under(root=clone_root),
    )
    reference = PullRequestReference(
        repository=Repository.from_name_or_remote(name=repository, git=git),
        number=pull_request,
    )
    GitHubRestClient().send(
        write=PullRequestDescription(
            repository=reference.repository,
            number=reference.number,
            body=split.description(reference=reference),
        )
    )
    logger.info(
        f"#{pull_request} now makes its mechanical changes in "
        f"{split.mechanical_commit} and every other change in "
        f"{split.remaining_commit}; review the second: "
        f"{reference.commit_url(commit=split.remaining_commit)}"
    )
    return ReviewTriageExitCode.SUCCESS
