"""
Tests for basstler.recommender.order_comparison: the pairs two orders disagree on, the
questions drawn about them, and what the owner's answers show.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.exceptions import QuestionsAlreadyDrawn
from basstler.recommender.order_comparison import (
    OrderAgreement,
    OrderPairing,
    OrderScorer,
    PairOrigin,
    PairQuestion,
    PairQuestions,
    SignTest,
)
from basstler.recommender.private_inputs import WorkComparison
from basstler.recommender.work_order import (
    OrderStrategy,
    RandomOrder,
    SmallestFirstOrder,
    TodayOrder,
)
from basstler.plan.work_classification import WorkKind

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import item_reference, open_tasks, ranking_policy

SMALLEST_FIRST = SmallestFirstOrder()
"""
One of the orders compared.
"""

TODAY = TodayOrder(policy=ranking_policy())
"""
The other.
"""


def assessed(*items: dict) -> tuple[AssessedTask, ...]:
    """
    :param items: A plan's items, as a manifest writes them.
    :return: The items' tasks.
    """
    return OwnerKnowledge().assess(
        tasks=open_tasks(*items), policy=ranking_policy(), day=date(2030, 1, 21)
    )


THREE_TASKS = assessed(
    manifest_item("large-bug", kind=WorkKind.BUG.value, size="L"),
    manifest_item("small", size="S"),
    manifest_item("middling", size="M"),
)
"""
Work the smallest first order puts as small, middling, large bug, and today's order as
large bug, small, middling.
"""

LARGE_BUG, SMALL, MIDDLING = (
    item_reference(identifier) for identifier in ("large-bug", "small", "middling")
)
"""
The items of :data:`THREE_TASKS`.
"""

MANY_TASKS_PAIRING = OrderPairing(
    first_order=SMALLEST_FIRST,
    second_order=RandomOrder(seed=5),
    tasks=assessed(
        *(
            manifest_item(f"item-{number}", size="SML"[number % 3])
            for number in range(30)
        )
    ),
)
"""
Two orders of thirty tasks that disagree on many of their 435 pairs.
"""


# %% disagreements


def test_the_pairs_two_orders_put_the_other_way_round_are_their_disagreements():
    """
    The bug against each of the others, the first order's choice leading.
    """
    pairing = OrderPairing(
        first_order=SMALLEST_FIRST, second_order=TODAY, tasks=THREE_TASKS
    )

    assert pairing.disagreements == ((SMALL, LARGE_BUG), (MIDDLING, LARGE_BUG))


def test_an_order_never_disagrees_with_itself():
    """
    So nothing can be drawn that would tell the two apart.
    """
    pairing = OrderPairing(first_order=TODAY, second_order=TODAY, tasks=THREE_TASKS)

    assert pairing.disagreements == ()


def test_a_pair_an_order_cannot_tell_apart_is_no_disagreement():
    """
    Two items of one kind that nothing sizes are equal in today's order, so an order
    putting one first contradicts nothing.
    """
    tasks = assessed(manifest_item("a"), manifest_item("b"))
    pairings = [
        OrderPairing(first_order=first, second_order=second, tasks=tasks)
        for seed in range(5)
        for first, second in (
            (TODAY, RandomOrder(seed=seed)),
            (RandomOrder(seed=seed), TODAY),
        )
    ]

    assert {pairing.disagreements for pairing in pairings} == {()}


# %% drawing questions


def test_the_draw_holds_as_many_pairs_of_each_origin_as_asked_and_none_twice():
    """
    Twenty the orders disagree on and ten from every pair left.
    """
    questions = MANY_TASKS_PAIRING.draw_questions(
        disagreement_count=20, random_count=10, seed=1
    )

    assert Counter(question.origin for question in questions) == {
        PairOrigin.DISAGREEMENT: 20,
        PairOrigin.RANDOM: 10,
    }
    assert len({question.pair for question in questions}) == 30


@pytest.mark.parametrize("origin", PairOrigin)
def test_each_orders_choice_is_as_often_left_as_right(origin: PairOrigin):
    """
    So a habit of choosing one side favours neither order.
    """
    questions = [
        question
        for question in MANY_TASKS_PAIRING.draw_questions(
            disagreement_count=20, random_count=20, seed=1
        )
        if question.origin is origin
    ]
    arranged = list(MANY_TASKS_PAIRING.first_places)
    left_count = sum(
        arranged.index(question.left) < arranged.index(question.right)
        for question in questions
    )

    assert (left_count, len(questions)) == (10, 20)


def test_a_question_says_which_order_puts_which_side_first():
    """
    As the two orders place the pair.
    """
    first_places = MANY_TASKS_PAIRING.first_places
    second_places = MANY_TASKS_PAIRING.second_places

    for question in MANY_TASKS_PAIRING.draw_questions(
        disagreement_count=10, random_count=10, seed=1
    ):
        assert set(question.left_first_by) == {
            strategy
            for strategy, places in (
                (OrderStrategy.SMALLEST_FIRST, first_places),
                (OrderStrategy.RANDOM, second_places),
            )
            if places[question.left] < places[question.right]
        }


def test_one_seed_draws_the_same_questions_and_another_seed_others():
    """
    A draw can be made again to check it.
    """
    first, again, other = (
        MANY_TASKS_PAIRING.draw_questions(
            disagreement_count=5, random_count=5, seed=seed
        )
        for seed in (1, 1, 2)
    )

    assert first == again
    assert first != other


def test_a_draw_asks_about_no_more_pairs_than_there_are():
    """
    Three tasks make three pairs, two of them disagreements.
    """
    pairing = OrderPairing(
        first_order=SMALLEST_FIRST, second_order=TODAY, tasks=THREE_TASKS
    )
    questions = pairing.draw_questions(disagreement_count=40, random_count=40, seed=1)

    assert Counter(question.origin for question in questions) == {
        PairOrigin.DISAGREEMENT: 2,
        PairOrigin.RANDOM: 1,
    }


def test_drawn_questions_are_kept_in_the_private_folder_and_never_drawn_over(
    tmp_path: Path,
):
    """
    Earlier questions stay answerable.
    """
    first, second = (
        PairQuestions(
            questions=MANY_TASKS_PAIRING.draw_questions(
                disagreement_count=5, random_count=5, seed=seed
            )
        )
        for seed in (1, 2)
    )
    first.write_to(folder=tmp_path)

    with pytest.raises(QuestionsAlreadyDrawn):
        second.write_to(folder=tmp_path)

    assert PairQuestions.read_from(folder=tmp_path) == first


# %% the sign test


@pytest.mark.parametrize(
    ("first_win_count", "second_win_count", "p_value"),
    [(0, 0, 1), (1, 0, 1), (5, 5, 1), (8, 2, 112 / 1024), (0, 6, 2 / 64)],
)
def test_the_sign_test_is_exact_and_two_sided(
    first_win_count: int, second_win_count: int, p_value: float
):
    """
    Eight of ten: twice the 1 + 10 + 45 ways to win at most two, of 1024.
    """
    sign_test = SignTest(
        first_strategy=OrderStrategy.BENEFIT,
        second_strategy=OrderStrategy.TODAY,
        first_win_count=first_win_count,
        second_win_count=second_win_count,
    )

    assert sign_test.p_value == pytest.approx(p_value)


def test_only_answered_disagreements_of_the_two_orders_count():
    """
    Of four questions: one answered for each side, one unanswered and a random one.
    """
    first, second = OrderStrategy.SMALLEST_FIRST, OrderStrategy.TODAY
    other = item_reference("other")
    questions = (
        PairQuestion(SMALL, LARGE_BUG, PairOrigin.DISAGREEMENT, (first,), (second,)),
        PairQuestion(LARGE_BUG, MIDDLING, PairOrigin.DISAGREEMENT, (second,), (first,)),
        PairQuestion(other, LARGE_BUG, PairOrigin.DISAGREEMENT, (first,), (second,)),
        PairQuestion(SMALL, MIDDLING, PairOrigin.RANDOM, (first, second), ()),
    )
    sign_test = SignTest.from_answers(
        first_strategy=first,
        second_strategy=second,
        questions=questions,
        comparisons=(
            WorkComparison(preferred=SMALL, other=LARGE_BUG),
            WorkComparison(preferred=LARGE_BUG, other=MIDDLING),
            WorkComparison(preferred=SMALL, other=MIDDLING),
        ),
    )

    assert (sign_test.first_win_count, sign_test.second_win_count) == (1, 1)


# %% scoring


@pytest.mark.parametrize(
    ("order", "agreed_count", "disagreed_count"),
    [(SMALLEST_FIRST, 2, 0), (TODAY, 1, 1)],
    ids=("smallest first", "today"),
)
def test_an_order_is_scored_by_the_comparisons_it_agrees_with(
    order: SmallestFirstOrder | TodayOrder, agreed_count: int, disagreed_count: int
):
    """
    The owner prefers the small task to both others, and compared one that is no longer
    open.
    """
    scorer = OrderScorer(
        tasks=THREE_TASKS,
        comparisons=(
            WorkComparison(preferred=SMALL, other=LARGE_BUG),
            WorkComparison(preferred=SMALL, other=MIDDLING),
            WorkComparison(preferred=item_reference("closed"), other=SMALL),
        ),
    )

    assert scorer.score(order=order) == OrderAgreement(
        strategy=order.strategy,
        agreed_count=agreed_count,
        disagreed_count=disagreed_count,
        undecided_count=0,
        not_compared_count=1,
    )


def test_a_comparison_of_work_an_order_cannot_tell_apart_is_undecided():
    """
    Nothing sizes either, so smallest first says nothing about them.
    """
    scorer = OrderScorer(
        tasks=assessed(manifest_item("a"), manifest_item("b")),
        comparisons=(
            WorkComparison(preferred=item_reference("b"), other=item_reference("a")),
        ),
    )
    agreement = scorer.score(order=SMALLEST_FIRST)

    assert (
        agreement.agreed_count,
        agreement.disagreed_count,
        agreement.undecided_count,
    ) == (0, 0, 1)
