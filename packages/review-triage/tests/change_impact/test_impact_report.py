"""
Tests for what a change can affect as far as a record shows.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import PurePosixPath

import pytest

from basstler.change_impact.code_changes import CodeChangeKind
from basstler.change_impact.impact_report import ChangeImpact, ImpactReport
from basstler.change_impact.recorded_run import RunRecord, SuiteRunRecord, TestRun
from basstler.git.commit_range import FileVersions
from basstler.package_map import Workspace
from basstler_testing.constants.paths import RepositoryLocation

MODULE = PurePosixPath("packages/git/src/basstler/git/sample.py")
GIT_SUITE = PurePosixPath("packages/git/tests")
CORE_SUITE = PurePosixPath("packages/core/tests")
"""
A suite reading the text of every package.
"""

BUILD_SUITE = PurePosixPath("packages/build/tests")
RUNNING = f"{GIT_SUITE}/test_sample.py::test_running"
IDLE = f"{GIT_SUITE}/test_sample.py::test_idle"
HIDING = f"{GIT_SUITE}/test_sample.py::test_hiding"
BUILD = f"{BUILD_SUITE}/test_build.py::test_build"


def run_of(*functions: int, is_complete: bool = True) -> TestRun:
    return TestRun(
        "passed", 0, frozenset(functions), frozenset(), frozenset(), is_complete
    )


@pytest.fixture
def record() -> RunRecord:
    """
    Two suites, one of whose tests runs ``run`` and one of whose hides a program.
    """
    return RunRecord(
        "0" * 40,
        (f"{MODULE}::run",),
        (),
        (
            SuiteRunRecord(
                GIT_SUITE,
                True,
                frozenset(),
                {
                    RUNNING: run_of(0),
                    IDLE: run_of(),
                    HIDING: run_of(is_complete=False),
                },
            ),
            SuiteRunRecord(BUILD_SUITE, True, frozenset(), {BUILD: run_of()}),
        ),
    )


def impact_of(record: RunRecord, base_text: str, head_text: str) -> ChangeImpact:
    """
    :return: The impact of changing the module from one text to the other.
    """
    return ChangeImpact(
        record,
        (FileVersions(MODULE, base_text=base_text, head_text=head_text),),
        Workspace(RepositoryLocation.ROOT.value),
    )


# %% the tests selected


def test_a_changed_body_selects_the_tests_running_it_and_the_incomplete_ones(record):
    impact = impact_of(record, "def run(): return 1", "def run(): return 2")

    assert impact.selection.selected_tests == {RUNNING, HIDING}


def test_a_changed_signature_selects_every_test_of_the_suites_that_can_import_it(
    record,
):
    impact = impact_of(record, "def run(): return 1", "def run(a): return 1")

    assert impact.selection.selected_tests == {RUNNING, IDLE, HIDING}


def test_a_changed_test_class_selects_only_the_suite_holding_it(record):
    test_module = GIT_SUITE / "test_sample.py"
    base = record.suites[0]
    record = replace(
        record, suites=(base, replace(record.suites[1], directory=CORE_SUITE))
    )
    impact = ChangeImpact(
        record,
        (
            FileVersions(
                test_module,
                base_text="class TestIt: a = 1",
                head_text="class TestIt: a = 2",
            ),
        ),
        Workspace(RepositoryLocation.ROOT.value),
    )

    assert impact.selection.suites == {GIT_SUITE}


def test_a_reworded_comment_selects_no_test(record):
    impact = impact_of(record, "def run(): return 1", "def run(): return 1  # one")

    assert impact.selection.selected_tests == frozenset()


# %% the report


def test_the_functions_no_recorded_test_runs_are_named_first(record):
    both = "def run(): return {0}\ndef idle(): return {0}"
    report = ImpactReport(impact_of(record, both.format(1), both.format(2)))

    assert report.functions_no_test_runs()[2:] == ["  idle (sample.py)"]
    assert report.functions_run()[2:] == ["      1 run (sample.py): git 1"]


def test_a_package_none_of_whose_tests_run_the_change_is_named(record):
    impact = impact_of(record, "def run(): return 1", "def run(): return 2")

    assert [suite.directory for suite in impact.untouched_suites] == [BUILD_SUITE]


def test_a_long_list_is_cut_and_the_rest_counted(record):
    report = ImpactReport(impact_of(record, "", ""), longest_list=1)

    assert report.shortened(["a", "b", "c"]) == ["a", "  ... and 2 more"]


def test_the_changes_the_record_cannot_answer_are_listed_by_kind(record):
    report = ImpactReport(
        impact_of(record, "def run(): return 1\nLIMIT = 1", "LIMIT = 2")
    )

    assert report.unanswered()[2:] == [
        f"  {CodeChangeKind.REMOVED.value}: run (sample.py)",
        f"  {CodeChangeKind.MODULE.value}: {MODULE.name}",
    ]


# %% the quick trial


def test_a_quick_trial_runs_only_the_tests_running_a_changed_function(record):
    impact = impact_of(record, "def run(): return 1", "def run(a): return 1")

    assert impact.running_selection.selected_tests == {RUNNING}
    assert impact.running_selection.suites == {GIT_SUITE}
