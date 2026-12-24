"""
What an honestly run experiment gets, finished or not.
"""

from __future__ import annotations

import subprocess
import sys

from experiment_rules.checks import AFTER_RUNS, BEFORE_RUNS, PlanIsComplete
from experiment_rules.report import Report

# %% an honest experiment


def test_finished_experiment_holds(finished):
    assert finished.broken == set()


def test_report_is_the_same_twice(finished):
    assert finished.report == finished.report


def test_plan_holds_before_the_runs(planned):
    assert Report.on_folder(folder=planned.folder, checks=BEFORE_RUNS).holds


def test_everything_but_the_plan_is_open_before_the_runs(planned):
    assert planned.broken >= set(AFTER_RUNS) - {PlanIsComplete} - {AFTER_RUNS[1]}


def test_exit_code_tells_a_script(finished):
    command = [sys.executable, "-m", "experiment_rules", finished.folder]
    assert subprocess.run(command).returncode == 0
    finished.replace(place="results.json", old="0.", new="1.")
    finished.commit()
    assert subprocess.run(command).returncode == 1


# %% honest irregularities


def test_uncommitted_change_is_named_and_not_looked_at(finished):
    finished.replace(place="results.json", old="0.", new="1.")
    report = finished.report
    assert report.holds
    assert report.uncommitted == (" M looking/results.json",)


def test_listed_change_of_the_counting_program_holds(finished):
    finished.replace(place="count.py", old="distance < 1 ", new="distance < 1.0 ")
    finished.replace(
        place="log.yaml",
        old="changes: []",
        new="changes: [{about: count.py, what: Number written so., reason: Clearer.}]",
    )
    finished.commit()
    assert finished.broken == set()


def test_left_out_run_with_a_reason_holds_and_is_shown(ran):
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
