"""
Tests for :mod:`basstler.orchestration.question_sorting`: which questions wait for the
user, and what is written down for one the work goes ahead of.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.orchestration.command_line import (
    OrchestrationExitCode,
    print_question_record,
)
from basstler.orchestration.question_sorting import (
    Handling,
    Question,
    QuestionRecord,
    SortingRule,
    StartedWork,
    UserOnlySubject,
)
from basstler_testing.fork_checkout import ForkCheckout

REVERSIBLE_CHOICE = Question(
    text="Which class holds the retry limit?",
    recommended_option="the client",
    other_options=("each request",),
)
"""
A question nothing keeps the work from going ahead of.
"""


def record(*, question: Question, checkout: ForkCheckout) -> QuestionRecord:
    """
    :param question: The question to record.
    :param checkout: The checkout the work is done in.
    :return: The question's record, with no work committed since the start.
    """
    return QuestionRecord(
        question=question,
        started_work=StartedWork(
            git=checkout.git,
            start_commit=checkout.git.commit_at(reference="HEAD"),
        ),
    )


# %% which questions wait


@pytest.mark.parametrize("subject", list(UserOnlySubject), ids=str)
def test_a_question_about_a_subject_only_the_user_decides_waits(
    subject: UserOnlySubject,
):
    """
    No other fact about the question lifts the wait.
    """
    question = replace(
        REVERSIBLE_CHOICE,
        subjects=(subject,),
        leaves_work_for_later=True,
    )

    assert question.sorting_rule is SortingRule.USER_ONLY_SUBJECT


@pytest.mark.parametrize(
    ("question", "sorting_rule"),
    [
        (
            replace(REVERSIBLE_CHOICE, recommended_option=None),
            SortingRule.NOTHING_RECOMMENDED,
        ),
        (
            replace(REVERSIBLE_CHOICE, only_the_user_knows=True),
            SortingRule.ONLY_THE_USER_KNOWS,
        ),
        (
            replace(REVERSIBLE_CHOICE, cannot_be_undone=True),
            SortingRule.CANNOT_BE_UNDONE,
        ),
        (
            replace(REVERSIBLE_CHOICE, leaves_work_for_later=True),
            SortingRule.LEAVES_WORK_FOR_LATER,
        ),
        (
            replace(
                REVERSIBLE_CHOICE, leaves_work_for_later=True, users_see_difference=True
            ),
            SortingRule.CAN_BE_UNDONE,
        ),
        (REVERSIBLE_CHOICE, SortingRule.CAN_BE_UNDONE),
    ],
    ids=lambda value: value.name if isinstance(value, SortingRule) else "",
)
def test_the_facts_of_a_question_pick_the_rule(
    question: Question, sorting_rule: SortingRule
):
    """
    Each fact picks the rule that names it.
    """
    assert question.sorting_rule is sorting_rule


def test_a_question_without_a_recommendation_waits():
    """
    There is nothing to go ahead with.
    """
    assert SortingRule.NOTHING_RECOMMENDED.handling is Handling.WAIT


# %% what is written down


def test_the_cost_of_undoing_is_what_was_committed_since_the_start(
    fork_checkout: ForkCheckout,
):
    """
    Commits and changed lines are counted from the commit the work started from.
    """
    start = fork_checkout.git.commit_at(reference="HEAD")
    fork_checkout.commit(name="first.txt", content="one\ntwo\n")
    fork_checkout.commit(name="second.txt", content="three\n")

    started_work = StartedWork(git=fork_checkout.git, start_commit=start)

    assert (started_work.commit_count, started_work.changed_line_count) == (2, 3)


def test_the_command_prints_the_record_of_the_question(
    fork_checkout: ForkCheckout,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    The command reads the question from its options and the start from the checkout.
    """
    monkeypatch.chdir(fork_checkout.project_root)

    status = print_question_record(
        REVERSIBLE_CHOICE.text,
        recommended=REVERSIBLE_CHOICE.recommended_option,
        other=REVERSIBLE_CHOICE.other_options,
    )

    assert (status, capsys.readouterr().out.strip()) == (
        OrchestrationExitCode.SUCCESS,
        record(question=REVERSIBLE_CHOICE, checkout=fork_checkout).text.strip(),
    )


@pytest.mark.parametrize(
    ("question", "can_be_undone"),
    [
        (REVERSIBLE_CHOICE, True),
        (replace(REVERSIBLE_CHOICE, leaves_work_for_later=True), True),
        (replace(REVERSIBLE_CHOICE, subjects=(UserOnlySubject.ACCESS,)), False),
    ],
    ids=["started", "decided", "waiting"],
)
def test_only_a_question_the_work_went_ahead_of_says_how_to_undo_it(
    fork_checkout: ForkCheckout, question: Question, can_be_undone: bool
):
    """
    The record names the commit to go back to, unless nothing went ahead.
    """
    question_record = record(question=question, checkout=fork_checkout)
    start = question_record.started_work.start_commit[:12]

    assert (start in question_record.text) is can_be_undone


def test_the_record_names_every_option_not_taken(fork_checkout: ForkCheckout):
    """
    The user can overrule the choice with each of the other options.
    """
    question = replace(REVERSIBLE_CHOICE, other_options=("each request", "the caller"))

    text = record(question=question, checkout=fork_checkout).text

    assert [option for option in question.other_options if option in text] == list(
        question.other_options
    )
