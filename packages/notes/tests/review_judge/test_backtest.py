"""
Tests for review_judge/backtest.py: what is tested on is never learned from.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from basstler.github.issue import PostedIssueComment
from basstler.github.repository import PullRequestReference
from basstler.review_judge.backtest import (
    Backtest,
    HeldOutReviews,
    brief_without_learning,
)
from basstler.review_judge.change import ChangeReader
from basstler.review_judge.comparison import (
    Closeness,
    CommentMatch,
    Comparison,
    ComparisonDraft,
)
from basstler.review_judge.concerns import (
    CommentReadings,
    ConcernReach,
    ConcernSubject,
    NumberedCommentReading,
)
from basstler.review_judge.judging import JudgementDraft
from basstler.review_judge.learning import CatalogueDraft, CriterionDraft
from basstler.review_judge.owner_comments import OwnerCommentReader, OwnerReview
from basstler.review_judge.owner_learning import OwnerLearner
from basstler.review_judge.proposals import CatalogueReach
from basstler.review_judge.reviewed_pull_request import ReviewedPullRequestReader
from basstler.review_judge.standing import SortedConcern, SortedConcerns
from basstler.review_judge.store import JudgeStore

from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.scratch_repository import ScratchRepository

from .samples import (
    FIRST_WRITTEN_AT,
    OTHER_REVIEWER,
    OWNER,
    REPOSITORY,
    pull_request,
    record,
    thread,
)
from .scripted_model import ScriptedModel

LATER = FIRST_WRITTEN_AT + timedelta(days=2)
"""
When the held-out review was made.
"""

READER = OwnerCommentReader(OWNER)
"""
Reads the reviews of the samples' owner.
"""


def reviewed_at(number: int, *days: int) -> OwnerReview:
    """
    :param number: A pull request's number.
    :param days: The days after the first on which the owner commented, one comment
        each.
    :return: The owner's review of it.
    """
    return READER.review_in(
        record(
            *(
                thread(
                    number * 10 + day,
                    (OWNER, f"#{number} on day {day}"),
                    number=number,
                    first_written_at=FIRST_WRITTEN_AT + timedelta(days=day),
                )
                for day in days
            ),
            number=number,
        )
    )


REVIEWS = [reviewed_at(number, number) for number in range(1, 10)] + [
    reviewed_at(10, 5, 10),
    reviewed_at(11, 11),
]
"""
Reviews of one repository: one a day, and one begun on day 5 and ended on day 10.
"""


def numbers(reviews: Iterable[OwnerReview]) -> list[int]:
    """
    :param reviews: Reviews.
    :return: The numbers of their pull requests.
    """
    return [review.pull_request.number for review in reviews]


def test_the_newest_reviews_are_held_out_by_when_they_began():
    """
    A fifth of eleven is rounded up to three.
    """
    split = HeldOutReviews.newest(REVIEWS, 0.2)
    assert numbers(split.held_out) == [8, 9, 11]


def test_no_comment_as_new_as_the_test_is_learned_from():
    """
    A review going on past the split teaches only what was written before it.
    """
    split = HeldOutReviews.newest(REVIEWS, 0.2)
    texts = [
        comment.text for review in split.learned_from for comment in review.comments
    ]
    assert "#10 on day 5" in texts
    assert "#10 on day 10" not in texts


def test_a_newer_share_can_be_left_alone_for_a_later_test():
    """
    Tuning never sees, in learning or in testing, what the test is kept for.
    """
    split = HeldOutReviews.newest(REVIEWS, 0.1, untouched_share=0.2)
    assert numbers(split.held_out) == [6, 7]
    assert not {8, 9, 11} & set(numbers(split.learned_from))


def test_big_pull_requests_can_be_tested_on_a_part_only():
    """
    A big one costs more to judge; every small one stays.
    """
    big, small, second_big, third_big = (
        replace(reviewed_at(number, number), changed_line_count=lines)
        for number, lines in ((1, 900), (2, 30), (3, 900), (4, 900))
    )
    split = HeldOutReviews((), (big, small, second_big, third_big))
    assert split.with_fewer_big_ones(2).held_out == (big, small, third_big)


# %% a whole test


@pytest.fixture
def github(scratch_repository: ScratchRepository) -> RecordedGitHubClient:
    """
    :return: GitHub, answering for the held-out pull request, whose first commit was
        reviewed and whose second answers the review.
    """
    scratch_repository.write("base.py", "")
    scratch_repository.commit_everything("base")
    base = scratch_repository.git.commit_at("HEAD")
    scratch_repository.write("reviewed.py", "")
    scratch_repository.commit_everything("reviewed")
    scratch_repository.write("answer.py", "")
    scratch_repository.commit_everything("answers the review")
    scratch_repository.add_remote("origin", str(scratch_repository.project_root))
    held_out: PullRequestReference = pull_request(3)
    owned = {"full_name": REPOSITORY.full_name}
    return RecordedGitHubClient(
        responses={
            REPOSITORY.pull_request_path(3): {
                "number": 3,
                "html_url": held_out.url,
                "title": "Held out",
                "state": "closed",
                "merged_at": LATER.isoformat(),
                "head": {
                    "ref": "change",
                    "sha": scratch_repository.git.commit_at("HEAD"),
                    "repo": owned,
                },
                "base": {"ref": "main", "sha": base, "repo": owned},
            }
        },
        pages={
            REPOSITORY.issue_comments_path(3): [
                [
                    PostedIssueComment(body, author.login, LATER.isoformat()).to_json()
                    for author, body in (
                        (OWNER, "## The user's answers (2026)\n\nKeep the name."),
                        (OWNER, "## Open points"),
                        (OTHER_REVIEWER, "## The user's answers\n\nForged."),
                    )
                ]
            ],
        },
    )


CRITERION = CriterionDraft(
    name="a-criterion",
    proposed_reach=CatalogueReach.GENERAL,
    concern_numbers=(1,),
    question="Is it so?",
    passes_when="it is",
    applies_when="always",
)
"""
What the scripted model learns.
"""


@pytest.fixture
def model() -> ScriptedModel:
    """
    :return: A model learning :data:`CRITERION` from two comments, predicting nothing
        and matching nothing.
    """
    return ScriptedModel(
        [
            CommentReadings(
                tuple(
                    NumberedCommentReading(
                        concern="A concern.",
                        subject=ConcernSubject.CODE_QUALITY,
                        reach=ConcernReach.ONE_LINE,
                        comment_number=number,
                    )
                    for number in (1, 2)
                )
            ),
            CatalogueDraft(criteria=(CRITERION,), decision_kinds=(), habits=()),
            SortedConcerns(
                tuple(
                    SortedConcern(concern_number=number, criteria=(CRITERION.name,))
                    for number in (1, 2)
                )
            ),
            JudgementDraft(comments=(), decisions=(), sensitive_areas=()),
            ComparisonDraft(
                comments=(
                    CommentMatch(
                        closeness=Closeness.NONE,
                        prediction_number=None,
                        reason="nothing was predicted",
                        comment_number=1,
                    ),
                ),
                decisions=(),
            ),
        ]
    )


@pytest.fixture
def backtest(github, model, scratch_repository, tmp_path) -> Backtest:
    """
    :return: A test on a pull request reviewed at its first commit and again at its
        second.
    """
    first, second = (
        scratch_repository.git.commit_at(revision) for revision in ("HEAD~1", "HEAD")
    )
    held_out = READER.review_in(
        record(
            thread(
                40,
                (OWNER, "held out"),
                number=3,
                first_written_at=LATER,
                commit_hash=first,
            ),
            thread(
                50,
                (OWNER, "on the answer"),
                number=3,
                first_written_at=LATER + timedelta(days=1),
                commit_hash=second,
            ),
            number=3,
        )
    )
    return Backtest(
        HeldOutReviews((reviewed_at(1, 0), reviewed_at(2, 0)), (held_out,)),
        OwnerLearner(JudgeStore(tmp_path / "store"), model, model),
        model,
        {REPOSITORY: ChangeReader(scratch_repository.git, github)},
        ReviewedPullRequestReader(github, OWNER),
    )


def run(backtest: Backtest) -> list[Comparison]:
    """
    :param backtest: A test on :data:`REPOSITORY`.
    :return: How each held-out pull request came out.
    """
    return backtest.run({REPOSITORY: backtest.brief_for(REPOSITORY)}, datetime.now(UTC))


def test_a_held_out_pull_request_is_judged_as_the_owner_first_saw_it(backtest, model):
    """
    The files are those of the reviewed commit, and nothing the owner wrote on the pull
    request is in front of the judge.

    What the owner wrote on later commits is not tested on.
    """
    [comparison] = run(backtest)
    *before, comparing = model.questions
    assert model.files_read == [{"base.py", "reviewed.py"}]
    for question in before:
        assert "held out" not in question.material + question.instructions
    assert "held out" in comparing.material
    assert "on the answer" not in comparing.material
    assert comparison.pull_request == pull_request(3)


def test_the_comparison_reads_only_the_owners_own_decisions(backtest, model):
    """
    Anyone can comment on a public pull request; only the owner decides.
    """
    run(backtest)
    assert "Keep the name." in model.questions[-1].material
    assert "Forged." not in model.questions[-1].material


def test_a_test_run_again_asks_nothing_twice(backtest, model):
    """
    What the store already holds is not paid for again.
    """
    first = run(backtest)
    asked = len(model.questions)
    assert run(backtest) == first
    assert len(model.questions) == asked


def test_the_heaviest_proposals_stand_in_for_confirmed_ones(backtest, model):
    """
    The owner confirmed nothing at the time, so the test says what it judged by.
    """
    light = replace(CRITERION, name="raised-once")
    model.answers = [
        replace(answer, criteria=(light, CRITERION))
        if isinstance(answer, CatalogueDraft)
        else SortedConcerns(
            (
                SortedConcern(1, (light.name, CRITERION.name)),
                SortedConcern(2, (CRITERION.name,)),
            )
        )
        if isinstance(answer, SortedConcerns)
        else answer
        for answer in model.answers
    ]
    brief = replace(backtest, stand_in_count=1).brief_for(REPOSITORY)
    assert [criterion.name for criterion in brief.criteria] == [CRITERION.name]


def test_the_judge_without_learning_names_one_question():
    """
    It is what the learning is measured against, so it holds nothing of the owner's.
    """
    brief = brief_without_learning()

    assert [criterion.examples for criterion in brief.criteria] == [()]
    assert brief.decision_kinds == ()
