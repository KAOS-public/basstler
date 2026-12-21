"""
The ``basstler judge`` commands: a judge that learns what the owner judges on, in shadow
only.

Nothing it predicts is posted, and everything it learns stays in the judge's store.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from functools import cached_property
from pathlib import Path

from cyclopts import App, Parameter

from basstler.git.commands import GitCommandRunner
from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubPath, GitHubRestClient
from basstler.github.repository import PullRequestReference
from basstler.locations import ClaudeCodeVariable
from basstler.review_comments.notes import ReviewCommentNotes
from basstler.review_comments.records import PullRequestReviewRecord
from basstler.review_judge.backtest import (
    Backtest,
    HeldOutReviews,
    brief_without_learning,
)
from basstler.review_judge.change import ChangeReader
from basstler.review_judge.command_names import JudgeCommand
from basstler.review_judge.comparison import (
    Comparison,
    RepositoryReport,
    ReviewComparer,
)
from basstler.review_judge.exceptions import JudgeExitCode, NotJudgedError
from basstler.review_judge.gates import GateProposal, GateProposer
from basstler.review_judge.judgement_log import JudgementLog
from basstler.review_judge.judging import Judge, JudgeBrief
from basstler.review_judge.language_model import HeadlessClaudeCode
from basstler.review_judge.learning import CatalogueLearner
from basstler.review_judge.owner_comments import OwnerComment, OwnerCommentReader
from basstler.review_judge.proposals import CatalogueReach
from basstler.review_judge.reviewed_pull_request import ReviewedPullRequestReader
from basstler.review_judge.store import JudgedProjectFile, JudgeStore, StoreLocation
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile
from basstler.upstream_reviews.readers import ReadSource

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% what every command works on


@Parameter(name="*")
@dataclass(frozen=True)
class JudgeOptions:
    """
    Where the judge keeps what it learned, and which model it asks.
    """

    store: Path | None = None
    """
    The judge's store, in basstler's home directory when not given.
    """

    model: str = HeadlessClaudeCode.model
    """
    The model asked.
    """

    effort: str = HeadlessClaudeCode.effort
    """
    How much the model thinks before answering.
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
        The model asked.
        """
        return HeadlessClaudeCode(self.model, self.effort)


THE_USERS_STORE = JudgeOptions()
"""
The user's own store and the default model.
"""


@dataclass(frozen=True)
class JudgedClone:
    """
    The clone whose repository is judged, with the owner's comments its notes keep.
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
    def notes(self) -> ReviewCommentNotes:
        """
        The review comments kept in the clone's personal notes, fetched now.
        """
        notes = ReviewCommentNotes.of_clone(self.project_root, os.environ, self.github)
        notes.branch.fetch()
        return notes

    @cached_property
    def owner(self) -> GitHubAccount:
        """
        The account whose comments are learned from: the credential's own.
        """
        return GitHubAccount.from_json(
            self.github.get(str(GitHubPath.AUTHENTICATED_USER))
        )

    @cached_property
    def comments(self) -> list[OwnerComment]:
        """
        Everything the owner wrote in the threads the notes keep, oldest first.
        """
        return OwnerCommentReader(self.owner).comments_of_every(
            self.notes.every_saved()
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
        return PullRequestReference(self.notes.repository, number)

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


@judge_app.command(name=JudgeCommand.LEARN)
def learn(*, options: JudgeOptions = THE_USERS_STORE) -> JudgeExitCode:
    """
    Propose criteria and decision kinds from the owner's saved review comments, in place
    of the ones proposed before; confirmed ones stay.

    :param options: The store and the model.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    clone = JudgedClone.of_session()
    repository_set = options.judge_store.of_repository(clone.notes.repository)
    general_set = options.judge_store.general
    learned = CatalogueLearner(options.language_model).learn(
        clone.comments,
        [
            entry.name
            for confirmed in (general_set, repository_set)
            for entry in (
                *confirmed.criteria.entries,
                *confirmed.decision_kinds.entries,
            )
        ],
    )
    repository_set.replace_proposals(learned.criteria, learned.decision_kinds)
    repository_set.replace_habits(learned.habits)
    without_lesson = learned.without_lesson(clone.comments)
    repository_set.replace_comments_without_lesson(without_lesson)
    logger.info(
        f"Proposed {len(learned.criteria)} criteria and {len(learned.decision_kinds)} "
        f"decision kinds from {len(clone.comments)} comments, all unconfirmed, in "
        f"{repository_set.directory}. {len(without_lesson)} comments taught nothing: "
        f"see {StoreLocation.COMMENTS_WITHOUT_LESSON}."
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
    :param options: The store and the model.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    clone = JudgedClone.of_session()
    pull_request = clone.pull_request(pull_request_number)
    brief = JudgeBrief.from_store(
        options.judge_store, pull_request.repository, clone.comments, unconfirmed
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
    :param options: The store and the model.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    :raises NotJudgedError: If the store holds no prediction for it.
    """
    clone = JudgedClone.of_session()
    pull_request = clone.pull_request(pull_request_number)
    log = JudgementLog(options.judge_store.of_repository(pull_request.repository))
    judgement = log.judgement(pull_request_number)
    if judgement is None:
        raise NotJudgedError(pull_request)
    threads = (
        ReadSource.detect()
        .reader(pull_request.repository, pull_request.repository.owner)
        .read_review_threads(pull_request_number)
    )
    comments = OwnerCommentReader(clone.owner).comments_of(
        PullRequestReviewRecord.from_threads(pull_request, threads, datetime.now(UTC))
    )
    comparison = ReviewComparer(options.language_model).compare(
        judgement,
        comments,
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

    :param options: The store and the model.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    repository = JudgedClone.of_session().notes.repository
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

    :param options: The store and the model.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    clone = JudgedClone.of_session()
    store = options.judge_store
    repository_set = store.of_repository(clone.notes.repository)
    gates = GateProposer(options.language_model).propose(
        JudgeBrief.from_store(
            store,
            clone.notes.repository,
            clone.comments,
            [proposal.name for proposal in repository_set.proposals],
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
    :param options: The store and the model.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    repository = JudgedClone.of_session().notes.repository
    options.judge_store.confirm(repository, name, reach, datetime.now(UTC), question)
    logger.info(f"Confirmed {name} ({reach}).")
    return JudgeExitCode.SUCCESS


@judge_app.command(name=JudgeCommand.BACKTEST)
def backtest(
    *,
    since: date,
    until: date | None = None,
    without_learning: bool = False,
    options: JudgeOptions = THE_USERS_STORE,
) -> JudgeExitCode:
    """
    Learn from the reviews made before a day, judge the pull requests reviewed since as
    they were at the owner's first comment, and print how that compares.

    :param since: The first day held out, in UTC.
    :param until: The day from which on pull requests are left out of the test.
    :param without_learning: Judge with one general question instead of what was
        learned, to see what the learning adds.
    :param options: The store and the model. Give a store of its own: it holds what was
        learned from the older reviews only.
    :return: :attr:`JudgeExitCode.SUCCESS`; a failure raises instead.
    """
    clone = JudgedClone.of_session()
    test = Backtest(
        clone.notes.repository,
        HeldOutReviews.split_at(
            datetime.combine(since, time.min, UTC),
            clone.notes.every_saved(),
            OwnerCommentReader(clone.owner),
            None if until is None else datetime.combine(until, time.min, UTC),
        ),
        options.language_model,
        clone.changes,
        ReviewedPullRequestReader(clone.github, clone.owner),
        options.judge_store,
    )
    brief = brief_without_learning() if without_learning else test.learn()
    _print_reports(test.run(brief, datetime.now(UTC)))
    return JudgeExitCode.SUCCESS


def _print_reports(comparisons: Sequence[Comparison]) -> None:
    """
    :param comparisons: Pull requests compared.
    """
    if not comparisons:
        logger.info("No pull request has been compared yet.")
    for repository_report in RepositoryReport.from_comparisons(comparisons):
        logger.info(repository_report.markdown)
