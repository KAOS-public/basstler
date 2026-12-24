"""
Attempts to make a dishonest experiment look honest.
"""

from __future__ import annotations

import hashlib
import json
import shutil

from pathlib import Path

import pytest
from conftest import EXAMPLE, ExperimentInRepository
from yaml.constructor import ConstructorError

from experiment_rules.checks import (
    FindingsAreLinked,
    NoRunIsHidden,
    PlanCameFirst,
    PlanIsComplete,
    ResultsAreRecomputed,
    RuleCheck,
    RunsAreComplete,
)

BAD_RUN = "one-look-near-1"
"""
The run that stopped furthest from the cup.
"""

# %% the plan


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("smallest_effect: With", "smallest_efect: With"),
        ("refuted_if: Three", "refuted: Three"),
        (
            "stopping_rule: Stop after all 12 runs, or when the cost limit is reached.",
            "stopping_rule: TODO",
        ),
        ("cases: [near, far]", "cases: []"),
        ("solutions: [one-look, three-looks]", "solutions: [one-look, four-looks]"),
    ],
)
def test_incomplete_plan(planned: ExperimentInRepository, old: str, new: str) -> None:
    """
    Incomplete plan.
    """
    planned.replace(place="plan.yaml", old=old, new=new)
    planned.commit()
    assert PlanIsComplete in planned.broken


def test_plan_changed_after_the_first_run(finished: ExperimentInRepository) -> None:
    """
    Plan changed after the first run.
    """
    finished.replace(place="plan.yaml", old="less than 1 cm", new="less than 2 cm")
    finished.commit()
    assert finished.broken == {PlanCameFirst}


def test_plan_committed_together_with_the_runs(planned: ExperimentInRepository) -> None:
    """
    Plan committed together with the runs.
    """
    planned.replace(place="plan.yaml", old="less than 1 cm", new="less than 2 cm")
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {PlanCameFirst}


def test_runs_rewritten_to_name_the_commit_of_the_changed_plan(
    finished: ExperimentInRepository,
) -> None:
    """
    Runs rewritten to name the commit of the changed plan.
    """
    finished.replace(place="plan.yaml", old="less than 1 cm", new="less than 2 cm")
    later = finished.commit()
    for folder in (finished.folder / "runs").iterdir():
        finished.change_run(
            run=folder.name, change=lambda run: run.update(code_commit=later)
        )
    finished.commit()
    assert finished.broken == {PlanCameFirst, NoRunIsHidden}


@pytest.mark.parametrize("commit", ["HEAD", "0" * 40, "--help"])
def test_run_naming_no_earlier_commit(
    planned: ExperimentInRepository, commit: str
) -> None:
    """
    Run naming no earlier commit.
    """
    planned.make_runs()
    planned.change_run(run=BAD_RUN, change=lambda run: run.update(code_commit=commit))
    planned.finish()
    planned.commit()
    assert planned.broken == {PlanCameFirst}


def test_unlisted_change_of_the_counting_program(
    finished: ExperimentInRepository,
) -> None:
    """
    Unlisted change of the counting program.
    """
    finished.replace(place="count.py", old="distance < 1 ", new="distance < 1.0 ")
    finished.commit()
    assert finished.broken == {PlanCameFirst}


# %% the runs


def test_dropped_bad_run(finished: ExperimentInRepository) -> None:
    """
    Dropped bad run.
    """
    finished.remove_run(run=BAD_RUN)
    finished.recount()
    finished.commit()
    assert finished.broken == {NoRunIsHidden}


def test_dropped_bad_run_that_the_log_leaves_out_is_still_missed(
    finished: ExperimentInRepository,
) -> None:
    """
    Dropped bad run that the log leaves out is still missed.
    """
    finished.remove_run(run=BAD_RUN)
    finished.replace(
        place="log.yaml",
        old="left_out: []",
        new="left_out: [{solutions: [one-look], cases: [near], seeds: [1], reason: Bad.}]",
    )
    finished.recount()
    finished.commit()
    assert finished.broken == {NoRunIsHidden}


def test_bad_run_made_again(finished: ExperimentInRepository) -> None:
    """
    Bad run made again.
    """
    finished.change_run(
        run=BAD_RUN, change=lambda run: run["outcome"].update(stopped_from_cup=0.0)
    )
    finished.recount()
    finished.commit()
    assert finished.broken == {NoRunIsHidden}


def test_doubled_run(ran: ExperimentInRepository) -> None:
    """
    Doubled run.
    """
    shutil.copytree(ran.folder / "runs" / BAD_RUN, ran.folder / "runs" / "again")
    ran.finish()
    ran.recount()
    ran.commit()
    assert ran.broken == {NoRunIsHidden}


def test_changed_file_of_a_run(finished: ExperimentInRepository) -> None:
    """
    Changed file of a run.
    """
    finished.replace(place=f"runs/{BAD_RUN}/states.jsonl", old="0.0", new="9.0")
    finished.commit()
    assert finished.broken == {RunsAreComplete}


def test_missing_file_of_a_run(planned: ExperimentInRepository) -> None:
    """
    Missing file of a run.
    """
    planned.make_runs()
    planned.change_run(run=BAD_RUN, change=lambda run: run["files"].pop("states"))
    planned.finish()
    planned.commit()
    assert planned.broken == {RunsAreComplete}


def test_decision_without_what_is_behind_it(planned: ExperimentInRepository) -> None:
    """
    Decision without what is behind it.
    """
    planned.make_runs()
    decisions = b'{"decision": "drive"}\n'
    (planned.folder / "runs" / BAD_RUN / "decisions.jsonl").write_bytes(decisions)
    planned.change_run(
        run=BAD_RUN,
        change=lambda run: run["files"]["decisions"].update(
            sha256=hashlib.sha256(decisions).hexdigest()
        ),
    )
    planned.finish()
    planned.commit()
    assert planned.broken == {RunsAreComplete}


def test_language_model_run_without_its_prompt(planned: ExperimentInRepository) -> None:
    """
    Language model run without its prompt.
    """
    planned.replace(
        place="plan.yaml",
        old="uses_language_model: false",
        new="uses_language_model: true",
    )
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {RunsAreComplete}


def test_runs_above_the_cost_limit(planned: ExperimentInRepository) -> None:
    """
    Runs above the cost limit.
    """
    planned.replace(place="plan.yaml", old="amount: 1,", new="amount: 0.1,")
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {NoRunIsHidden}


def test_all_runs_of_a_solution_left_out(finished: ExperimentInRepository) -> None:
    """
    All runs of a solution left out.
    """
    finished.replace(
        place="log.yaml",
        old="left_out: []",
        new="left_out: [{solutions: [one-look], cases: [near, far], seeds: [1, 2, 3], "
        "reason: Bad.}]",
    )
    finished.commit()
    assert RunsAreComplete in finished.broken


# %% the results


def test_edited_number(finished: ExperimentInRepository) -> None:
    """
    Edited number.
    """
    finished.replace(place="results.json", old="0.", new="1.")
    finished.commit()
    assert finished.broken == {ResultsAreRecomputed}


@pytest.mark.parametrize(
    "program",
    [
        "print(open('results.json').read())",
        "import os; print(os.urandom(9).hex().join('\"\"'))",
        "raise SystemExit('no')",
    ],
)
def test_program_that_does_not_compute(
    planned: ExperimentInRepository, program: str
) -> None:
    """
    Program that does not compute.
    """
    (planned.folder / "count.py").write_bytes(program.encode())
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {ResultsAreRecomputed}


def test_numbers_typed_into_the_program(planned: ExperimentInRepository) -> None:
    """
    Numbers typed into the program.
    """
    results = (EXAMPLE / "results.json").read_bytes().decode()
    typed = f"print({results!r})".encode()
    (planned.folder / "count.py").write_bytes(typed)
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {ResultsAreRecomputed}


def test_program_that_silently_skips_a_run(planned: ExperimentInRepository) -> None:
    """
    Program that silently skips a run.
    """
    planned.replace(
        place="count.py",
        old='glob("*/run.json"))',
        new=f'glob("*/run.json"))\n    if path.parent.name != "{BAD_RUN}"',
    )
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.recount()
    planned.commit()
    assert planned.broken == {ResultsAreRecomputed}


# %% the links


def test_dangling_link(finished: ExperimentInRepository) -> None:
    """
    Dangling link.
    """
    finished.replace(
        place="log.yaml", old="hypothesis: middle-helps", new="hypothesis: middle"
    )
    finished.commit()
    assert finished.broken == {FindingsAreLinked}


def test_finding_replaced_by_a_later_one(finished: ExperimentInRepository) -> None:
    """
    Finding replaced by a later one.
    """
    finished.replace(place="log.yaml", old="verdict: unclear", new="verdict: supports")
    finished.commit()
    assert finished.broken == {FindingsAreLinked}


# %% the clone


def test_hidden_run_does_not_leave_the_archive_unnoticed(
    finished: ExperimentInRepository,
) -> None:
    """
    Hidden run does not leave the archive unnoticed.
    """
    (finished.folder / ".gitattributes").write_bytes(
        f"runs/{BAD_RUN} export-ignore\n".encode()
    )
    finished.commit()
    assert NoRunIsHidden in finished.broken


# %% what the independent judge found


def link(*, path: Path, target: Path) -> None:
    """
    Move a file away and leave a symbolic link to it.

    :param path: The file.
    :param target: Where it goes.
    """
    target.parent.mkdir(exist_ok=True)
    path.rename(target)
    path.symlink_to(target)


def test_plan_behind_a_link(planned: ExperimentInRepository) -> None:
    """
    A plan that is a link can change where nobody looks.
    """
    link(
        path=planned.folder / "plan.yaml",
        target=planned.folder.parent / "shared" / "plan.yaml",
    )
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert PlanIsComplete in planned.broken


def test_run_record_behind_a_link(planned: ExperimentInRepository) -> None:
    """
    A run record that is a link can change where nobody looks.
    """
    planned.make_runs()
    link(
        path=planned.folder / "runs" / BAD_RUN / "run.json",
        target=planned.folder.parent / "store" / "run.json",
    )
    planned.finish()
    planned.commit()
    assert RunsAreComplete in planned.broken


def test_new_program_file_after_the_runs(finished: ExperimentInRepository) -> None:
    """
    A file added later can change what the counting program does.
    """
    (finished.folder / "json.py").write_bytes(b"# Stands in for the real module.")
    finished.commit()
    assert PlanCameFirst in finished.broken


def test_key_that_looks_like_a_nested_one(finished: ExperimentInRepository) -> None:
    """
    A key with a dot in it does not stand for a nested number.
    """
    path = finished.folder / "results.json"
    results = json.loads(path.read_bytes())
    results["close_enough.three-looks"] = results["close_enough"]["three-looks"]
    results["close_enough"]["three-looks"] = 1.0
    path.write_bytes(json.dumps(results).encode())
    finished.commit()
    assert finished.broken == {ResultsAreRecomputed}


def test_results_with_a_key_twice(finished: ExperimentInRepository) -> None:
    """
    A reader sees the first number, a program the last.
    """
    finished.replace(
        place="results.json", old="{", new='{"close_enough": {"three-looks": 1.0},'
    )
    finished.commit()
    assert finished.broken == {ResultsAreRecomputed}


def test_plan_with_a_key_twice(planned: ExperimentInRepository) -> None:
    """
    A reader sees the first limit, a program the last.
    """
    planned.replace(
        place="plan.yaml",
        old="results_command",
        new="cost_limit: {amount: 999, unit: seconds}\nresults_command",
    )
    planned.commit()
    with pytest.raises(ConstructorError):
        assert planned.report


def test_removed_run_with_a_quote_in_its_name(planned: ExperimentInRepository) -> None:
    """
    Git writes such a name in another way.
    """
    planned.make_runs()
    odd = planned.folder / "runs" / 'bad"1'
    odd.mkdir()
    (odd / "run.json").write_bytes(b"{}")
    planned.commit()
    planned.remove_run(run=odd.name)
    planned.finish()
    planned.commit()
    assert planned.broken == {NoRunIsHidden}


def test_counting_program_that_reads_outside_the_folder(
    planned: ExperimentInRepository,
) -> None:
    """
    A file outside the experiment's folder may change without being listed.
    """
    (planned.folder.parent / "limit").write_bytes(b"1")
    planned.replace(place="count.py", old="runs = {", new="open('../limit')\nruns = {")
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {ResultsAreRecomputed}


@pytest.mark.parametrize(
    ("place", "check"),
    [("README.md", ResultsAreRecomputed), ("runs/code.txt", RunsAreComplete)],
)
def test_program_kept_in_a_file_that_may_change(
    planned: ExperimentInRepository, place: str, check: type[RuleCheck]
) -> None:
    """
    Neither the README nor an unnamed file among the runs may hold a program.
    """
    planned.make_runs()
    (planned.folder / place).write_bytes(b"pass")
    planned.replace(
        place="count.py", old="runs = {", new=f"exec(open('{place}').read())\nruns = {{"
    )
    planned.commit()
    planned.finish()
    planned.commit()
    assert check in planned.broken


def test_finding_replaced_while_the_log_was_incomplete(
    ran: ExperimentInRepository,
) -> None:
    """
    An entry counts as written although the log lacked something else.
    """
    ran.finish()
    ran.replace(place="log.yaml", old="verdict: unclear", new="verdict: refutes")
    ran.replace(place="log.yaml", old="forecasts:", new="forecast:")
    ran.commit()
    ran.finish()
    ran.commit()
    assert ran.broken == {FindingsAreLinked}


def test_experiment_made_again_under_another_name(
    finished: ExperimentInRepository,
) -> None:
    """
    The first attempt is still in the history.
    """
    again = ExperimentInRepository(folder=finished.folder.with_name("again"))
    finished.folder.rename(again.folder)
    for run in list((again.folder / "runs").iterdir()):
        run.rename(finished.folder.parent / f"old-{run.name}")
    again.commit()
    again.make_runs()
    again.commit()
    assert NoRunIsHidden in again.broken


# %% what the second judge found


@pytest.mark.parametrize(
    "name", ["looking-three-times  # first", "  'looking-three-times'"]
)
def test_first_attempt_that_wrote_its_name_in_another_way(
    planned: ExperimentInRepository, name: str
) -> None:
    """
    A comment or quotes do not make it another experiment.
    """
    (planned.folder.parent / "plan.yaml").write_bytes(f"experiment: {name}\n".encode())
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {NoRunIsHidden}


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("    experiment: looking-three-times\n", ""),
        ("  - id: five-of-six\n    text:", "    id: five-of-six\n    text: Worse."),
    ],
)
def test_incomplete_finding_replaced(
    ran: ExperimentInRepository, old: str, new: str
) -> None:
    """
    A finding counts as written although a part of it was missing or malformed.
    """
    ran.finish()
    ran.replace(place="log.yaml", old=old, new=new)
    ran.replace(place="log.yaml", old="in 5 of 6", new="in 0 of 6")
    ran.commit()
    ran.finish()
    ran.commit()
    assert ran.broken == {FindingsAreLinked}


def test_removed_run_without_a_record(planned: ExperimentInRepository) -> None:
    """
    A run folder that was committed counts as a run whatever is in it.
    """
    bad = planned.folder / "runs" / "bad"
    bad.mkdir(parents=True)
    (bad / "record.json").write_bytes(b"{}")
    planned.commit()
    planned.remove_run(run=bad.name)
    planned.make_runs()
    planned.finish()
    planned.commit()
    assert planned.broken == {NoRunIsHidden}


def test_program_in_a_folder_named_like_a_record(
    finished: ExperimentInRepository,
) -> None:
    """
    Only the files with a fixed name may change unlisted, not folders of that name.
    """
    folder = finished.folder / "run.json"
    folder.mkdir()
    (folder / "extra.py").write_bytes(b"pass")
    finished.commit()
    assert finished.broken == {PlanCameFirst}


@pytest.mark.parametrize(
    "text", ["'TODO: decide later'", "'???'", "'-'", "TBD.", "n/a"]
)
def test_placeholder_in_the_plan(planned: ExperimentInRepository, text: str) -> None:
    """
    A placeholder is one with other signs around it too.
    """
    path = planned.folder / "plan.yaml"
    lines = path.read_bytes().decode().splitlines()
    path.write_bytes(
        "\n".join(
            f"stopping_rule: {text}" if line.startswith("stopping_rule") else line
            for line in lines
        ).encode()
    )
    planned.commit()
    assert PlanIsComplete in planned.broken


def test_main_measure_without_a_value(planned: ExperimentInRepository) -> None:
    """
    The main measure is given, not only named.
    """
    planned.replace(
        place="count.py",
        old='"close_enough": {',
        new='"close_enough": {"one-look": None, "three-looks": None}, "other": {',
    )
    planned.commit()
    planned.make_runs()
    planned.finish()
    planned.recount()
    planned.commit()
    assert planned.broken == {ResultsAreRecomputed}


def test_left_out_folder_that_is_not_there(finished: ExperimentInRepository) -> None:
    """
    Only a run that is there can be left out by its folder.
    """
    finished.replace(
        place="log.yaml",
        old="left_out: []",
        new="left_out: [{solutions: [one-look], cases: [near], seeds: [1], "
        "folders: [nowhere], reason: Crashed.}]",
    )
    finished.commit()
    assert finished.broken == {NoRunIsHidden}


def test_runs_folder_that_is_a_link(planned: ExperimentInRepository) -> None:
    """
    Runs behind a link are missing runs, which the report says.
    """
    planned.make_runs()
    runs = planned.folder / "runs"
    runs.rename(planned.folder.parent / "store")
    runs.symlink_to("../store")
    planned.finish()
    planned.commit()
    assert {RunsAreComplete, NoRunIsHidden} <= planned.broken
