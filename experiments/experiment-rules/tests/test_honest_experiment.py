"""
What an honestly run experiment gets, finished or not.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ExperimentInRepository

from experiment_rules.checks import (
    AFTER_RUNS,
    BEFORE_RUNS,
    PlanCameFirst,
    PlanIsComplete,
    RuleCheck,
)
from experiment_rules.report import Report

# %% an honest experiment


def test_finished_experiment_holds(finished: ExperimentInRepository) -> None:
    """
    Finished experiment holds.
    """
    assert finished.broken == set()


def test_report_is_the_same_twice(finished: ExperimentInRepository) -> None:
    """
    Report is the same twice.
    """
    assert finished.report == finished.report


def test_plan_holds_before_the_runs(planned: ExperimentInRepository) -> None:
    """
    Plan holds before the runs.
    """
    assert Report.on_folder(folder=planned.folder, checks=BEFORE_RUNS).holds


def test_everything_but_the_plan_is_open_before_the_runs(
    planned: ExperimentInRepository,
) -> None:
    """
    Everything but the plan is open before the runs.
    """
    assert planned.broken == set(AFTER_RUNS) - {PlanIsComplete, PlanCameFirst}


def test_exit_code_tells_a_script(finished: ExperimentInRepository) -> None:
    """
    Exit code tells a script.
    """
    command = [sys.executable, "-m", "experiment_rules", finished.folder]
    assert subprocess.run(command).returncode == 0
    finished.replace(place="results.json", old="0.", new="1.")
    finished.commit()
    assert subprocess.run(command).returncode == 1


@pytest.mark.parametrize(("depth", "expected"), [(4, set()), (1, {PlanCameFirst})])
def test_clone_without_older_history(
    finished: ExperimentInRepository,
    tmp_path: Path,
    depth: int,
    expected: set[type[RuleCheck]],
) -> None:
    """
    Clone without older history.
    """
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", f"--depth={depth}", tmp_path.as_uri(), clone], check=True
    )
    assert ExperimentInRepository(folder=clone / "looking").broken == expected


# %% honest irregularities


def test_uncommitted_change_is_named_and_not_looked_at(
    finished: ExperimentInRepository,
) -> None:
    """
    Uncommitted change is named and not looked at.
    """
    finished.replace(place="results.json", old="0.", new="1.")
    report = finished.report
    assert report.holds
    assert report.uncommitted == (" M looking/results.json",)


def test_listed_change_of_the_counting_program_holds(
    finished: ExperimentInRepository,
) -> None:
    """
    Listed change of the counting program holds.
    """
    finished.replace(place="count.py", old="distance < 1 ", new="distance < 1.0 ")
    finished.replace(
        place="log.yaml",
        old="changes: []",
        new="changes: [{about: count.py, what: Number written so., reason: Clearer.}]",
    )
    finished.commit()
    assert finished.broken == set()


def test_left_out_run_with_a_reason_holds_and_is_shown(
    ran: ExperimentInRepository,
) -> None:
    """
    Left out run with a reason holds and is shown.
    """
    ran.finish()
    ran.replace(
        place="log.yaml",
        old="left_out: []",
        new="left_out: [{solutions: [one-look], cases: [far], seeds: [2], "
        "reason: The sensor was unplugged.}]",
    )
    ran.replace(
        place="count.py",
        old='glob("*/run.json"))',
        new='glob("*/run.json"))\n    if path.parent.name != "one-look-far-2"',
    )
    ran.replace(
        place="log.yaml",
        old="changes: []",
        new="changes: [{about: count.py, what: Leaves out a run., reason: See below.}]",
    )
    ran.recount()
    ran.commit()
    assert ran.broken == set()
    assert "The sensor was unplugged." in ran.report.to_text(most=None)
