"""
Tests for review_judge/judging.py: what the judge is told, and that each prediction
names an entry of it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from basstler.git.commit import GitCommit
from basstler.github.repository import Repository
from basstler.review_judge.change import ChangeReader, PullRequestChange
from basstler.review_judge.concerns import ConcernReach
from basstler.review_judge.exceptions import (
    NothingLearnedError,
    UnknownAnswerReferenceError,
    UnknownProposalError,
)
from basstler.review_judge.judging import (
    Judge,
    JudgeBrief,
    JudgementDraft,
    Likelihood,
    PredictedComment,
    PlaceInChange,
    PointsDraft,
    RaisedPoint,
    SensitiveArea,
)
from basstler.review_judge.owner_comments import OwnerCommentReader
from basstler.review_judge.proposals import (
    CatalogueReach,
    ConfirmationStatus,
    ReviewingHabits,
)
from basstler.review_judge.standing import CriterionStanding
from basstler.review_judge.store import JudgeStore

from basstler_testing.github.recorded_client import RecordedGitHubClient

from .samples import (
    OWNER,
    REPOSITORY,
    concern,
    criterion_proposal,
    decision_kind_proposal,
    pull_request,
    record,
    thread,
)
from .scripted_model import ScriptedModel

NOW = datetime(2026, 9, 1, tzinfo=UTC)
"""
When the judge judges.
"""

COMMENTS = OwnerCommentReader(OWNER).comments_of(
    record(thread(10, (OWNER, "timedelta?")))
)
"""
The comment the sample proposals cite.
"""


@pytest.fixture
def store(tmp_path) -> JudgeStore:
    """
    :return: A store with one criterion and one decision kind proposed.
    """
    store = JudgeStore(tmp_path / "store")
    store.of_repository(REPOSITORY).replace_proposals(
        [criterion_proposal("units-are-typed")], [decision_kind_proposal("a-name")]
    )
    return store


# %% the brief


def test_the_brief_holds_only_what_the_owner_confirmed(store):
    """
    A model's proposal is no criterion until the owner says so.
    """
    store.confirm(REPOSITORY, "units-are-typed", CatalogueReach.REPOSITORY, NOW)

    brief = JudgeBrief.from_store(store, REPOSITORY, COMMENTS)

    [criterion] = brief.criteria
    assert (criterion.name, criterion.is_confirmed) == ("units-are-typed", True)
    assert criterion.examples == (COMMENTS[0].text,)
    assert brief.decision_kinds == ()


def test_a_proposal_is_judged_by_only_when_it_is_named(store):
    """
    A test can judge by proposals as if they were confirmed, marked as what they are.
    """
    brief = JudgeBrief.from_store(
        store, REPOSITORY, COMMENTS, ["units-are-typed", "a-name"]
    )

    [criterion] = brief.criteria
    assert (criterion.name, criterion.is_confirmed) == ("units-are-typed", False)
    assert [kind.name for kind in brief.decision_kinds] == ["a-name"]


def test_naming_an_unknown_proposal_is_refused(store):
    """
    A misspelled name never quietly judges by less.
    """
    with pytest.raises(UnknownProposalError):
        JudgeBrief.from_store(store, REPOSITORY, COMMENTS, ["unknown"])


def test_the_brief_says_how_the_owner_reviews(store):
    """
    Where the owner comments and how is told beside what about.
    """
    store.general.replace_habits(
        ReviewingHabits(("Marks every place.",), ConfirmationStatus.UNCONFIRMED)
    )

    brief = JudgeBrief.from_store(store, REPOSITORY, COMMENTS, ["units-are-typed"])

    assert brief.habits == ("Marks every place.",)


def test_a_general_criterion_quotes_only_the_comments_it_is_given(store):
    """
    The owner's words in a private repository can be kept from another one's judge.
    """
    store.confirm(REPOSITORY, "units-are-typed", CatalogueReach.GENERAL, NOW)

    brief = JudgeBrief.from_store(store, Repository("an-owner", "another"), [])

    [criterion] = brief.criteria
    assert criterion.is_confirmed
    assert (criterion.examples, criterion.evidence_count) == ((), 0)


def test_judging_without_a_confirmed_criterion_is_refused(store):
    """
    A store holding only proposals never reads as a pull request with nothing to raise.
    """
    with pytest.raises(NothingLearnedError):
        JudgeBrief.from_store(store, REPOSITORY, COMMENTS)


def test_the_brief_counts_every_comment_that_raises_a_criterion(store):
    """
    A criterion keeps the comments it was confirmed with; newer ones count as well, and
    the strongest is quoted first.
    """
    store.confirm(REPOSITORY, "units-are-typed", CatalogueReach.GENERAL, NOW)
    review = OwnerCommentReader(OWNER).review_in(
        record(
            thread(10, (OWNER, "timedelta?")),
            thread(20, (OWNER, "should the module have units at all?")),
        )
    )
    weak, strong = review.comments
    store.standings.write(
        [
            CriterionStanding.count(
                "units-are-typed",
                [concern(weak.link), concern(strong.link, reach=ConcernReach.ONE_UNIT)],
                {comment.link: review for comment in review.comments},
            )
        ]
    )
    [criterion] = JudgeBrief.from_store(store, REPOSITORY, review.comments).criteria
    assert (criterion.evidence_count, criterion.examples) == (
        2,
        (strong.text, weak.text),
    )
    assert criterion.pull_request_count == 1


# %% the judgement


def candidate(entry: str = "units-are-typed") -> PredictedComment:
    """
    :param entry: The criterion it falls under.
    :return: A comment the owner might write.
    """
    return PredictedComment(
        criterion=entry,
        path="pipe.py",
        code="size: int",
        text="Which unit?",
        likelihood=Likelihood.LIKELY,
    )


def draft(*comments: PredictedComment) -> JudgementDraft:
    """
    :param comments: The comments the owner might write.
    :return: What a model answers for one part of a change.
    """
    return JudgementDraft(
        comments=comments, decisions=(), sensitive_areas=(SensitiveArea.DEFAULTS,)
    )


def point(
    entry: str = "units-are-typed", text: str = "Name the unit", chance_in_ten: int = 5
) -> RaisedPoint:
    """
    :param entry: The criterion it rests on.
    :param text: What to change.
    :param chance_in_ten: How likely the owner raises it.
    :return: A point raised on the one line of the sample change.
    """
    return RaisedPoint(
        entry=entry,
        places=(PlaceInChange(path="pipe.py", code="size: int"),),
        text=text,
        reason="Length in length.py already holds a unit",
        chance_in_ten=chance_in_ten,
    )


@pytest.fixture
def change(scratch_repository) -> PullRequestChange:
    """
    :return: A change whose commit the scratch repository holds.
    """
    scratch_repository.write("pipe.py", "size: int\n")
    scratch_repository.commit_everything("a pipe")
    return PullRequestChange(
        pull_request(),
        "Add a pipe",
        GitCommit(scratch_repository.git.commit_at("HEAD")),
        ("+size: int",),
    )


@pytest.fixture
def judge_answered_by(store, scratch_repository) -> Callable[..., Judge]:
    """
    :return: Builds a judge by the one proposed criterion, answered by a scripted model.
    """

    def build(model: ScriptedModel, **limits: int) -> Judge:
        """
        :param model: What answers the judge.
        :param limits: The judge's limits that differ from its defaults.
        :return: The judge.
        """
        return Judge(
            model,
            ChangeReader(scratch_repository.git, RecordedGitHubClient()),
            JudgeBrief.from_store(store, REPOSITORY, COMMENTS, ["units-are-typed"]),
            **limits,
        )

    return build


def test_a_judgement_is_made_on_the_change_and_the_files_of_its_commit(
    judge_answered_by, change
):
    """
    The design and the check of the points are read in the files of that commit.
    """
    model = ScriptedModel([draft(candidate()), PointsDraft((point(),))])

    judgement = judge_answered_by(model).judge(change, NOW)

    assert judgement.points == (point(),)
    assert judgement.judged_by == ("units-are-typed",)
    assert judgement.commit_hash == change.commit.object_hash
    assert model.files_read == [{"pipe.py"}] * 2
    *first_looks, check = model.questions
    assert any("+size: int" in look.material for look in first_looks)
    assert candidate().text in check.material


def test_nothing_to_raise_is_an_answer(judge_answered_by, change):
    """
    A pull request the criteria hold on is told apart from one never judged.
    """
    model = ScriptedModel([draft(candidate()), PointsDraft(())])

    judgement = judge_answered_by(model).judge(change, NOW)

    assert judgement.points == ()
    assert judgement.candidate_count == 2
    assert "Nothing to raise" in judgement.report


def test_a_change_without_a_candidate_is_not_checked(judge_answered_by, change):
    """
    There is nothing to look up, so nothing more is asked.
    """
    model = ScriptedModel([draft()])

    assert judge_answered_by(model).judge(change, NOW).points == ()
    assert [question.answer_type for question in model.questions] == [
        JudgementDraft
    ] * 2


def test_no_more_points_are_raised_than_allowed(judge_answered_by, change):
    """
    The surest come first, so the rest is what is left out.
    """
    points = tuple(point(text=text) for text in "abc")
    model = ScriptedModel([draft(candidate()), PointsDraft(points)])

    judgement = judge_answered_by(model, point_limit=2).judge(change, NOW)

    assert judgement.points == points[:2]
    assert judgement.held_back == points[2:]


def test_a_point_the_owner_would_hardly_raise_is_left_out(judge_answered_by, change):
    """
    True but unlikely points cost the owner's time; they are kept to learn from.
    """
    sure, unsure = point(chance_in_ten=6), point(text="b", chance_in_ten=5)
    model = ScriptedModel([draft(candidate()), PointsDraft((unsure, sure))])

    judgement = judge_answered_by(model, least_chance_in_ten=6).judge(change, NOW)

    assert judgement.points == (sure,)
    assert judgement.held_back == (unsure,)


@pytest.mark.parametrize(
    "answers",
    [
        [draft(candidate("invented")), PointsDraft(())],
        [draft(candidate()), PointsDraft((point("invented"),))],
    ],
    ids=["first look", "check"],
)
def test_a_point_resting_on_nothing_the_judge_was_told_is_refused(
    judge_answered_by, change, answers
):
    """
    Every point names the criterion it rests on.
    """
    with pytest.raises(UnknownAnswerReferenceError):
        judge_answered_by(ScriptedModel(answers)).judge(change, NOW)


def test_a_long_change_is_read_in_parts_and_checked_as_one(judge_answered_by, change):
    """
    Each part and the design are read on their own, and an area is named once.
    """
    model = ScriptedModel([draft(candidate()), PointsDraft((point(),))])

    judgement = judge_answered_by(model, part_character_limit=5).judge(
        replace(change, file_differences=("first", "second")), NOW
    )

    assert [question.answer_type for question in model.questions] == [
        *([JudgementDraft] * 3),
        PointsDraft,
    ]
    assert judgement.candidate_count == 3
    assert judgement.sensitive_areas == (SensitiveArea.DEFAULTS,)


def test_the_report_shows_each_point_with_its_line_and_its_reason(
    judge_answered_by, change
):
    """
    The owner reads what is wrong, where, and why it breaks which criterion.
    """
    model = ScriptedModel([draft(candidate()), PointsDraft((point(),))])

    report = judge_answered_by(model).judge(change, NOW).report

    raised = point()
    for shown in (raised.entry, raised.text, raised.reason, raised.places[0].code):
        assert shown in report
