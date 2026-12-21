"""
Tests for review_judge/judging.py: what the judge is told, and that each prediction
names an entry of it.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from basstler.git.commit import GitCommit
from basstler.github.repository import Repository
from basstler.review_judge.change import ChangeReader, PullRequestChange
from basstler.review_judge.exceptions import (
    NothingLearnedError,
    UnknownAnswerReferenceError,
)
from basstler.review_judge.judging import (
    Judge,
    JudgeBrief,
    JudgementDraft,
    Likelihood,
    PredictedComment,
    PredictedDecision,
    SelectionDraft,
    SensitiveArea,
)
from basstler.review_judge.owner_comments import OwnerCommentReader
from basstler.review_judge.proposals import (
    CatalogueReach,
    ConfirmationStatus,
    ReviewingHabits,
)
from basstler.review_judge.store import JudgeStore

from basstler_testing.github.recorded_client import RecordedGitHubClient

from .samples import (
    OWNER,
    REPOSITORY,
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


def test_the_brief_holds_the_proposals_marked_unconfirmed_with_the_owners_words(store):
    """
    The judge decides nothing yet, so it may judge by opinions, told apart as such.
    """
    brief = JudgeBrief.from_store(store, REPOSITORY, COMMENTS)

    [criterion] = brief.criteria
    assert (criterion.name, criterion.is_confirmed) == ("units-are-typed", False)
    assert criterion.examples == (COMMENTS[0].text,)
    assert [kind.name for kind in brief.decision_kinds] == ["a-name"]


def test_the_brief_says_how_the_owner_reviews(store):
    """
    Where the owner comments and how is told beside what about.
    """
    store.of_repository(REPOSITORY).replace_habits(
        ReviewingHabits(("Marks every place.",), ConfirmationStatus.UNCONFIRMED)
    )

    assert JudgeBrief.from_store(store, REPOSITORY, COMMENTS).habits == (
        "Marks every place.",
    )


def test_a_general_criterion_never_quotes_the_repository_it_was_learned_in(store):
    """
    The owner confirmed its wording for every repository, not the comments behind it.
    """
    store.confirm(REPOSITORY, "units-are-typed", CatalogueReach.GENERAL, NOW)

    brief = JudgeBrief.from_store(store, Repository("an-owner", "another"), [])

    [criterion] = brief.criteria
    assert criterion.is_confirmed
    assert (criterion.examples, criterion.evidence_count) == ((), 0)


def test_judging_without_any_criterion_is_refused(tmp_path):
    """
    An empty store never reads as a pull request with nothing to say of.
    """
    with pytest.raises(NothingLearnedError):
        JudgeBrief.from_store(JudgeStore(tmp_path / "empty"), REPOSITORY, [])


# %% the judgement

PICKS_ALL = SelectionDraft(comment_numbers=(1,), decision_numbers=(1,))
"""
Picks the one comment and the one decision of :func:`draft`.
"""


def draft(criterion: str, decision_kind: str) -> JudgementDraft:
    """
    :param criterion: The criterion of its one comment.
    :param decision_kind: The kind of its one decision.
    :return: What a model answers.
    """
    return JudgementDraft(
        comments=(
            PredictedComment(
                criterion=criterion,
                path="pipe.py",
                code="size: int",
                text="Which unit?",
                likelihood=Likelihood.LIKELY,
            ),
        ),
        decisions=(
            PredictedDecision(
                decision_kind=decision_kind, point="The name", options=("a", "b")
            ),
        ),
        sensitive_areas=(SensitiveArea.DEFAULTS,),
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


def test_a_judgement_is_made_on_the_change_and_the_files_of_its_commit(
    store, change, scratch_repository
):
    """
    The judgement keeps what was predicted, of what and when.
    """
    answer = draft("units-are-typed", "a-name")
    model = ScriptedModel([answer, PICKS_ALL])
    brief = JudgeBrief.from_store(store, REPOSITORY, COMMENTS)
    changes = ChangeReader(scratch_repository.git, RecordedGitHubClient())

    judgement = Judge(model, changes, brief).judge(change, NOW)

    assert (judgement.comments, judgement.decisions, judgement.sensitive_areas) == (
        answer.comments,
        answer.decisions,
        answer.sensitive_areas,
    )
    assert judgement.commit_hash == change.commit.object_hash
    assert model.files_read == [{"pipe.py"}]
    question, _ = model.questions
    assert "+size: int" in question.material
    assert criterion_proposal("units-are-typed").question in question.instructions


@pytest.mark.parametrize(
    "answer", [draft("invented", "a-name"), draft("units-are-typed", "invented")]
)
def test_a_prediction_naming_nothing_the_judge_was_told_is_refused(
    store, change, scratch_repository, answer
):
    """
    Every prediction names the criterion or the kind of decision it rests on.
    """
    judge = Judge(
        ScriptedModel([answer, PICKS_ALL]),
        ChangeReader(scratch_repository.git, RecordedGitHubClient()),
        JudgeBrief.from_store(store, REPOSITORY, COMMENTS),
    )

    with pytest.raises(UnknownAnswerReferenceError):
        judge.judge(change, NOW)


def test_a_long_change_is_judged_in_parts_and_told_as_one(
    store, change, scratch_repository
):
    """
    Each part is read on its own, and an area touched twice is named once.
    """
    answer = draft("units-are-typed", "a-name")
    model = ScriptedModel([answer, PICKS_ALL])
    judge = Judge(
        model,
        ChangeReader(scratch_repository.git, RecordedGitHubClient()),
        JudgeBrief.from_store(store, REPOSITORY, COMMENTS),
        part_character_limit=5,
    )

    judgement = judge.judge(replace(change, file_differences=("first", "second")), NOW)

    assert [question.answer_type for question in model.questions] == [
        JudgementDraft,
        JudgementDraft,
        SelectionDraft,
    ]
    assert judgement.comments == answer.comments * 2
    assert judgement.sensitive_areas == answer.sensitive_areas


def test_the_picks_come_first_and_the_rest_is_kept(store, change, scratch_repository):
    """
    The owner reads the picks; a comparison also counts what was raised and not picked.
    """
    answer = draft("units-are-typed", "a-name")
    first, second = (replace(answer.comments[0], text=text) for text in "ab")
    model = ScriptedModel(
        [
            replace(answer, comments=(first, second)),
            SelectionDraft(comment_numbers=(2,), decision_numbers=()),
        ]
    )

    judgement = Judge(
        model,
        ChangeReader(scratch_repository.git, RecordedGitHubClient()),
        JudgeBrief.from_store(store, REPOSITORY, COMMENTS),
    ).judge(change, NOW)

    assert judgement.comments == (second, first)
    assert judgement.prediction_numbers == {1, 2, 3}
    assert judgement.picked_numbers == {1}


@pytest.mark.parametrize(
    "picks",
    [
        SelectionDraft(comment_numbers=(2,), decision_numbers=()),
        SelectionDraft(comment_numbers=(), decision_numbers=(0,)),
    ],
)
def test_picking_what_was_never_predicted_is_refused(
    store, change, scratch_repository, picks
):
    """
    The short list only holds predictions the change was read for.
    """
    judge = Judge(
        ScriptedModel([draft("units-are-typed", "a-name"), picks]),
        ChangeReader(scratch_repository.git, RecordedGitHubClient()),
        JudgeBrief.from_store(store, REPOSITORY, COMMENTS),
    )

    with pytest.raises(UnknownAnswerReferenceError):
        judge.judge(change, NOW)


def test_the_report_shows_each_prediction_with_its_criterion(
    store, change, scratch_repository
):
    """
    The owner reads which criterion or kind each prediction rests on.
    """
    judgement = Judge(
        ScriptedModel([draft("units-are-typed", "a-name"), PICKS_ALL]),
        ChangeReader(scratch_repository.git, RecordedGitHubClient()),
        JudgeBrief.from_store(store, REPOSITORY, COMMENTS),
    ).judge(change, NOW)

    for shown in ("units-are-typed", "Which unit?", "a-name", "The name"):
        assert shown in judgement.report
