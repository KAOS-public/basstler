"""
The ``basstler judge`` commands: a judge that learns what the owner judges on, in shadow
only.

Nothing it predicts is posted, and everything it learns stays in the judge's store.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path

from cyclopts import App, Parameter

from basstler.git.commands import GitCommandRunner
from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubPath, GitHubRestClient
from basstler.github.repository import PullRequestReference, Repository
from basstler.locations import ClaudeCodeVariable
from basstler.review_comments.notes import ReviewCommentNotes
from basstler.review_judge.backtest import Backtest, HeldOutReviews
from basstler.review_judge.change import ChangeReader
from basstler.review_judge.command_names import JudgeCommand
from basstler.review_judge.comparison import (
    Comparison,
    RepositoryReport,
    ReviewComparer,
)
from basstler.review_judge.exceptions import (
    JudgeExitCode,
    NotJudgedError,
    NotReviewedError,
)
from basstler.review_judge.gates import GateProposal, GateProposer
from basstler.review_judge.judgement_log import JudgementLog
from basstler.review_judge.judging import Judge, JudgeBrief
from basstler.review_judge.language_model import HeadlessClaudeCode
from basstler.review_judge.owner_comments import OwnerCommentReader
from basstler.review_judge.owner_learning import OwnerLearner
from basstler.review_judge.proposals import CatalogueReach
from basstler.review_judge.reviewed_pull_request import ReviewedPullRequestReader
from basstler.review_judge.review_posts import ReviewPostReader
from basstler.review_judge.store import JudgedProjectFile, JudgeStore, StoreLocation
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% what every command works on


@Parameter(name="*")
@dataclass(frozen=True)
class JudgeOptions:
    """
    Where the judge keeps what it learned, and which models it asks.
    """

    store: Path | None = None
    """
    The judge's store, in basstler's home directory when not given.
    """

    model: str = "sonnet"
    """
    The model that reads comments and changes and matches points.
    """

    generalising_model: str = "opus"
    """
    The model that drafts criteria.
    """

    effort: str = "medium"
    """
    How much either model thinks before answering.
    """

    @property
    def judge_store(self) -> JudgeStore:
        """
        The store named, or the user's own.
        """
        if self.store is None:
            return JudgeStore.for_current_user()
        return JudgeStore(self.store)

    @property
    def language_model(self) -> HeadlessClaudeCode:
        """
        The model that reads and matches.
        """
        return HeadlessClaudeCode(self.model, self.effort)

    @property
    def learner(self) -> OwnerLearner:
        """
        Learns into the store named.
        """
        return OwnerLearner(
            self.judge_store,
            self.language_model,
            HeadlessClaudeCode(self.generalising_model, self.effort),
        )


THE_USERS_STORE = JudgeOptions()
"""
The user's own store and the default models.
"""


@dataclass(frozen=True)
class JudgedClone:
    """
    The clone whose repository is judged.
    """

    project_root: Path
    """
    The clone.
    """

    github: GitHubRestClient
    """
    Answers for the repository with the owner's credential.
    """

    @classmethod
    def of_session(cls) -> JudgedClone:
        """
        :return: The clone the session works in.
        """
        return cls(
            Path(os.environ.get(ClaudeCodeVariable.PROJECT_DIRECTORY, Path.cwd())),
            GitHubRestClient(),
        )

    @cached_property
    def repository(self) -> Repository:
        """
        The clone's repository.
        """
        return ReviewCommentNotes.of_clone(
            self.project_root, os.environ, self.github
        ).repository

    @cached_property
    def owner(self) -> GitHubAccount:
        """
        The account whose reviews are learned from: the credential's own.
        """
        return GitHubAccount.from_json(
            self.github.get(str(GitHubPath.AUTHENTICATED_USER))
        )

    @property
    def changes(self) -> ChangeReader:
        """
        Reads the changes of the repository's pull requests.
        """
        return ChangeReader(GitCommandRunner(self.project_root), self.github)

    def pull_request(self, number: int) -> PullRequestReference:
        """
        :param number: A pull request's number.
        :return: That pull request of the clone's repository.
        """
        return PullRequestReference(self.repository, number)

    def written_rules(self) -> str:
        """
        :return: The project's rules for its contributors, empty when it has none.
        """
        rules = TextFile(self.project_root / JudgedProjectFile.RULES)
        return rules.read() if rules.path.exists() else ""


# %% the commands

judge_app = App(
    name=JudgeCommand.group,
    help="Predict what the owner would say of a pull request, learned from the owner's "
    "own reviews. Decides and posts nothing.",
)
"""
The ``judge`` command group.
"""


@judge_app.command(name=JudgeCommand.GATHER)
def gather(
    repository: str, *, options: JudgeOptions = THE_USERS_STORE
) -> JudgeExitCode:
    """
    Read everything the owner wrote in reviews of a repository's pull requests, and keep
    it to learn from.

    :param repository: The repository, as OWNER/NAME.
    :param options: The store and the models.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    clone = JudgedClone.of_session()
    reviewed = Repository.parse(repository)
    reader = OwnerCommentReader(clone.owner)
    reviews = [
        review
        for posts in ReviewPostReader(clone.github, reviewed).read_reviewed_by(
            clone.owner
        )
        if (review := reader.review_in(posts)) is not None
    ]
    options.judge_store.of_repository(reviewed).reviews.write(reviews)
    logger.info(
        f"Kept {sum(len(review.comments) for review in reviews)} comments on "
        f"{len(reviews)} pull requests of {reviewed.full_name}."
    )
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.LEARN)
def learn(*, options: JudgeOptions = THE_USERS_STORE) -> JudgeExitCode:
    """
    Propose criteria and decision kinds from every review gathered, in place of the ones
    proposed before; those the owner answered stay.

    .. warning:: What holds for every repository is learned from all of them together:
        gather no private repository into a store also used for public ones.

    :param options: The store and the models.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    store = options.judge_store
    learned = options.learner.learn(store.reviews)
    logger.info(
        f"Proposed {len(learned.criteria)} criteria and {len(learned.decision_kinds)} "
        f"decision kinds, all unconfirmed, in {store.root}."
    )
    for standing in store.standings.read():
        logger.info(
            f"{standing.name}: weight {standing.weight}, {standing.subject}, "
            f"{standing.raised_on_others_work} on others' work, "
            f"{standing.raised_on_own_work} on the owner's own"
        )
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.PREDICT)
def predict(
    pull_request_number: int,
    *,
    unconfirmed: tuple[str, ...] = (),
    options: JudgeOptions = THE_USERS_STORE,
) -> JudgeExitCode:
    """
    Print the few points the owner's confirmed criteria raise on a pull request, and
    keep them to compare with the review.

    :param pull_request_number: The pull request to judge.
    :param unconfirmed: The name of a proposed criterion to judge by as if the owner had
        confirmed it; repeatable.
    :param options: The store and the models.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    clone = JudgedClone.of_session()
    pull_request = clone.pull_request(pull_request_number)
    store = options.judge_store
    brief = JudgeBrief.from_store(
        store, pull_request.repository, store.comments, unconfirmed
    )
    judgement = Judge(options.language_model, clone.changes, brief).judge(
        clone.changes.read(pull_request), datetime.now(UTC)
    )
    JudgementLog(
        options.judge_store.of_repository(pull_request.repository)
    ).keep_judgement(judgement)
    logger.info(judgement.report)
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.COMPARE)
def compare(
    pull_request_number: int,
    *,
    options: JudgeOptions = THE_USERS_STORE,
) -> JudgeExitCode:
    """
    Compare the prediction kept for a pull request with what the owner wrote on it, as
    GitHub has it now, and print what was caught, missed and raised without need.

    :param pull_request_number: A pull request judged before the owner reviewed it.
    :param options: The store and the models.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    :raises NotJudgedError: If the store holds no prediction for it.
    :raises NotReviewedError: If the owner wrote nothing on it yet.
    """
    clone = JudgedClone.of_session()
    pull_request = clone.pull_request(pull_request_number)
    log = JudgementLog(options.judge_store.of_repository(pull_request.repository))
    judgement = log.judgement(pull_request_number)
    if judgement is None:
        raise NotJudgedError(pull_request)
    review = OwnerCommentReader(clone.owner).review_in(
        ReviewPostReader(clone.github, pull_request.repository).read(pull_request)
    )
    if review is None:
        raise NotReviewedError(pull_request)
    comparison = ReviewComparer(options.language_model).compare(
        judgement,
        review,
        ReviewedPullRequestReader(clone.github, clone.owner).decision_records(
            pull_request
        ),
    )
    log.keep_comparison(comparison)
    _print_reports([comparison])
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.REPORT)
def report(*, options: JudgeOptions = THE_USERS_STORE) -> JudgeExitCode:
    """
    Print what was caught, missed and raised without need on every pull request of the
    repository compared so far, by kind of change.

    :param options: The store and the models.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    repository = JudgedClone.of_session().repository
    _print_reports(
        JudgementLog(options.judge_store.of_repository(repository)).comparisons()
    )
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.PROPOSE_GATES)
def propose_gates(
    *,
    options: JudgeOptions = THE_USERS_STORE,
) -> JudgeExitCode:
    """
    Propose a check, a test or a fix for each criterion a script could ask, and keep the
    proposals for the owner to accept.

    :param options: The store and the models.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    clone = JudgedClone.of_session()
    store = options.judge_store
    repository_set = store.of_repository(clone.repository)
    gates = GateProposer(options.language_model).propose(
        JudgeBrief.from_store(
            store,
            clone.repository,
            store.comments,
            [
                proposal.name
                for entry_set in (store.general, repository_set)
                for proposal in entry_set.proposals
            ],
        ),
        clone.written_rules(),
    )
    repository_set.stored_list(StoreLocation.GATE_PROPOSALS, GateProposal).write(gates)
    for gate in gates:
        logger.info(f"{gate.criterion}: {gate.form}. {gate.detects}")
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.CONFIRM)
def confirm(
    name: str,
    *,
    reach: CatalogueReach,
    question: str | None = None,
    options: JudgeOptions = THE_USERS_STORE,
) -> JudgeExitCode:
    """
    Record that the owner confirmed a proposed criterion or decision kind.

    :param name: The proposal's name.
    :param reach: Whether the owner wants it asked of this repository only, or of every
        one.
    :param question: The owner's own wording of what it asks, when it was reworded.
    :param options: The store and the models.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    repository = JudgedClone.of_session().repository
    options.judge_store.confirm(repository, name, reach, datetime.now(UTC), question)
    logger.info(f"Confirmed {name} ({reach}).")
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.REFUSE)
def refuse(name: str, *, options: JudgeOptions = THE_USERS_STORE) -> JudgeExitCode:
    """
    Record that the owner said no to a proposed criterion or decision kind, which is
    then never proposed again.

    :param name: The proposal's name.
    :param options: The store and the models.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    repository = JudgedClone.of_session().repository
    options.judge_store.refuse(repository, name, datetime.now(UTC))
    logger.info(f"Dropped {name}: the owner refused it.")
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.BACKTEST)
def backtest(
    *clones: Path,
    share: float = 0.2,
    untouched_share: float = 0.0,
    big_step: int = 1,
    least_chance: int = 4,
    options: JudgeOptions = THE_USERS_STORE,
) -> JudgeExitCode:
    """
    Learn from the older reviews, judge the newest pull requests of each repository as
    they were at the owner's first comment, and print how that compares.

    :param clones: The clones of the repositories to test on.
    :param share: The share of each repository's reviews held out, the newest by date.
    :param untouched_share: The share newer than those, left alone for a later test.
    :param big_step: Of the big pull requests held out, test on one in so many by date.
    :param least_chance: The least chance in ten a point is raised with.
    :param options: The store and the models. Give a store of its own, holding only the
        reviews gathered: what is learned here comes from the older ones.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    tested = [JudgedClone(clone, GitHubRestClient()) for clone in clones]
    test = Backtest(
        HeldOutReviews.newest(
            options.judge_store.reviews, share, untouched_share
        ).with_fewer_big_ones(big_step),
        options.learner,
        options.language_model,
        {clone.repository: clone.changes for clone in tested},
        ReviewedPullRequestReader(tested[0].github, tested[0].owner),
        least_chance_in_ten=least_chance,
    )
    briefs = {clone.repository: test.brief_for(clone.repository) for clone in tested}
    _print_reports(test.run(briefs, datetime.now(UTC)))
    return JudgeExitCode.SUCCESS


def _print_reports(comparisons: Sequence[Comparison]) -> None:
    """
    :param comparisons: Pull requests compared.
    """
    if not comparisons:
        logger.info("No pull request has been compared yet.")
    for repository_report in RepositoryReport.from_comparisons(comparisons):
        logger.info(repository_report.markdown)
