"""
Tests for basstler.recommender.private_inputs: reading the owner's private folder, and
refusing a file that is broken.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pydantic
import pytest

from basstler.github.repository import IssueReference, Repository
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.plan.work_classification import WorkKind
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.commitments import Commitments, Verdict, Verdicts
from basstler.recommender.effort_estimate import (
    EffortBasis,
    EffortEstimates,
    WorkEffort,
)
from basstler.recommender.exceptions import (
    HoldsNothing,
    MalformedWorkReference,
    OwnerNotAddressed,
    PolicyViolation,
    PreferenceMatchesNothing,
    PrivateFolderMissing,
    RepeatedName,
    WorkComparedWithItself,
)
from basstler.recommender.goals import Goals
from basstler.recommender.held_work import HeldWorks
from basstler.recommender.observations import Observations, ObservedWork
from basstler.recommender.phd_problem import PhdProblem
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    DescribedIssues,
    EvidenceBasis,
    JudgedText,
    Preferences,
    PrivateInputs,
    Problems,
    WorkComparisons,
    WorkLog,
)
from basstler.recommender.work_task import IssueTask
from basstler.recommender.short_texts import ShortTexts
from basstler.recommender.snoozed_work import SnoozedWorks
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset

from .ranked_work_builders import RecordedIssues, daily_list_policy

INPUT_KINDS = (
    Problems,
    BenefitJudgements,
    Corrections,
    Preferences,
    WorkLog,
    WorkComparisons,
    DescribedIssues,
    Observations,
    Goals,
    HeldWorks,
    Commitments,
    Verdicts,
    PhdProblem,
    ShortTexts,
)
"""
Every kind of private input.
"""

REPOSITORY = Repository(owner="owner", name="repo")
"""
The repository the dataset's work is in.
"""

CAPITALISED_REPOSITORY = Repository(owner="Owner", name="Repo")
"""
The same repository, as GitHub may write it.
"""

# %% reading


@pytest.mark.parametrize("input_kind", INPUT_KINDS)
def test_a_missing_file_means_nothing_known(
    input_kind: type[PrivateInputs], tmp_path: Path
):
    """
    An empty folder reads as inputs holding nothing.
    """
    assert input_kind.read_from(folder=tmp_path) == input_kind()


@pytest.mark.parametrize("input_kind", INPUT_KINDS)
def test_a_file_reads_back_from_what_it_is_written_as(input_kind: type[PrivateInputs]):
    """
    Each of the dataset's files holds something, which its JSON form keeps.
    """
    read = input_kind.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value)

    assert read != input_kind()
    assert input_kind.from_json(data=read.to_json()) == read


def test_work_is_named_by_its_plan_item_or_its_issue():
    """
    ``owner/repo:thesis/evaluation-chapter`` and ``owner/repo#4``.
    """
    corrections = Corrections.read_from(
        folder=DailyListDataset.PRIVATE_FOLDER.value
    ).corrections

    assert (corrections[0].work, corrections[-1].work) == (
        ItemReference(
            notes_repository=REPOSITORY,
            plan_id="thesis",
            item_identifier="evaluation-chapter",
        ),
        IssueReference(repository=REPOSITORY, number=4),
    )


# %% refusing


def test_a_folder_that_is_not_there_is_refused(tmp_path: Path):
    """
    A mistyped path would otherwise read as knowing nothing.
    """
    folder = tmp_path / "mistyped"

    with pytest.raises(PrivateFolderMissing) as refused:
        OwnerKnowledge.read_from(folder=folder)

    assert refused.value.folder == folder


@pytest.mark.parametrize(
    ("input_kind", "place", "error_type"),
    [
        (Problems, ("problems", 0, "occurences"), "unexpected_keyword_argument"),
        (BenefitJudgements, (), "json_invalid"),
        (WorkLog, ("work_done", 0, "points"), "greater_than_equal"),
    ],
)
def test_a_broken_file_is_refused_by_its_name_and_the_place_it_breaks(
    input_kind: type[PrivateInputs], place: tuple[str | int, ...], error_type: str
):
    """
    A misspelt key, text that is not JSON and negative points.
    """
    with pytest.raises(pydantic.ValidationError) as refused:
        input_kind.read_from(folder=DailyListDataset.BROKEN_PRIVATE_FOLDER.value)

    [error] = refused.value.errors()
    assert (refused.value.title, error["loc"], error["type"]) == (
        input_kind.file_name,
        place,
        error_type,
    )


@pytest.mark.parametrize(
    ("input_kind", "violation"),
    [
        (Preferences, PreferenceMatchesNothing),
        (Corrections, RepeatedName),
        (WorkComparisons, MalformedWorkReference),
        (HeldWorks, HoldsNothing),
    ],
)
def test_an_input_breaking_a_rule_is_refused_for_that_rule(
    input_kind: type[PrivateInputs], violation: type[PolicyViolation]
):
    """
    A preference about nothing, one issue corrected twice in two spellings, an item
    named without its repository, and an answer owed that holds nothing.
    """
    with pytest.raises(pydantic.ValidationError) as refused:
        input_kind.read_from(folder=DailyListDataset.BROKEN_PRIVATE_FOLDER.value)

    assert [type(error["ctx"]["error"]) for error in refused.value.errors()] == [
        violation
    ]


@pytest.mark.parametrize("text", ["It saves the owner a day.", "The owner's figures."])
@pytest.mark.parametrize("field_name", ["reason", "counter_argument"])
def test_a_text_for_the_page_calls_its_reader_you(field_name: str, text: str):
    """
    The owner reads why their work is worth doing, so no text speaks about them.
    """
    judgement = {
        "work": "owner/repo#4",
        "beneficiary": Beneficiary.PHD.value,
        "size": BenefitSize.LITTLE.value,
        "basis": EvidenceBasis.OPINION.value,
        "reason": "It saves you a day.",
        "counter_argument": "Your figures are drawn already.",
    }

    assert BenefitJudgements.from_json(data={"judgements": [judgement]}).judgements
    with pytest.raises(pydantic.ValidationError) as refused:
        BenefitJudgements.from_json(
            data={"judgements": [{**judgement, field_name: text}]}
        )

    assert [
        (error["loc"][-1], error["ctx"]["error"]) for error in refused.value.errors()
    ] == [(field_name, OwnerNotAddressed(text=text))]


def test_a_number_is_no_day():
    """
    Though it could be read as seconds since 1970.
    """
    correction = {"work": "owner/repo#4", "deadline": 86400}

    with pytest.raises(pydantic.ValidationError) as refused:
        Corrections.from_json(data={"corrections": [correction]})

    assert [error["loc"] for error in refused.value.errors()] == [
        ("corrections", 0, "deadline")
    ]


def test_work_compared_with_itself_is_refused():
    """
    In whichever letter case.
    """
    comparison = {"preferred": "owner/repo:plan/item", "other": "Owner/repo:plan/Item"}

    with pytest.raises(pydantic.ValidationError) as refused:
        WorkComparisons.from_json(data={"comparisons": [comparison]})

    assert [type(error["ctx"]["error"]) for error in refused.value.errors()] == [
        WorkComparedWithItself
    ]


@pytest.mark.parametrize(
    ("described_in", "ranked_in"),
    [(CAPITALISED_REPOSITORY, REPOSITORY), (REPOSITORY, CAPITALISED_REPOSITORY)],
    ids=("described in capitals", "ranked in capitals"),
)
def test_an_issue_is_described_whichever_letter_case_its_address_is_in(
    described_in: Repository, ranked_in: Repository
):
    """
    #4 is labelled as a bug, which only its description says.
    """
    folder = DailyListDataset.PRIVATE_FOLDER.value
    [bug, *_] = DescribedIssues.read_from(folder=folder).issues
    described = replace(bug, url=described_in.issue_url(number=bug.number))
    [task] = OwnerKnowledge(issues=DescribedIssues(issues=(described,))).assess(
        tasks=[
            IssueTask(
                repository=ranked_in,
                issue=replace(RecordedIssues.read().unassigned, number=bug.number),
            )
        ],
        policy=daily_list_policy(),
        day=date(2030, 1, 21),
    )

    assert task.known_kind is WorkKind.BUG


def test_a_file_of_no_known_name_is_kept_to_be_named(tmp_path: Path):
    """
    A misnamed file would otherwise read as knowing nothing; a hidden file and a folder
    are the owner's own.
    """
    (tmp_path / "benefit.json").touch()
    (tmp_path / BenefitJudgements.file_name).write_bytes(b"{}")
    (tmp_path / ".hidden").touch()
    (tmp_path / "notes").mkdir()

    knowledge = OwnerKnowledge.read_from(folder=tmp_path)

    assert knowledge.unknown_file_names == ("benefit.json",)


def test_an_estimate_of_effort_changes_no_known_size(tmp_path: Path):
    """
    No estimate was better than the size a plan gives.
    """
    task = IssueTask(repository=REPOSITORY, issue=RecordedIssues.read().unassigned)
    estimate = WorkEffort(
        work=task.work_reference,
        points_low=8,
        points=8,
        points_high=8,
        basis=EffortBasis.SIMILAR_WORK,
        similar_count=30,
    )
    EffortEstimates(works=(estimate,)).write_to(folder=tmp_path)
    knowledge = replace(
        OwnerKnowledge.read_from(folder=tmp_path),
        corrections=Corrections(
            corrections=(Correction(work=task.work_reference, size_bucket_name="S"),)
        ),
    )

    [assessed] = knowledge.assess(
        tasks=[task], policy=daily_list_policy(), day=date(2030, 1, 21)
    )

    assert assessed.ledger_points == daily_list_policy().size_buckets[0].points


# %% what an input says


@pytest.mark.parametrize(
    ("basis", "judged_from", "may_know_outcome"),
    [
        (EvidenceBasis.MEASURED, None, True),
        (EvidenceBasis.REPEATED, None, False),
        (EvidenceBasis.MEASURED, JudgedText.BEFORE_START, False),
        (EvidenceBasis.OPINION, JudgedText.AFTER_START, True),
    ],
)
def test_a_judgement_may_know_how_the_work_went_unless_it_says_otherwise(
    basis: EvidenceBasis, judged_from: JudgedText | None, may_know_outcome: bool
):
    """
    What a judgement is said to be made from decides, else whether it was measured.
    """
    judgement, *_ = BenefitJudgements.read_from(
        folder=DailyListDataset.PRIVATE_FOLDER.value
    ).judgements

    assert (
        replace(judgement, basis=basis, judged_from=judged_from).may_know_outcome
        is may_know_outcome
    )


@pytest.mark.parametrize(
    ("day", "in_effect"),
    [
        (date(2030, 1, 6), ("more", "less")),
        (date(2030, 1, 7), ("more",)),
        (date(2030, 4, 1), ()),
    ],
)
def test_a_preference_has_no_effect_after_its_last_day(
    day: date, in_effect: tuple[str, ...]
):
    """
    One preference ends on 6 January, the other on 31 March.
    """
    preferences = Preferences.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value)

    assert (
        tuple(preference.direction for preference in preferences.in_effect_on(day=day))
        == in_effect
    )


@pytest.mark.parametrize(
    ("work", "focus_area_name", "matching_direction"),
    [
        ("evaluation-chapter", "thesis", "more"),
        ("faster-build", "tooling", "less"),
        ("faster-build", "thesis", "more"),
        ("course-page", None, None),
    ],
)
def test_a_preference_matches_the_plans_and_areas_it_names(
    work: str, focus_area_name: str | None, matching_direction: str | None
):
    """
    The dataset wants more of the thesis area and less of the toolbox plan.
    """
    more, less = Preferences.read_from(
        folder=DailyListDataset.PRIVATE_FOLDER.value
    ).preferences
    assert less.plans == (
        PlanReference(notes_repository=REPOSITORY, plan_id="toolbox"),
    )
    plan_id = "toolbox" if work == "faster-build" else "thesis"
    reference = ItemReference(
        notes_repository=REPOSITORY, plan_id=plan_id, item_identifier=work
    )

    assert next(
        (
            preference.direction
            for preference in (more, less)
            if preference.matches(work=reference, focus_area_name=focus_area_name)
        ),
        None,
    ) == (matching_direction)


@pytest.mark.parametrize(
    ("number", "is_bug", "tracks_plan"),
    [(4, True, False), (6, False, True), (7, False, False)],
)
def test_an_issue_is_a_bug_or_a_plans_mailbox_only_when_marked_so(
    number: int, is_bug: bool, tracks_plan: bool
):
    """
    #4 is labelled as a bug, #6 opens with the tracking marker and #7 has neither.
    """
    issues = DescribedIssues.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value)
    issue = issues.by_url[REPOSITORY.issue_url(number=number)]

    assert (issue.is_bug, issue.tracks_plan) == (is_bug, tracks_plan)


def test_what_was_said_of_renamed_work_is_read_under_its_name_of_today(
    tmp_path: Path,
):
    """
    A verdict given under today's name stays the one that counts.
    """
    earlier, today = (
        [
            ItemReference(
                notes_repository=Repository(owner="someone", name="notes"),
                plan_id=plan_id,
                item_identifier=item_identifier,
            )
            for item_identifier in ("paint-door", "mow-lawn")
        ]
        for plan_id in ("house", "home")
    )
    verdicts = tuple(
        Verdict(work=work, text=sentence, given_at=datetime(2030, 1, 7, tzinfo=UTC))
        for work, sentence in (
            (earlier[0], "It dries slowly."),
            (earlier[1], "Too early."),
            (today[1], "Done well."),
        )
    )
    Verdicts(works=verdicts).write_to(folder=tmp_path)
    Observations(
        works=tuple(
            ObservedWork(work=now, earlier_names=(before,))
            for before, now in zip(earlier, today, strict=True)
        )
    ).write_to(folder=tmp_path)

    knowledge = OwnerKnowledge.read_from(folder=tmp_path)

    assert [(verdict.work, verdict.text) for verdict in knowledge.verdicts.works] == [
        (today[0], "It dries slowly."),
        (today[1], "Done well."),
    ]


# %% a broken file


@pytest.mark.parametrize("text", ["{", "[]", '{"time_zone": 3}'])
def test_a_broken_file_can_be_read_as_nothing(tmp_path: Path, text: str):
    """
    Where what is broken is named elsewhere; a whole or a missing one reads as ever.
    """
    file = tmp_path / SnoozedWorks.file_name
    missing = SnoozedWorks.read_if_valid(folder=tmp_path)
    whole = SnoozedWorks.read_if_valid(folder=DailyListDataset.PRIVATE_FOLDER.value)

    TextFile(path=file).write(text=text)

    assert SnoozedWorks.read_if_valid(folder=tmp_path) is None
    assert missing == SnoozedWorks()
    assert whole == SnoozedWorks.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value)
