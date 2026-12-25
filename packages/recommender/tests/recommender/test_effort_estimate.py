"""
Tests for basstler.recommender.effort_estimate: what similar finished work says of the
size of new work, and whether that is better than always saying the same.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.recommender.effort_estimate import (
    AlwaysBucket,
    EffortBasis,
    EffortEstimates,
    EffortStudy,
    PlanSizeRecord,
    PlansOwnSize,
    SimilarWork,
    SizeRuleComparison,
    UsualEffort,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.work_past import WorkGroup, WorkPast
from basstler.text_file import TextFile
from basstler_testing.constants.paths import PriorityPolicyFile

from .work_past_builders import landed_change, moment, past, piece

SMALL, MEDIUM, LARGE = 10, 100, 1000
"""
Line counts in the buckets of one, two and four points.
"""


@pytest.fixture
def policy() -> PriorityPolicy:
    """
    :return: A policy with the buckets S, M and L.
    """
    return PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.RANKING.value).read()
    )


def study_of(*, work: WorkPast, policy: PriorityPolicy) -> EffortStudy:
    """
    :param work: What was finished.
    :param policy: The policy.
    :return: What it says of effort.
    """
    return EffortStudy(past=work, policy=policy)


def finished_in_plan(*, plan: str, line_counts: tuple[int, ...]) -> WorkPast:
    """
    :param plan: A plan.
    :param line_counts: What each piece of it took, one finished a day.
    :return: A past with those pieces alone.
    """
    return past(
        *(
            piece(
                name=f"piece-{number}",
                plan=plan,
                started=number,
                ended=number,
                change=landed_change(landed=number, lines=lines, number=number),
            )
            for number, lines in enumerate(line_counts)
        )
    )


# %% the past as a test of the rules


def test_only_work_landed_before_the_case_began_is_used_to_guess_it(policy):
    """
    Three pieces land before the fourth begins; the fifth lands later.
    """
    study = study_of(
        work=past(
            changes=(
                *(landed_change(landed=day, lines=SMALL, number=day) for day in (1, 2)),
                landed_change(landed=3, lines=LARGE, number=3),
                landed_change(began=5, landed=9, lines=SMALL, number=4),
                landed_change(landed=8, lines=LARGE, number=5),
            )
        ),
        policy=policy,
    )

    comparison = study.comparison_of(rule=SimilarWork())

    # The fourth is guessed S and is S, the fifth is guessed S and is L.
    assert comparison == SizeRuleComparison(
        rule_name=SimilarWork().name,
        case_count=2,
        exact_count=1,
        within_one_size_count=1,
        mean_sizes_off=1,
    )


def test_every_rule_is_tried_on_the_same_cases(policy):
    """
    The first three pieces have too little before them to be guessed.
    """
    study = study_of(
        work=finished_in_plan(
            plan="arm", line_counts=(SMALL, SMALL, SMALL, MEDIUM, LARGE)
        ),
        policy=policy,
    )
    always_medium = study.comparison_of(rule=AlwaysBucket(bucket_name="M"))
    assert (always_medium.case_count, always_medium.exact_count) == (2, 1)
    assert {comparison.case_count for comparison in study.comparisons} == {2}


@pytest.mark.parametrize(
    ("same_plan_count", "expected_similar_count"), [(3, 3), (2, 7)]
)
def test_a_plan_with_too_little_finished_work_borrows_from_its_group(
    policy, same_plan_count, expected_similar_count
):
    """
    The group holds five more finished pieces.
    """
    others = tuple(landed_change(landed=day, number=100 + day) for day in range(5))
    own = tuple(
        piece(
            name=f"done-{number}",
            plan="arm",
            started=number,
            ended=number,
            change=landed_change(landed=number, number=number),
        )
        for number in range(same_plan_count)
    )
    study = study_of(work=past(*own, changes=others), policy=policy)

    similar = SimilarWork().similar_among(
        finished=study.finished_work, plan_id="arm", group=WorkGroup.TOOLS
    )

    assert len(similar) == expected_similar_count


# %% whether the rule may estimate


def test_similar_work_that_tells_plans_apart_beats_one_answer_for_all(policy):
    """
    One plan's pieces are all small, the other's all large.
    """
    small = tuple(
        piece(
            name=f"small-{day}",
            plan="docs",
            started=day,
            ended=day,
            change=landed_change(landed=day, lines=SMALL, number=day),
        )
        for day in range(12)
    )
    large = tuple(
        piece(
            name=f"large-{day}",
            plan="arm",
            started=day,
            ended=day,
            change=landed_change(landed=day, lines=LARGE, number=100 + day),
        )
        for day in range(12)
    )
    study = study_of(
        work=past(*small, *large, piece(name="next", plan="docs")), policy=policy
    )

    estimates = study.estimates()

    assert study.similar_work_is_better is True
    (estimate,) = estimates.works
    assert estimate.work.item_identifier == "next"
    assert (estimate.points_low, estimate.points, estimate.points_high) == (1, 1, 1)
    assert (estimate.basis, estimate.similar_count) == (EffortBasis.SIMILAR_WORK, 12)


def test_no_piece_is_estimated_when_similar_work_says_nothing_new(policy):
    """
    Every finished piece has the same size, so always saying it is as close.
    """
    study = study_of(
        work=past(
            piece(name="next"),
            changes=tuple(
                landed_change(landed=day, lines=MEDIUM, number=day) for day in range(9)
            ),
        ),
        policy=policy,
    )

    estimates = study.estimates()

    assert study.similar_work_is_better is False
    assert estimates.works == ()


@pytest.mark.parametrize(
    ("medium_count", "is_better"),
    [pytest.param(8, True, id="one-in-nine"), pytest.param(12, False, id="one-in-13")],
)
def test_similar_work_has_to_be_closer_by_more_than_a_hair(
    policy, medium_count: int, is_better: bool
):
    """
    Four small pieces come after the medium ones, and similar work guesses only the last
    of them right, which always saying medium never does.
    """
    study = study_of(
        work=past(
            *(
                piece(
                    name=f"piece-{day}",
                    plan="docs" if line_count == SMALL else "arm",
                    started=day,
                    ended=day,
                    change=landed_change(landed=day, lines=line_count, number=day),
                )
                for day, line_count in enumerate(
                    (*[MEDIUM] * medium_count, *[SMALL] * 4)
                )
            )
        ),
        policy=policy,
    )
    assert study.similar_work_is_better is is_better


def test_what_work_usually_takes_is_said_by_planned_pieces_alone(policy):
    """
    Work no plan held was all small, and is left out; of the planned pieces, more took a
    medium or a large size than any other two sizes next to each other.
    """
    study = study_of(
        work=past(
            *finished_in_plan(
                plan="arm", line_counts=(*(SMALL,) * 6, *(MEDIUM,) * 7, *(LARGE,) * 7)
            ).pieces,
            changes=tuple(
                landed_change(landed=day, lines=SMALL, number=100 + day)
                for day in range(30)
            ),
        ),
        policy=policy,
    )

    usual = study.estimates().usual_effort

    assert usual == UsualEffort(
        finished_count=20, points_low=2, points=2, points_high=4, mean_points=2.4
    )
    assert usual.text == "usually 2 to 4 points"


def test_a_few_finished_pieces_do_not_say_what_is_usual(policy):
    """
    There are nineteen, one fewer than needed.
    """
    study = study_of(
        work=finished_in_plan(plan="arm", line_counts=(MEDIUM,) * 19), policy=policy
    )
    assert study.estimates().usual_effort is None


@pytest.mark.parametrize(
    "not_estimated",
    [
        piece(planned_size="M"),
        piece(started=1, ended=2),
        piece(is_set_aside=True),
    ],
    ids=["sized-by-its-plan", "over", "set-aside"],
)
def test_only_open_work_without_a_size_needs_an_estimate(policy, not_estimated):
    """
    Each of these pieces lacks one of the reasons for an estimate.
    """
    assert study_of(work=past(not_estimated), policy=policy).unsized_pieces == ()


# %% the plans' own sizes


def test_a_plans_size_is_held_against_what_the_piece_took(policy):
    """
    The plan said the smallest size and the piece took a large one.
    """
    sized = piece(
        planned_size="S",
        started=1,
        ended=4,
        change=landed_change(landed=4, lines=LARGE),
    )
    estimates = study_of(work=past(sized), policy=policy).estimates()
    assert estimates.plan_sizes == (
        PlanSizeRecord(
            work=sized.reference, planned_points=1, taken_points=4, commit_days=1
        ),
    )


def test_a_plans_own_size_is_only_tried_where_there_is_one(policy):
    """
    One of four finished pieces was sized, one size too small.
    """
    work = past(
        *finished_in_plan(plan="arm", line_counts=(SMALL,) * 3).pieces,
        piece(
            name="sized",
            planned_size="M",
            started=5,
            ended=6,
            change=landed_change(landed=6, lines=LARGE, number=9),
        ),
    )
    comparison = study_of(work=work, policy=policy).comparison_of(rule=PlansOwnSize())
    assert (comparison.case_count, comparison.mean_sizes_off) == (1, 1)


def test_the_file_reads_back_as_it_was_written(policy, tmp_path: Path):
    """
    It holds every part but estimates.
    """
    estimates = study_of(
        work=past(
            piece(name="next"),
            changes=(landed_change(landed=1), landed_change(landed=2)),
        ),
        policy=policy,
    ).estimates()
    estimates.write_to(folder=tmp_path)
    assert estimates.made_at == moment(100)
    assert EffortEstimates.read_from(folder=tmp_path) == estimates
