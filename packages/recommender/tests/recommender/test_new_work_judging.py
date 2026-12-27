"""
Tests for having a session judge the ready work nobody judged, and for what its
judgements count beside the owner's own.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from basstler.plan.dependencies import PlanReference
from basstler.plan.structure import Plan
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.claude_program import ClaudeProgram
from basstler.recommender.exceptions import UndeclaredFocusArea
from basstler.recommender.new_work_judging import NewWorkJudging, WorkTexts
from basstler.recommender.outside_work import (
    OutsideWork,
    OutsideWorks,
    OutsideWorkState,
)
from basstler.recommender.phd_problem import PhdProblem
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    DescribedIssue,
    DescribedIssues,
    EvidenceBasis,
    SetAsideReason,
    SettingAside,
)
from basstler.recommender.session_judgements import (
    NoAnswer,
    NoAnswerReason,
    SessionJudgement,
    SessionJudgements,
    SizeForBeneficiary,
)
from basstler.recommender.work_reference import (
    WorkOrPlanReference,
    WorkOrPlanReferenceText,
    WorkReferenceText,
)
from basstler.recommender.work_task import TaskKind

from basstler_testing.claude_stand_in import ClaudeStandIn
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.manifest_builders import (
    PLAN_UNDER_TEST_ID,
    manifest_item,
    minimal_plan,
)

from .ranked_work_builders import (
    REPOSITORY,
    benefit,
    daily_list_policy,
    item_reference,
    open_tasks,
)

MONDAY = date(2030, 1, 21)
"""
The day of the list.
"""

PLAN = PlanReference(plan_id=PLAN_UNDER_TEST_ID, notes_repository=REPOSITORY)
"""
The plan whose items are open.
"""

PLAN_JUDGED = benefit("oven", size=BenefitSize.LITTLE)
"""
A judgement of the oven alone.
"""


def name_of(work: str | WorkOrPlanReference) -> str:
    """
    :param work: An item of the plan by its identifier, or any other work.
    :return: The name a file gives it.
    """
    reference = item_reference(work) if isinstance(work, str) else work
    return WorkOrPlanReferenceText().write(owned=reference)


def said_of(
    work: str | WorkOrPlanReference,
    *,
    phd: BenefitSize = BenefitSize.SOME,
    **changed: Any,
) -> dict[str, Any]:
    """
    :param work: An item of the plan by its identifier, or any other work.
    :param phd: How much it helps the PhD; it helps nobody else.
    :param changed: What the session says otherwise.
    :return: What a session answers about it.
    """
    return {
        "work": name_of(work),
        "sizes": [
            {
                "beneficiary": beneficiary,
                "size": phd if beneficiary is Beneficiary.PHD else BenefitSize.NONE,
            }
            for beneficiary in Beneficiary
        ],
        "reason": "Your bread bakes evenly.",
        "counter_argument": "You bake once a month.",
        "focus_area_name": "thesis",
        **changed,
    }


def session_judgement(
    work: WorkOrPlanReference, *, focus_area_name: str | None = "thesis"
) -> SessionJudgement:
    """
    :param work: What was judged.
    :param focus_area_name: The area the session gave it.
    :return: The judgement, that it helps the PhD somewhat.
    """
    return SessionJudgement(
        work=work,
        sizes=tuple(
            SizeForBeneficiary(
                beneficiary=beneficiary,
                size=(
                    BenefitSize.SOME
                    if beneficiary is Beneficiary.PHD
                    else BenefitSize.NONE
                ),
            )
            for beneficiary in Beneficiary
        ),
        reason="Your bread bakes evenly.",
        counter_argument="You bake once a month.",
        focus_area_name=focus_area_name,
        judged_on=MONDAY,
        judged_text="oven\n",
    )


@dataclass(frozen=True, kw_only=True)
class Bakery:
    """
    A baker's one plan and what they know of it.
    """

    notes_by_item: dict[str, str] = field(
        default_factory=lambda: {"oven": "It heats on one side."}
    )
    """
    The notes of each item, by its identifier.
    """

    knowledge: OwnerKnowledge = OwnerKnowledge()
    """
    The baker's private inputs.
    """

    issues: DescribedIssues = DescribedIssues()
    """
    The descriptions of the open issues.
    """

    def judging(self, *, day: date = MONDAY, most_pieces: int = 25) -> NewWorkJudging:
        """
        :param day: The day of the list.
        :param most_pieces: How many pieces are asked about at once.
        :return: The round before that day's list is chosen.
        """
        items = [
            manifest_item(identifier, title=identifier, notes=notes, focus=None)
            for identifier, notes in self.notes_by_item.items()
        ]
        plan = Plan.from_mapping(
            data=minimal_plan(
                items=items, title="The bakery", description="Bread for the street"
            )
        )
        return NewWorkJudging(
            knowledge=self.knowledge,
            policy=daily_list_policy(),
            tasks=self.knowledge.own_tasks(ranked=open_tasks(*items), waiting=()),
            texts=WorkTexts(plans={PLAN: plan}, issues=self.issues),
            day=day,
            claude=ClaudeProgram.on_search_path(),
            most_pieces=most_pieces,
        )

    def after(self, *, judged: SessionJudgements) -> Bakery:
        """
        :param judged: What a round left.
        :return: The bakery as the next round finds it.
        """
        return replace(
            self, knowledge=replace(self.knowledge, session_judgements=judged)
        )


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ClaudeStandIn:
    """
    The program answering instead of ``claude``.
    """
    return ClaudeStandIn.put_on_path(parent=tmp_path, monkeypatch=monkeypatch)


# %% what is asked


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_new_work_is_asked_about_with_its_plan_and_its_notes(stand_in: ClaudeStandIn):
    """
    The plan comes first, as nobody judged it either.
    """
    problem = PhdProblem(statement="Bread burns.")

    Bakery(knowledge=OwnerKnowledge(phd_problem=problem)).judging().judged()

    question = stand_in.question
    assert question["pieces"] == [
        {
            "work": name_of(PLAN),
            "title": "The bakery",
            "plan_title": None,
            "notes": "Bread for the street",
        },
        {
            "work": name_of("oven"),
            "title": "oven",
            "plan_title": "The bakery",
            "notes": "It heats on one side.",
        },
    ]
    assert question["problem"]["statement"] == problem.statement
    assert question["focus_area_names"] == list(daily_list_policy().focus_area_names)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_an_issue_and_work_outside_the_ranking_are_asked_about_too(
    stand_in: ClaudeStandIn,
):
    """
    An issue with what it says.
    """
    issue_work = WorkReferenceText().read(value=f"{REPOSITORY.full_name}#7", read=None)
    soup = WorkReferenceText().read(value="example/kitchen:menu/new-soup", read=None)
    works = tuple(
        OutsideWork(
            work=work,
            title=title,
            focus_area_name="household",
            task_kind=TaskKind.BUILD,
            state=OutsideWorkState.IDEA,
        )
        for work, title in ((issue_work, "The door"), (soup, "A new soup"))
    )
    described = DescribedIssue.from_json(
        data={
            "number": 7,
            "title": "The door squeaks",
            "html_url": REPOSITORY.issue_url(number=7),
            "body": "Every morning.",
        }
    )

    Bakery(
        notes_by_item={},
        knowledge=OwnerKnowledge(outside_works=OutsideWorks(items=works)),
        issues=DescribedIssues(issues=(described,)),
    ).judging().judged()

    assert [
        (piece["work"], piece["title"], piece["notes"])
        for piece in stand_in.question["pieces"]
    ] == [
        (name_of(issue_work), "The door squeaks", "Every morning."),
        (name_of(soup), "A new soup", ""),
    ]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_the_nearest_deadline_is_asked_about_first_and_the_rest_waits(
    stand_in: ClaudeStandIn,
):
    """
    Until the next round; work set aside is not asked about at all.
    """
    corrections = Corrections(
        corrections=(
            Correction(work=item_reference("flour"), deadline=MONDAY),
            Correction(
                work=item_reference("shop"),
                set_aside=SettingAside(
                    reason=SetAsideReason.NOT_MINE, explanation="Somebody else sells."
                ),
            ),
        )
    )
    bakery = Bakery(
        notes_by_item=dict.fromkeys(("shop", "oven", "flour"), ""),
        knowledge=OwnerKnowledge(corrections=corrections),
    )
    stand_in.answer(pieces=[said_of(PLAN), said_of("flour")])

    judged = bakery.judging(most_pieces=2).judged()
    assert stand_in.names_asked_about == [name_of(PLAN), name_of("flour")]

    bakery.after(judged=judged).judging(most_pieces=2).judged()
    assert stand_in.names_asked_about == [name_of("oven")]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_nothing_is_asked_when_everything_is_judged(stand_in: ClaudeStandIn):
    """
    Not even about the plan, which has no other open item.
    """
    judged = Bakery(
        knowledge=OwnerKnowledge(benefits=BenefitJudgements(judgements=(PLAN_JUDGED,)))
    ).judging()

    assert judged.judged() == SessionJudgements()
    assert stand_in.run_count == 0


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_the_owners_judgements_are_the_examples_one_of_each_size_first(
    stand_in: ClaudeStandIn,
):
    """
    So that the session judges as strictly.
    """
    sizes = {
        "flour": BenefitSize.NONE,
        "yeast": BenefitSize.NONE,
        "salt": BenefitSize.LITTLE,
        "water": BenefitSize.LOT,
    }
    knowledge = OwnerKnowledge(
        benefits=BenefitJudgements(
            judgements=tuple(benefit(name, size=size) for name, size in sizes.items())
        ),
        corrections=Corrections(
            corrections=(
                Correction(work=item_reference("water"), focus_area_name="household"),
            )
        ),
    )

    Bakery(
        notes_by_item=dict.fromkeys((*sizes, "oven"), ""), knowledge=knowledge
    ).judging().judged()

    examples = stand_in.question["examples"]
    assert [
        (example["title"], example["sizes"][0]["size"], example["focus_area_name"])
        for example in examples
    ] == [
        ("water", BenefitSize.LOT, "household"),
        ("salt", BenefitSize.LITTLE, None),
        ("flour", BenefitSize.NONE, None),
        ("yeast", BenefitSize.NONE, None),
    ]


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_work_that_is_not_ready_is_an_example_by_the_title_its_plan_gives(
    stand_in: ClaudeStandIn,
):
    """
    Finished work is no task any more, and shows best what helped.
    """
    judging = Bakery(
        knowledge=OwnerKnowledge(
            benefits=BenefitJudgements(
                judgements=(benefit("flour", size=BenefitSize.LOT),)
            )
        ),
        notes_by_item={"flour": "", "oven": ""},
    ).judging()

    replace(
        judging,
        tasks=tuple(task for task in judging.tasks if task.title == "oven"),
    ).judged()

    assert [example["title"] for example in stand_in.question["examples"]] == ["flour"]


# %% what is kept


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_an_answer_is_kept_as_an_opinion_and_not_asked_for_again(
    stand_in: ClaudeStandIn, tmp_path: Path
):
    """
    With its day and the text it was made from, also through the file.
    """
    bakery = Bakery()
    stand_in.answer(pieces=[said_of(PLAN), said_of("oven")])

    judged = bakery.judging().judged()
    judged.write_to(folder=tmp_path)
    read = OwnerKnowledge.read_from(folder=tmp_path)

    assert read.session_judgements == judged
    assert [
        (judgement.written_name, judgement.judged_on, judgement.judged_text)
        for judgement in judged.judgements
    ] == [
        (name_of(PLAN), MONDAY, "The bakery\nBread for the street"),
        (name_of("oven"), MONDAY, "oven\nIt heats on one side."),
    ]
    benefits = read.benefits_of(work=item_reference("oven"))
    assert {given.beneficiary: given.size for given in benefits} == {
        **dict.fromkeys(Beneficiary, BenefitSize.NONE),
        Beneficiary.PHD: BenefitSize.SOME,
    }
    assert {given.basis for given in benefits} == {EvidenceBasis.OPINION}
    assert bakery.after(judged=judged).judging().judged() == judged
    assert stand_in.run_count == 1


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.parametrize("changed_item", ["oven", None], ids=["notes", "nothing"])
def test_work_is_judged_again_once_its_notes_change(
    stand_in: ClaudeStandIn, changed_item: str | None
):
    """
    Its plan, whose text stays, is not.
    """
    bakery = Bakery()
    stand_in.answer(pieces=[said_of(PLAN), said_of("oven")])
    judged = bakery.judging().judged()
    changed = replace(
        bakery,
        notes_by_item=bakery.notes_by_item
        | ({} if changed_item is None else {changed_item: "It is broken."}),
    )

    changed.after(judged=judged).judging().judged()

    expected_names = {None: [name_of(PLAN), name_of("oven")], "oven": [name_of("oven")]}
    assert stand_in.names_asked_about == expected_names[changed_item]
    assert stand_in.run_count == (1 if changed_item is None else 2)


# %% no judgement


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.parametrize(
    "broken",
    [
        said_of("oven", phd="enormous"),
        said_of("oven", sizes=[]),
        said_of("oven", reason="The owner bakes better."),
        said_of("cellar"),
        "oven",
    ],
    ids=["an unknown size", "no size", "not to them", "unknown work", "no piece"],
)
def test_a_broken_answer_costs_only_its_own_piece_until_tomorrow(
    stand_in: ClaudeStandIn, broken: Any
):
    """
    The plan's judgement stays, and the oven is asked about again on the next day.
    """
    bakery = Bakery()
    stand_in.answer(pieces=[said_of(PLAN), broken])

    judged = bakery.judging().judged()

    assert list(judged.by_work_name) == [name_of(PLAN)]
    assert judged.causes_on(day=MONDAY) == {
        name_of("oven"): NoAnswer(reason=NoAnswerReason.UNREADABLE)
    }
    later = bakery.after(judged=judged)
    assert later.judging().judged() == judged
    assert stand_in.run_count == 1
    stand_in.answer(pieces=[said_of("oven")])
    tomorrow = later.judging(day=MONDAY + timedelta(days=1)).judged()
    assert list(tomorrow.by_work_name) == [name_of(PLAN), name_of("oven")]
    assert tomorrow.not_judged == ()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_an_area_the_policy_does_not_have_is_left_out(stand_in: ClaudeStandIn):
    """
    The judgement counts all the same.
    """
    stand_in.answer(
        pieces=[said_of(PLAN), said_of("oven", focus_area_name="gardening")]
    )

    judged = Bakery().judging().judged()

    assert [entry.focus_area_name for entry in judged.judgements] == ["thesis", None]


def test_without_a_program_nothing_was_asked_so_the_day_may_ask_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The owner may install it in between.
    """
    ClaudeStandIn.take_off_path(monkeypatch=monkeypatch)
    bakery = Bakery()

    judged = bakery.judging().judged()

    assert judged.causes_on(day=MONDAY) == dict.fromkeys(
        (name_of(PLAN), name_of("oven")), NoAnswer(reason=NoAnswerReason.NO_PROGRAM)
    )
    assert [
        piece.written_name
        for piece in bakery.after(judged=judged).judging().pieces_to_ask_about
    ] == [name_of(PLAN), name_of("oven")]


# %% what counts beside the owner's own words


def test_a_judgement_of_the_owners_file_replaces_the_sessions_as_a_whole():
    """
    The session judged more beneficiaries, which do not fill it up.
    """
    knowledge = OwnerKnowledge(
        benefits=BenefitJudgements(judgements=(PLAN_JUDGED,)),
        session_judgements=SessionJudgements(
            judgements=(session_judgement(item_reference("oven")),)
        ),
    )

    assert knowledge.benefits_of(work=item_reference("oven")) == (PLAN_JUDGED,)


def test_a_session_judging_a_whole_plan_judges_each_item_without_more():
    """
    As one of the owner's own files does.
    """
    judgement = session_judgement(PLAN)

    knowledge = OwnerKnowledge(
        session_judgements=SessionJudgements(judgements=(judgement,))
    )

    assert knowledge.benefits_of(work=item_reference("oven")) == judgement.benefits


@pytest.mark.parametrize(
    ("label", "corrected_plan_area", "item_area", "planned_area"),
    [
        ("teaching", "household", "tooling", "teaching"),
        (None, "household", "tooling", "household"),
        (None, None, "tooling", "tooling"),
        (None, None, None, "thesis"),
    ],
)
def test_the_area_a_session_names_is_used_last(
    label: str | None,
    corrected_plan_area: str | None,
    item_area: str | None,
    planned_area: str,
):
    """
    That of the item before that of its plan, which is the thesis.
    """
    knowledge = OwnerKnowledge(
        corrections=Corrections(
            corrections=(Correction(work=PLAN, focus_area_name=corrected_plan_area),)
        ),
        session_judgements=SessionJudgements(
            judgements=(
                session_judgement(PLAN),
                session_judgement(item_reference("oven"), focus_area_name=item_area),
            )
        ),
    )

    assert (
        knowledge.planned_area_of(work=item_reference("oven"), label=label)
        == planned_area
    )


def test_an_area_of_the_file_the_policy_does_not_have_is_refused():
    """
    As in every other file.
    """
    knowledge = OwnerKnowledge(
        session_judgements=SessionJudgements(
            judgements=(session_judgement(PLAN, focus_area_name="gardening"),)
        )
    )

    with pytest.raises(UndeclaredFocusArea) as undeclared:
        knowledge.refuse_names_undeclared_in(policy=daily_list_policy())

    assert undeclared.value.focus_area_names == ("gardening",)


def test_the_file_reads_back_as_it_is_written():
    """
    Each entry under the name of its work.
    """
    judged = SessionJudgements(judgements=(session_judgement(PLAN),))

    assert TypeAdapter(SessionJudgements).validate_python(judged.to_json()) == judged
