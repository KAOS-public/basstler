"""
Tests for recording the calls of a run as one tree.
"""

from __future__ import annotations

import pytest

from basstler.flows_from_tests.call_recorder import ProgramWords, StepKind

from .shop import BASE, HEAD, SELLING, ShopFunction

# %% a recorded run


def names_below(tree):
    """
    :return: The names of the steps directly below *tree*.
    """
    return [child.name for child in tree.children]


def test_steps_are_kept_in_the_order_they_are_first_taken(tmp_path):
    """
    A step taken again adds to the count of its first line.
    """
    sell = BASE.record(tmp_path).children[0]

    assert sell.name == ShopFunction.SELL
    assert names_below(sell) == [
        ShopFunction.GREET,
        ShopFunction.SUM_UP,
        ShopFunction.PRINT,
    ]


def test_repeated_calls_are_one_step_that_says_how_often_it_ran(tmp_path):
    """
    Two articles are priced in one step.
    """
    sum_up = HEAD.record(tmp_path).children[0].children[0]

    assert names_below(sum_up) == [ShopFunction.PRICE]
    assert sum_up.children[0].count == 2


def test_a_program_a_step_starts_is_drawn_below_it_with_what_it_runs(tmp_path):
    """
    The calls of a child process join the tree of the test.
    """
    printed = BASE.record(tmp_path).children[0].children[2]

    program = printed.children[0]
    assert (program.kind, program.name) == (
        StepKind.PROGRAM,
        "python -m shop.receipt",
    )
    assert names_below(program) == [ShopFunction.MAIN]
    assert names_below(program.children[0]) == [ShopFunction.RECEIPT_TEXT]


def test_a_step_knows_the_line_that_calls_it(tmp_path):
    """
    The recorded line holds the call itself.
    """
    greet = BASE.record(tmp_path).children[0].children[0]

    assert BASE.text(SELLING).splitlines()[greet.line - 1].strip() == "self.greet()"


# %% the words of a program


@pytest.mark.parametrize(
    ("words", "label"),
    [
        (("/usr/bin/git", "-C", "/tmp/x1", "push", "origin"), "git push"),
        (("git", "-c", "user.name=a", "commit", "-m", "b"), "git commit"),
        (
            ("/x/bin/python3", "-m", "shop.plan", "check", "/tmp/y"),
            "python -m shop.plan check",
        ),
        (("python", "/tmp/y/run.py", "--fast"), "python run.py"),
        (("bash", "/tmp/y/start.sh", "/tmp/z"), "bash start.sh"),
        (("/bin/ls", "/tmp/y"), "ls"),
    ],
)
def test_a_program_is_named_without_what_differs_between_runs(words, label):
    """
    Temporary paths and options stay out of the name.
    """
    assert ProgramWords(words).label() == label
