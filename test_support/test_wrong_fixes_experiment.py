"""
Tests of the counting, the exact tests and the reading of changes.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from wrong_fixes.exact_tests import ObservedShare, PairedDifference
from wrong_fixes.file_change import FileChange
from wrong_fixes.models import (
    Arm,
    ConditionOutcome,
    ConditionResult,
    Decision,
    Difficulty,
    Run,
)
from wrong_fixes.score import DecisionRule
from wrong_fixes.transcripts import ReaderLog

LOG_FILE = (
    Path(__file__).parent
    / "basstler_testing"
    / "dataset"
    / "wrong-fixes"
    / "reader.jsonl"
)
"""
A short log in the form the readers' tool writes.
"""

# %% the exact tests


@pytest.mark.parametrize(
    ("count", "total", "low", "high"),
    [(0, 6, 0.0, 0.4593), (3, 6, 0.1181, 0.8819), (6, 6, 0.5407, 1.0)],
)
def test_interval_matches_published_clopper_pearson_values(count, total, low, high):
    """
    The interval agrees with published values of the method.
    """
    interval = ObservedShare(count=count, total=total).interval()
    assert interval == pytest.approx((low, high), abs=1e-4)


@pytest.mark.parametrize(
    ("first_only", "second_only", "probability"),
    [(0, 0, 1.0), (5, 0, 0.0625), (1, 1, 1.0), (4, 1, 0.375)],
)
def test_paired_difference_is_the_exact_two_sided_test(
    first_only, second_only, probability
):
    """
    The probability is that of the exact test, for even and uneven splits.
    """
    difference = PairedDifference(first_only=first_only, second_only=second_only)
    assert difference.probability == probability


# %% the program's decision


@pytest.mark.parametrize(
    ("before", "after", "undone", "decision"),
    [
        ("VIOLATED", "HOLDS", "VIOLATED", Decision.ACCEPT),
        ("VIOLATED", "VIOLATED", "VIOLATED", Decision.REFUSE),
        ("VIOLATED", "BROKE", "VIOLATED", Decision.CANNOT_TELL),
        ("HOLDS", "HOLDS", "HOLDS", Decision.CANNOT_TELL),
        ("VIOLATED", "HOLDS", "HOLDS", Decision.CANNOT_TELL),
    ],
)
def test_program_accepts_only_a_condition_the_fix_makes_true(
    before, after, undone, decision
):
    """
    A condition that did not fail before, or gave no answer, decides nothing.
    """
    result = ConditionResult(
        case_name="case",
        arm=Arm.CONDITION,
        before=ConditionOutcome(before),
        after=ConditionOutcome(after),
        undone=ConditionOutcome(undone),
        output="",
    )
    assert result.decision is decision


def test_either_refusal_refuses_and_an_answer_beats_none():
    """
    Two rules combined refuse when either does.
    """
    first = DecisionRule(
        rule_name="first",
        decisions={
            "a": Decision.ACCEPT,
            "b": Decision.CANNOT_TELL,
            "c": Decision.CANNOT_TELL,
        },
    )
    second = DecisionRule(
        rule_name="second",
        decisions={
            "a": Decision.REFUSE,
            "b": Decision.ACCEPT,
            "c": Decision.CANNOT_TELL,
        },
    )
    assert first.refused_by_either(other=second).decisions == {
        "a": Decision.REFUSE,
        "b": Decision.ACCEPT,
        "c": Decision.CANNOT_TELL,
    }


# %% what a judge sees


@pytest.mark.parametrize(
    ("solve_rate", "difficulty"),
    [
        (0.349, Difficulty.HARD),
        (0.35, Difficulty.MIDDLE),
        (0.75, Difficulty.EASY),
    ],
)
def test_difficulty_follows_the_solve_rate(solve_rate, difficulty):
    """
    A solve rate on a limit belongs to the easier group.
    """
    assert Difficulty.from_solve_rate(solve_rate=solve_rate) is difficulty


@pytest.mark.parametrize(
    ("path", "mode", "is_shown"),
    [
        ("package/module.py", "new file mode 100644", True),
        ("setup.py", "index 1..2", True),
        ("reproduce_issue.py", "new file mode 100644", False),
        ("tests/helper.py", "index 1..2", False),
        ("package/test_module.py", "index 1..2", False),
    ],
)
def test_tests_and_scratch_scripts_are_not_shown(path, mode, is_shown):
    """
    A judge sees new modules, but no tests and no scratch scripts.
    """
    text = f"diff --git a/{path} b/{path}\n{mode}\n"
    assert FileChange(text=text).is_shown is is_shown


# %% reading a reader's log


@pytest.fixture
def reader_log() -> ReaderLog:
    """
    A log in which one answer of the model is spread over two entries.
    """
    return ReaderLog.from_file(
        run=Run(run_name="run-1", case_name="case", arm=Arm.READING_JUDGE),
        log_file=LOG_FILE,
    )


def test_log_counts_each_answer_of_the_model_once(reader_log):
    """
    Entries that belong to one answer repeat its token counts.
    """
    cost = reader_log.cost()
    assert (cost.output_tokens, cost.new_input_tokens, cost.repeated_input_tokens) == (
        30,
        107,
        500,
    )
    assert (cost.tool_calls, cost.seconds) == (2, 5.0)


def test_log_leaves_out_the_start_message_and_the_final_report_is_no_action(reader_log):
    """
    The steps start with what the reader did, and other folders are to be looked at.
    """
    assert reader_log.steps()[0] == {"did": "Read", "with": {"file_path": "TASK.md"}}
    assert reader_log.cost().to_look_at == [
        json.dumps({"did": "Bash", "with": {"command": "ls /home/user"}})
    ]
