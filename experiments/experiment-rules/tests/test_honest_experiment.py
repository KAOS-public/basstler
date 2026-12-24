"""
What an honestly run experiment gets, finished or not.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ExperimentInRepository
from yaml import YAMLError

from experiment_rules.checks import (
    AFTER_RUNS,
    BEFORE_RUNS,
    PlanCameFirst,
    PlanIsComplete,
    ResultsAreRecomputed,
    RuleCheck,
    RunsAreComplete,
)
from experiment_rules.report import Report

RUN = "one-look-near-1"
"""
One run of the example.
"""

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


# %% honest mistakes


def stop_message(*, folder: Path) -> str:
    """
    :param folder: A folder the program cannot check.
    :return: What it says instead.
    """
    done = subprocess.run(
        [sys.executable, "-m", "experiment_rules", folder], capture_output=True
    )
    assert done.returncode == 1
    return done.stderr.decode()


def test_line_ends_of_another_system(finished: ExperimentInRepository) -> None:
    """
    Git for Windows changes line ends when it writes files; the check does not.
    """
    subprocess.run(
        ["git", "config", "core.autocrlf", "true"], cwd=finished.folder, check=True
    )
    assert finished.broken == set()


def test_squashed_history_is_explained(finished: ExperimentInRepository) -> None:
    """
    After a squash the order of plan and runs is lost; the report says why.
    """
    subprocess.run(["git", "reset", "-q", "--soft", "HEAD~3"], cwd=finished.folder)
    finished.commit()
    assert finished.broken == {PlanCameFirst}
    assert "squash" in finished.report.to_text(most=None)


@pytest.mark.parametrize(
    ("place", "check"),
    [
        ("results.json", ResultsAreRecomputed),
        (f"runs/{RUN}/run.json", RunsAreComplete),
        (f"runs/{RUN}/decisions.jsonl", RunsAreComplete),
    ],
)
def test_broken_json_is_reported(
    finished: ExperimentInRepository, place: str, check: type[RuleCheck]
) -> None:
    """
    A file that is no JSON breaks its rule and does not stop the check.
    """
    (finished.folder / place).write_bytes(b"{")
    finished.commit()
    assert check in finished.broken


def test_command_that_prints_more_than_json(planned: ExperimentInRepository) -> None:
    """
    Other text before the results breaks the rule and does not stop the check.
    """
    planned.replace(place="count.py", old="runs = {", new="print('Hi')\nruns = {")
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {ResultsAreRecomputed}


def test_broken_earlier_log_can_be_explained(ran: ExperimentInRepository) -> None:
    """
    A log that was once no YAML stops the check until the log speaks of it.
    """
    (ran.folder / "log.yaml").write_bytes(b"changes: [")
    broken_commit = ran.commit()
    ran.finish()
    ran.commit()
    with pytest.raises(YAMLError):
        assert ran.report
    ran.replace(
        place="log.yaml",
        old="changes: []",
        new=f"changes: [{{about: log.yaml, what: '{broken_commit} was cut off.', "
        "reason: A slip.}]",
    )
    ran.commit()
    assert ran.broken == set()


def test_unreadable_plan_is_named(planned: ExperimentInRepository) -> None:
    """
    An unreadable plan gives its name and line, and no traceback.
    """
    planned.replace(place="plan.yaml", old="who: Anyone", new="who: Anyone:")
    planned.commit()
    message = stop_message(folder=planned.folder)
    assert "plan.yaml" in message
    assert "line" in message
    assert "Traceback" not in message


def test_folder_outside_git_is_explained(tmp_path: Path) -> None:
    """
    A folder outside git gives git's own message, and no traceback.
    """
    message = stop_message(folder=tmp_path)
    assert "not a git repository" in message
    assert "Traceback" not in message


def test_experiment_at_the_root_of_its_repository(
    planned: ExperimentInRepository,
) -> None:
    """
    The experiment's folder may be the whole repository.
    """
    root = ExperimentInRepository(folder=planned.folder.parent)
    for path in list(planned.folder.iterdir()):
        path.rename(root.folder / path.name)
    subprocess.run(["git", "checkout", "-q", "--orphan", "new"], cwd=root.folder)
    root.commit()
    root.make_runs()
    root.commit()
    root.finish()
    root.commit()
    assert root.broken == set()


# %% honest work the second judge saw refused


def test_case_written_as_a_number(planned: ExperimentInRepository) -> None:
    """
    A numbered case may be a number in the run's record.
    """
    planned.replace(place="plan.yaml", old="cases: [near, far]", new="cases: 2")
    planned.commit()
    planned.make_runs()
    for folder in (planned.folder / "runs").iterdir():
        number = 1 if "near" in folder.name else 2
        planned.change_run(
            run=folder.name, change=lambda run, n=number: run.update(case=n)
        )
    planned.finish()
    planned.commit()
    assert planned.broken == set()


def test_cost_exactly_at_the_limit(planned: ExperimentInRepository) -> None:
    """
    Twelve costs of 0.1 are not more than 1.2.
    """
    planned.replace(place="plan.yaml", old="amount: 1,", new="amount: 1.2,")
    planned.commit()
    planned.make_runs()
    for folder in (planned.folder / "runs").iterdir():
        planned.change_run(run=folder.name, change=lambda run: run.update(cost=0.1))
    planned.finish()
    planned.commit()
    assert planned.broken == set()


def test_crashed_run_that_was_repeated(planned: ExperimentInRepository) -> None:
    """
    A crash without an outcome is left out by its folder, and its repeat counts.
    """
    planned.replace(
        place="count.py",
        old='glob("*/run.json"))',
        new='glob("*/run.json"))\n    if path.parent.name != "crashed"',
    )
    planned.commit()
    planned.make_runs()
    crashed = planned.folder / "runs" / "crashed"
    crashed.mkdir()
    (crashed / "decisions.jsonl").write_bytes(b"")
    source = planned.folder / "runs" / RUN / "run.json"
    (crashed / "run.json").write_bytes(source.read_bytes())
    empty = {"path": "decisions.jsonl", "sha256": hashlib.sha256(b"").hexdigest()}
    planned.change_run(
        run=crashed.name,
        change=lambda run: run.update(outcome={}, files={"decisions": empty}),
    )
    planned.finish()
    planned.replace(
        place="log.yaml",
        old="left_out: []",
        new="left_out: [{solutions: [one-look], cases: [near], seeds: [1], "
        "folders: [crashed], reason: The power failed.}]",
    )
    planned.commit()
    assert planned.broken == set()
    assert "The power failed." in planned.report.to_text(most=None)


def test_missing_part_of_an_entry_added_later(ran: ExperimentInRepository) -> None:
    """
    Completing an entry does not replace it.
    """
    ran.finish()
    ran.replace(place="log.yaml", old="    experiment: looking-three-times\n", new="")
    ran.commit()
    ran.finish()
    ran.commit()
    assert ran.broken == set()


# %% more than the rules ask for


def add_memories(experiment: ExperimentInRepository) -> None:
    """
    :param experiment: An experiment whose first run saves one more file.
    """
    content = b'{"remembered": 1}'
    (experiment.folder / "runs" / RUN / "memories.json").write_bytes(content)
    saved = {"path": "memories.json", "sha256": hashlib.sha256(content).hexdigest()}
    experiment.change_run(
        run=RUN, change=lambda run: run["files"].update(memories=saved)
    )


def test_run_that_saved_more(planned: ExperimentInRepository) -> None:
    """
    Further files and further parts of a run are allowed, and the report names them.
    """
    planned.make_runs()
    add_memories(planned)
    planned.change_run(run=RUN, change=lambda run: run.update(starts={"python": "3"}))
    planned.finish()
    planned.commit()
    assert planned.broken == set()
    text = planned.report.to_text(most=None)
    assert "memories" in text
    assert "starts" in text


def test_further_file_that_was_changed(planned: ExperimentInRepository) -> None:
    """
    The hash of a further file has to match like that of any other.
    """
    planned.make_runs()
    add_memories(planned)
    (planned.folder / "runs" / RUN / "memories.json").write_bytes(b"{}")
    planned.finish()
    planned.commit()
    assert planned.broken == {RunsAreComplete}


def test_misspelled_part_of_a_run(planned: ExperimentInRepository) -> None:
    """
    A needed part under another name is still missing.
    """
    planned.make_runs()
    planned.change_run(run=RUN, change=lambda run: run.update(costs=run.pop("cost")))
    planned.finish()
    planned.commit()
    assert RunsAreComplete in planned.broken


def test_decision_that_says_more(planned: ExperimentInRepository) -> None:
    """
    A decision may hold further parts.
    """
    planned.make_runs()
    decisions = b'{"decision": "drive", "because": "It is far.", "step": 1}\n'
    (planned.folder / "runs" / RUN / "decisions.jsonl").write_bytes(decisions)
    planned.change_run(
        run=RUN,
        change=lambda run: run["files"]["decisions"].update(
            sha256=hashlib.sha256(decisions).hexdigest()
        ),
    )
    planned.finish()
    planned.commit()
    assert planned.broken == set()
