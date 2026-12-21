"""
Tests for review_judge/backtest.py: what is tested on is never learned from.
"""

from __future__ import annotations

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
    ComparisonDraft,
)
from basstler.review_judge.judging import JudgementDraft
from basstler.review_judge.learning import CatalogueDraft, CriterionDraft
from basstler.review_judge.owner_comments import OwnerCommentReader
from basstler.review_judge.proposals import CatalogueReach
from basstler.review_judge.reviewed_pull_request import ReviewedPullRequestReader
from basstler.review_judge.store import JudgeStore
from basstler.upstream_reviews.readers import UpstreamRestRoute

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

SPLIT = FIRST_WRITTEN_AT + timedelta(days=1)
"""
The moment the reviews are split at.
"""

LATER = SPLIT + timedelta(days=1)
"""
When the held-out review was made.
"""

RECORDS = (
    record(thread(10, (OWNER, "older"), number=1), number=1),
    record(
        thread(20, (OWNER, "older, same pull request"), number=2),
        thread(30, (OWNER, "newer"), number=2, first_written_at=LATER),
        number=2,
    ),
    record(
        thread(40, (OWNER, "held out"), number=3, first_written_at=LATER),
        thread(
            50,
            (OWNER, "on the answer"),
            number=3,
            first_written_at=LATER + timedelta(days=1),
        ),
        number=3,
    ),
)
"""
One pull request reviewed before the split, one on both sides and one after it.
"""


@pytest.fixture
def reviews() -> HeldOutReviews:
    """
    :return: :data:`RECORDS`, split at :data:`SPLIT`.
    """
    return HeldOutReviews.split_at(SPLIT, RECORDS, OwnerCommentReader(OWNER))


def test_only_older_comments_are_learned_from(reviews):
    """
    A comment written after the split teaches nothing, on whichever pull request.
    """
    assert [comment.text for comment in reviews.learned_from] == [
        "older",
        "older, same pull request",
    ]


def test_only_pull_requests_first_reviewed_later_are_tested_on(reviews):
    """
    A pull request reviewed on both sides taught the judge something about itself.
    """
    assert {
        reviewed.number: [comment.text for comment in comments]
        for reviewed, comments in reviews.held_out.items()
    } == {3: ["held out", "on the answer"]}


def test_a_pull_request_first_reviewed_too_late_is_left_out_of_the_test():
    """
    An older window can be tried out without looking at the newest reviews.
    """
    reviews = HeldOutReviews.split_at(
        SPLIT, RECORDS, OwnerCommentReader(OWNER), until=LATER
    )

    assert reviews.held_out == {}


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
    reviewed = scratch_repository.git.commit_at("HEAD")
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
            UpstreamRestRoute(REPOSITORY).review_comments(3): [
                [
                    {
                        "html_url": f"{held_out.url}#discussion_r40",
                        "original_commit_id": reviewed,
                    },
                    {
                        "html_url": f"{held_out.url}#discussion_r50",
                        "original_commit_id": scratch_repository.git.commit_at("HEAD"),
                    },
                ]
            ],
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


@pytest.fixture
def model() -> ScriptedModel:
    """
    :return: A model learning one criterion, predicting nothing and matching nothing.
    """
    return ScriptedModel(
        [
            CatalogueDraft(
                criteria=(
                    CriterionDraft(
                        name="a-criterion",
                        proposed_reach=CatalogueReach.GENERAL,
                        comment_numbers=(1,),
                        question="Is it so?",
                        passes_when="it is",
                        applies_when="always",
                    ),
                ),
                decision_kinds=(),
                habits=(),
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
def backtest(reviews, github, model, scratch_repository, tmp_path) -> Backtest:
    """
    :return: A test on the held-out pull request.
    """
    return Backtest(
        REPOSITORY,
        reviews,
        model,
        ChangeReader(scratch_repository.git, github),
        ReviewedPullRequestReader(github, OWNER),
        JudgeStore(tmp_path / "store"),
    )


def test_a_held_out_pull_request_is_judged_as_the_owner_first_saw_it(backtest, model):
    """
    The files are those of the reviewed commit, and nothing the owner wrote on the pull
    request is in front of the judge. What the owner wrote on later commits is not
    tested on.
    """
    [comparison] = backtest.run(backtest.learn(), datetime.now(UTC))

    learning, judging, comparing = model.questions
    assert model.files_read == [{"base.py", "reviewed.py"}]
    assert "held out" not in learning.material + judging.instructions + judging.material
    assert "held out" in comparing.material
    assert "on the answer" not in comparing.material
    assert comparison.pull_request == pull_request(3)


def test_the_comparison_reads_only_the_owners_own_decisions(backtest, model):
    """
    Anyone can comment on a public pull request; only the owner decides.
    """
    backtest.run(backtest.learn(), datetime.now(UTC))

    assert "Keep the name." in model.questions[-1].material
    assert "Forged." not in model.questions[-1].material


def test_a_test_run_again_asks_nothing_twice(backtest, model):
    """
    What the store already holds is not paid for again.
    """
    first = backtest.run(backtest.learn(), datetime.now(UTC))
    asked = len(model.questions)

    assert backtest.run(backtest.learn(), datetime.now(UTC)) == first
    assert len(model.questions) == asked


def test_the_proposals_with_the_most_evidence_stand_in_for_confirmed_ones(
    backtest, model
):
    """
    The owner confirmed nothing at the time, so the test says what it judged by.
    """
    [learned, *others] = model.answers
    [rare] = learned.criteria
    often = replace(rare, name="raised-often", comment_numbers=(1, 2))
    model.answers = [replace(learned, criteria=(rare, often)), *others]

    brief = replace(backtest, stand_in_count=1).learn()

    assert [criterion.name for criterion in brief.criteria] == ["raised-often"]


def test_the_judge_without_learning_names_one_question():
    """
    It is what the learning is measured against, so it holds nothing of the owner's.
    """
    brief = brief_without_learning()

    assert [criterion.examples for criterion in brief.criteria] == [()]
    assert brief.decision_kinds == ()
