"""
Tests for recording which functions each test of a suite runs.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

from basstler.affected_tests import PytestWord
from basstler.change_impact.recorded_run import (
    InstalledRecorder,
    ProbeOutput,
    ProbeSettings,
    PytestOption,
    RunRecord,
)
from basstler.change_impact.run_recorder import ProbeFile, ProbeVariable
from basstler.environment import PythonVariable
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation

SAMPLE = PurePosixPath("packages/sample")
SUITE = SAMPLE / "test_sample.py"


# %% a probed run of the sample suite


def probe_sample(directory: Path, *known: str, selected: tuple[str, ...] = ()):
    """
    Run the sample suite in two workers with the recorder installed in *directory* and
    started twice, as an environment naming its packages by two paths does.

    :return: What its processes wrote.
    """
    workspace = directory / "workspace"
    sample = workspace / SAMPLE
    sample.mkdir(parents=True)
    dataset = DatasetLocation.CHANGE_IMPACT / "workspace"
    shutil.copy(dataset / "sample.py", sample)
    shutil.copy(dataset / "sample_suite.py", workspace / SUITE)
    TextFile(sample / "notes.txt").write("")
    TextFile(sample / "conftest.py").write("")
    TextFile(workspace / "pytest.ini").write("[pytest]\n")
    installed = directory / "installed"
    installed.mkdir()
    InstalledRecorder.install_into(installed)
    TextFile(installed / "sitecustomize.py").write(InstalledRecorder.START * 2)
    probe = directory / "probe"
    probe.mkdir()
    settings = ProbeSettings(
        str(workspace), True, frozenset(known), frozenset(selected)
    )
    TextFile(probe / ProbeFile.SETTINGS).write(json.dumps(settings.to_json()))
    run = subprocess.run(
        [
            *(sys.executable, "-m", "pytest", PytestOption.PLUGIN),
            InstalledRecorder.MODULE,
            *(PytestWord.PROCESSES, "2"),
        ],
        cwd=workspace,
        env={
            **os.environ,
            PythonVariable.IMPORT_PATH: os.pathsep.join((str(installed), ".")),
            ProbeVariable.DIRECTORY: str(probe),
            ProbeVariable.CONTEXT: "",
        },
        capture_output=True,
    )
    assert run.stderr == b""
    return ProbeOutput(probe)


@pytest.fixture(scope="module")
def record(tmp_path_factory) -> RunRecord:
    """
    The record of the sample suite.
    """
    output = probe_sample(tmp_path_factory.mktemp("recorded"))
    return RunRecord.from_outputs("commit", {SAMPLE: output})


def runners_of(record: RunRecord, function: str) -> set[str]:
    """
    :return: The names of the recorded tests that ran *function*.
    """
    tests = record.tests_by_function.get(f"{SAMPLE}/sample.py::{function}", ())
    return {test.partition("::")[2] for test in tests}


# %% what each test ran


def test_a_function_is_recorded_for_the_test_that_ran_it(record):
    assert runners_of(record, "run_by_one_test") == {"test_runs_one"}


def test_every_test_using_a_shared_fixture_runs_what_it_ran_once(record):
    assert runners_of(record, "run_by_shared_fixture") == {
        "test_uses_fixture_first",
        "test_uses_fixture_second",
    }


def test_what_loading_the_suite_ran_is_run_by_every_test(record):
    assert runners_of(record, "run_while_loading") == {
        test.partition("::")[2] for test in record.outcomes
    }


def test_a_program_a_test_starts_is_recorded_for_it(record):
    assert runners_of(record, "run_in_another_process") == {"test_starts_process"}


def test_a_function_never_run_has_no_test(record):
    assert runners_of(record, "run_by_no_test") == set()


def test_a_test_hiding_the_program_it_starts_is_incomplete(record):
    assert record.incomplete_tests == {f"{SUITE}::test_hides_process"}


def test_the_tests_that_start_a_program_are_kept(record):
    assert record.tests_starting_programs == {
        f"{SUITE}::test_starts_process",
        f"{SUITE}::test_hides_process",
    }


def test_a_file_a_test_opens_names_the_test(record):
    assert record.readers_of([SAMPLE / "notes.txt"]) == {f"{SUITE}::test_reads_file"}


# %% how each test ended


def test_the_outcome_of_each_test_is_kept(record):
    failed = {test for test, outcome in record.outcomes.items() if outcome == "failed"}
    assert failed == {f"{SUITE}::test_fails"}


def test_a_written_record_reads_back_equal(record, tmp_path):
    record.write(tmp_path / "record.json")

    assert RunRecord.read(tmp_path / "record.json") == record


def test_only_known_tests_not_selected_are_left_out(tmp_path, record):
    new = f"{SUITE}::test_fails"
    selected = f"{SUITE}::test_runs_one"
    known = set(record.outcomes) - {new}

    output = probe_sample(tmp_path, *known, selected=(selected,))

    assert set(output.ending.outcomes) == {new, selected}


def test_a_suite_that_could_not_run_is_recorded_as_such(tmp_path):
    record = RunRecord.from_outputs("commit", {SAMPLE: ProbeOutput(tmp_path)})

    assert [suite.ran for suite in record.suites] == [False]
