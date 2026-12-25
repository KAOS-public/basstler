"""
Tests for basstler.recommender.order_comparison: the pairs two orders disagree on, the
questions drawn about them, and what the owner's answers show.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from datetime import date
from itertools import pairwise, permutations
from math import sqrt
from pathlib import Path
from random import Random

import pydantic
import pytest

from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.exceptions import QuestionsAlreadyDrawn, RepeatedName
from basstler.recommender.order_comparison import (
    ContestedPair,
    DrawnPair,
    OrderAgreement,
    OrderContest,
    OrderPairing,
    OrderScorer,
    PairOrigin,
    PairQuestions,
    QuestionKey,
    SignTest,
)
from basstler.recommender.private_inputs import WorkComparison, WorkComparisons
from basstler.recommender.work_order import (
    OrderStrategy,
    RandomOrder,
    SmallestFirstOrder,
    TodayOrder,
)
from basstler.recommender.work_reference import WorkReferenceText
from basstler.plan.work_classification import WorkKind
from basstler.text_file import TextFile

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
    drawn_pairs = MANY_TASKS_PAIRING.draw_questions(
        disagreement_count=16, random_count=8, seed=1
    ).drawn_pairs

    assert Counter(drawn.origin for drawn in drawn_pairs) == {
        PairOrigin.DISAGREEMENT: 16,
        PairOrigin.RANDOM: 8,
    }
    assert len({drawn.pair for drawn in drawn_pairs}) == 24


@pytest.mark.parametrize("most_pairs_per_work", [1, 2, 3])
def test_no_work_stands_in_more_pairs_than_allowed(most_pairs_per_work: int):
    """
    Asked for every pair, a draw stops where all work it could still pair is used up.
    """
    drawn_pairs = MANY_TASKS_PAIRING.draw_questions(
        disagreement_count=435,
        random_count=5,
        seed=1,
        most_pairs_per_work=most_pairs_per_work,
    ).drawn_pairs
    pair_counts = Counter(work for drawn in drawn_pairs for work in drawn.pair)

    assert max(pair_counts.values()) == most_pairs_per_work


def test_work_stands_in_two_pairs_at_most_unless_told_otherwise():
    """
    Asked for every pair there is.
    """
    drawn_pairs = MANY_TASKS_PAIRING.draw_questions(
        disagreement_count=435, random_count=0, seed=1
    ).drawn_pairs
    pair_counts = Counter(work for drawn in drawn_pairs for work in drawn.pair)

    assert max(pair_counts.values()) == 2


def test_the_random_pairs_stand_for_every_pair():
    """
    Drawn first, they hold disagreements as often as all pairs do: over many draws,
    within three standard deviations of their share.
    """
    disagreements = {frozenset(pair) for pair in MANY_TASKS_PAIRING.disagreements}
    drawn_at_random = [
        drawn.pair
        for seed in range(100)
        for drawn in MANY_TASKS_PAIRING.draw_questions(
            disagreement_count=10, random_count=10, seed=seed
        ).drawn_pairs
        if drawn.origin is PairOrigin.RANDOM
    ]
    share = len(disagreements) / len(MANY_TASKS_PAIRING.pairs)
    deviation = sqrt(share * (1 - share) / len(drawn_at_random))

    assert sum(pair in disagreements for pair in drawn_at_random) / len(
        drawn_at_random
    ) == pytest.approx(share, abs=3 * deviation)


def test_the_questions_do_not_come_kind_by_kind():
    """
    Else their order would tell which the orders disagree on.
    """
    origins = [
        drawn.origin
        for drawn in MANY_TASKS_PAIRING.draw_questions(
            disagreement_count=10, random_count=10, seed=1
        ).drawn_pairs
    ]
    changes = sum(origin != following for origin, following in pairwise(origins))

    assert changes > len(PairOrigin)


@pytest.mark.parametrize("origin", PairOrigin)
def test_each_orders_choice_is_as_often_left_as_right(origin: PairOrigin):
    """
    So a habit of choosing one side favours neither order.
    """
    drawn_pairs = [
        drawn
        for drawn in MANY_TASKS_PAIRING.draw_questions(
            disagreement_count=20, random_count=20, seed=1, most_pairs_per_work=4
        ).drawn_pairs
        if drawn.origin is origin
    ]
    arranged = list(MANY_TASKS_PAIRING.first_places)
    left_count = sum(
        arranged.index(drawn.left) < arranged.index(drawn.right)
        for drawn in drawn_pairs
    )

    assert (left_count, len(drawn_pairs)) == (10, 20)


def test_the_key_says_which_order_puts_which_side_first():
    """
    As the two orders place the pair.
    """
    first_places = MANY_TASKS_PAIRING.first_places
    second_places = MANY_TASKS_PAIRING.second_places

    for drawn in MANY_TASKS_PAIRING.draw_questions(
        disagreement_count=10, random_count=10, seed=1
    ).drawn_pairs:
        assert set(drawn.left_first_by) == {
            strategy
            for strategy, places in (
                (OrderStrategy.SMALLEST_FIRST, first_places),
                (OrderStrategy.RANDOM, second_places),
            )
            if places[drawn.left] < places[drawn.right]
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
    disagreements, every_pair = (
        pairing.draw_questions(
            disagreement_count=40, random_count=random_count, seed=1
        ).drawn_pairs
        for random_count in (0, 40)
    )

    assert [drawn.origin for drawn in disagreements] == [PairOrigin.DISAGREEMENT] * 2
    assert [drawn.origin for drawn in every_pair] == [PairOrigin.RANDOM] * 3


@pytest.mark.parametrize("earlier", [PairQuestions, QuestionKey])
def test_drawn_questions_and_key_are_never_drawn_over(
    earlier: type[PairQuestions | QuestionKey], tmp_path: Path
):
    """
    Earlier questions stay answerable, whichever of the two files is left.
    """
    key = MANY_TASKS_PAIRING.draw_questions(
        disagreement_count=5, random_count=5, seed=1
    )
    (tmp_path / earlier.file_name).touch()

    with pytest.raises(QuestionsAlreadyDrawn) as refused:
        key.write_with_questions(tasks=MANY_TASKS_PAIRING.tasks, folder=tmp_path)

    assert refused.value.file == tmp_path / earlier.file_name
    assert [file.name for file in tmp_path.iterdir()] == [earlier.file_name]


def test_a_key_holding_a_pair_twice_is_refused():
    """
    Whichever way round, since its one answer would count twice.
    """
    first, second = (OrderStrategy.SMALLEST_FIRST,), (OrderStrategy.TODAY,)

    with pytest.raises(pydantic.ValidationError) as refused:
        QuestionKey(
            drawn_pairs=(
                DrawnPair(SMALL, LARGE_BUG, PairOrigin.RANDOM, first, second),
                DrawnPair(LARGE_BUG, SMALL, PairOrigin.RANDOM, second, first),
            )
        )

    assert [type(error["ctx"]["error"]) for error in refused.value.errors()] == [
        RepeatedName
    ]


def test_what_the_owner_reads_tells_nothing_of_the_orders(tmp_path: Path):
    """
    The questions name and title each side; why a pair was drawn and what the orders say
    is in the key alone.
    """
    key = MANY_TASKS_PAIRING.draw_questions(
        disagreement_count=5, random_count=5, seed=1
    )
    key.write_with_questions(tasks=MANY_TASKS_PAIRING.tasks, folder=tmp_path)
    title_by_work = {
        task.work_reference: task.title for task in MANY_TASKS_PAIRING.tasks
    }

    assert QuestionKey.read_from(folder=tmp_path) == key
    questions = json.loads(TextFile(path=tmp_path / PairQuestions.file_name).read())
    assert questions == {
        "questions": [
            {
                side: {
                    "work": WorkReferenceText().write(owned=work),
                    "title": title_by_work[work],
                }
                for side, work in (("left", drawn.left), ("right", drawn.right))
            }
            for drawn in key.drawn_pairs
        ]
    }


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
        first_win_count=first_win_count, second_win_count=second_win_count
    )

    assert sign_test.p_value == pytest.approx(p_value)


def test_only_answered_disagreements_of_the_two_orders_count():
    """
    Of five questions: one answered for each side, after a change of mind, one
    unanswered and two random ones, on one of which the orders disagree too.
    """
    first, second = OrderStrategy.SMALLEST_FIRST, OrderStrategy.TODAY
    other = item_reference("other")
    drawn_pairs = (
        DrawnPair(SMALL, LARGE_BUG, PairOrigin.DISAGREEMENT, (first,), (second,)),
        DrawnPair(LARGE_BUG, MIDDLING, PairOrigin.DISAGREEMENT, (second,), (first,)),
        DrawnPair(other, LARGE_BUG, PairOrigin.DISAGREEMENT, (first,), (second,)),
        DrawnPair(SMALL, MIDDLING, PairOrigin.RANDOM, (first, second), ()),
        DrawnPair(other, MIDDLING, PairOrigin.RANDOM, (first,), (second,)),
    )
    contest = OrderContest.from_answers(
        first_strategy=first,
        second_strategy=second,
        drawn_pairs=drawn_pairs,
        comparisons=WorkComparisons(
            comparisons=(
                WorkComparison(preferred=LARGE_BUG, other=SMALL),
                WorkComparison(preferred=SMALL, other=LARGE_BUG),
                WorkComparison(preferred=LARGE_BUG, other=MIDDLING),
                WorkComparison(preferred=SMALL, other=MIDDLING),
                WorkComparison(preferred=other, other=MIDDLING),
            )
        ),
    )

    assert contest.sign_test == SignTest(first_win_count=1, second_win_count=1)


# %% the test against random orders


def contest_over(
    *, pairs: Iterable[tuple[int, int]], first_win_count: int
) -> OrderContest:
    """
    :param pairs: The numbers of the works each order puts first, the first's leading.
    :param first_win_count: How many of the leading pairs the owner answers as the first
        order does; the others as the second.
    :return: The contest.
    """
    works = [
        (item_reference(f"item-{first}"), item_reference(f"item-{second}"))
        for first, second in pairs
    ]
    return OrderContest(
        first_strategy=OrderStrategy.BENEFIT,
        second_strategy=OrderStrategy.TODAY,
        contested_pairs=tuple(
            ContestedPair(
                first_choice=first,
                second_choice=second,
                preferred=first if position < first_win_count else second,
            )
            for position, (first, second) in enumerate(works)
        ),
    )


@pytest.mark.parametrize("first_win_count", [5, 6, 8])
def test_answers_about_separate_work_are_tested_as_the_sign_test_does(
    first_win_count: int,
):
    """
    Ten pairs sharing no work are ten independent answers.
    """
    contest = contest_over(
        pairs=[(2 * pair, 2 * pair + 1) for pair in range(10)],
        first_win_count=first_win_count,
    )

    assert contest.estimate_chance_of_random_orders() == pytest.approx(
        contest.sign_test.p_value, abs=0.02
    )


def test_answers_about_one_piece_of_work_count_for_less():
    """
    One item against six others: a random order puts it before or after all of them in
    two of seven cases, where six independent answers agree in one of 32.
    """
    contest = contest_over(
        pairs=[(0, other) for other in range(1, 7)], first_win_count=6
    )

    assert contest.sign_test.p_value == 2 / 64
    assert contest.estimate_chance_of_random_orders() == pytest.approx(2 / 7, abs=0.02)


@pytest.mark.parametrize("task_count", [12, 30])
def test_an_owner_agreeing_with_neither_order_is_rarely_taken_to(task_count: int):
    """
    At most about one in twenty such owners seem to side with an order at the usual
    0.05, here within three standard deviations over two hundred of them.
    """
    owner_count = 200
    false_alarm_count = 0
    for seed in range(owner_count):
        random = Random(seed)
        first, second, owner = (
            random.sample(range(task_count), k=task_count) for _ in range(3)
        )
        pairs = [
            (work, other)
            for work, other in permutations(range(task_count), 2)
            if first[work] < first[other] and second[work] > second[other]
        ]
        asked = random.sample(pairs, k=min(15, len(pairs)))
        asked.sort(key=lambda pair: owner[pair[0]] > owner[pair[1]])
        contest = contest_over(
            pairs=asked,
            first_win_count=sum(owner[work] < owner[other] for work, other in asked),
        )
        false_alarm_count += (
            contest.estimate_chance_of_random_orders(order_count=400) < 0.05
        )

    assert false_alarm_count <= 0.05 * owner_count + 3 * sqrt(0.05 * 0.95 * owner_count)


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
