"""
Tests for review_judge/comparison.py: what was caught, missed and raised without need,
and the counts of the report.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from basstler.review_judge.comparison import (
    Closeness,
    CommentMatch,
    Comparison,
    ComparisonDraft,
    DecisionMatch,
    RepositoryReport,
    ReviewComparer,
)
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.judging import (
    Judgement,
    PlaceInChange,
    RaisedPoint,
    SensitiveArea,
)
from basstler.review_judge.owner_comments import ChangeSize, OwnerCommentReader

from .samples import OWNER, REPOSITORY, pull_request, record, thread
from .scripted_model import ScriptedModel

REVIEW = OwnerCommentReader(OWNER).review_in(
    record(
        thread(10, (OWNER, "timedelta?")),
        thread(20, (OWNER, "On the statement of step 2:\n> Is it public?\n\nyes")),
        thread(30, (OWNER, "is this slow?")),
    )
)
"""
What the owner wrote: two points of the owner's own and one the review page worded.
"""


def judgement(*areas: SensitiveArea, number: int = 7) -> Judgement:
    """
    :param areas: The sensitive areas the change touches.
    :param number: The pull request's number.
    :return: A judgement raising four points.
    """
    return Judgement(
        pull_request=pull_request(number),
        title="Add a pipe",
        commit_hash="0" * 40,
        judged_at=datetime(2026, 9, 1, tzinfo=UTC),
        judged_by=("a-criterion",),
        sensitive_areas=areas,
        points=tuple(
            RaisedPoint(
                entry="a-criterion",
                places=(PlaceInChange(path="pipe.py", code=f"line {position}"),),
                text=f"text {position}",
                reason="a reason",
                chance_in_ten=5,
            )
            for position in range(4)
        ),
        held_back=(),
        candidate_count=9,
    )


def comment_match(
    number: int, closeness: Closeness, prediction_number: int | None = None
) -> CommentMatch:
    """
    :param number: The comment's number.
    :param closeness: How near a prediction came.
    :param prediction_number: That prediction.
    :return: The match.
    """
    return CommentMatch(
        closeness=closeness,
        prediction_number=prediction_number,
        reason="a reason",
        comment_number=number,
    )


MATCHES = ComparisonDraft(
    comments=(
        comment_match(3, Closeness.NONE),
        comment_match(1, Closeness.SAME_POINT, 2),
        comment_match(2, Closeness.SAME_CONCERN_ELSEWHERE, 2),
    ),
    decisions=(
        DecisionMatch(
            closeness=Closeness.SAME_POINT,
            prediction_number=4,
            reason="a reason",
            decision="It is called a pipe",
        ),
    ),
)
"""
One comment caught, one near and one missed, and the decision caught.
"""


def compared(judged: Judgement, matches: ComparisonDraft = MATCHES) -> Comparison:
    """
    :param judged: What was predicted.
    :param matches: The matches the model finds.
    :return: The comparison with :data:`REVIEW`.
    """
    return ReviewComparer(ScriptedModel([matches])).compare(judged, REVIEW)


# %% one pull request


def test_each_comment_keeps_what_became_of_it():
    """
    The outcomes stand in the owner's order, whatever order the model answers in.
    """
    comparison = compared(judgement())

    assert [
        (outcome.comment, outcome.is_caught, outcome.is_prompted)
        for outcome in comparison.comments
    ] == [
        (REVIEW.comments[0].link, True, False),
        (REVIEW.comments[1].link, False, True),
        (REVIEW.comments[2].link, False, False),
    ]


def test_the_points_the_owner_shares_are_told_from_those_near_the_owners():
    """
    Point 2 was raised by the owner too and is near another comment; 4 was decided.
    """
    comparison = compared(judgement())

    assert comparison.raised == 4
    assert comparison.points_matched(Closeness.SAME_POINT) == {2, 4}
    assert comparison.points_matched(Closeness.SAME_CONCERN_ELSEWHERE) == {2}


@pytest.mark.parametrize(
    "matches",
    [
        (comment_match(1, Closeness.NONE), comment_match(2, Closeness.NONE)),
        tuple(comment_match(number, Closeness.NONE) for number in (1, 2, 2)),
        tuple(comment_match(number, Closeness.SAME_POINT, 9) for number in (1, 2, 3)),
    ],
    ids=["a comment skipped", "a comment named twice", "a prediction never made"],
)
def test_an_incomplete_comparison_is_refused(matches):
    """
    A comment the model skipped would read as neither caught nor missed.
    """
    with pytest.raises(UnknownAnswerReferenceError):
        compared(judgement(), ComparisonDraft(comments=matches, decisions=()))


def test_a_comparison_reads_back_as_written():
    """
    The report can be made again from what the store keeps.
    """
    comparison = compared(judgement(SensitiveArea.HOOKS))

    assert Comparison.from_json(comparison.to_json(), pull_request()) == comparison


# %% the report


def test_the_report_counts_per_repository_and_kind_of_change():
    """
    A pull request touching two sensitive areas is counted under each, once in all.
    """
    hooks_and_defaults = compared(
        judgement(SensitiveArea.HOOKS, SensitiveArea.DEFAULTS)
    )
    ordinary = compared(judgement(number=8))

    [report] = RepositoryReport.from_comparisons([hooks_and_defaults, ordinary])

    assert report.repository == REPOSITORY
    assert {area: tally.comparisons for area, tally in report.by_area.items()} == {
        SensitiveArea.HOOKS: (hooks_and_defaults,),
        SensitiveArea.DEFAULTS: (hooks_and_defaults,),
        None: (ordinary,),
    }
    assert {
        closeness: report.total.comments(closeness) for closeness in Closeness
    } == dict.fromkeys(Closeness, 2)
    assert report.total.comments(Closeness.SAME_POINT, is_prompted=True) == 0
    assert (
        report.total.raised,
        report.total.raised_as_the_owner_did,
        report.total.raised_alone,
    ) == (8, 4, 4)
    assert report.total.decisions(Closeness.SAME_POINT) == 2


def test_the_report_tells_big_pull_requests_from_small_ones():
    """
    A judge may read a big change worse than a small one.
    """
    comparison = compared(judgement())
    [report] = RepositoryReport.from_comparisons([comparison])
    assert {size: tally.comparisons for size, tally in report.by_size.items()} == {
        ChangeSize.BIG: (),
        ChangeSize.SMALL: (comparison,),
    }


def test_the_report_links_each_comment():
    """
    The owner can open every comment the report counts.
    """
    [report] = RepositoryReport.from_comparisons([compared(judgement())])

    for comment in REVIEW.comments:
        assert comment.link.web_url in report.markdown
