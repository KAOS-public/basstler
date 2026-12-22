"""
A pytest plugin that tells the recorder which test runs, and writes which tests passed.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import run_recorder

OUTCOMES_VARIABLE = "CODE_QUESTIONS_OUTCOMES"
"""
The environment variable naming the file the outcomes are written to.
"""

PHASES_OF_A_PASSED_TEST = 3
"""
Setup, call and teardown: a test passed when each of them did.
"""

passed_phases: dict[str, int] = {}
"""
How many phases of each test passed so far.
"""


def pytest_runtest_logstart(nodeid: str) -> None:
    """
    Record what runs from here on for this test.
    """
    if run_recorder.RECORDER is not None:
        run_recorder.RECORDER.current_test = nodeid


def pytest_runtest_logfinish(nodeid: str) -> None:
    """
    Record what runs from here on for no test.
    """
    if run_recorder.RECORDER is not None:
        run_recorder.RECORDER.current_test = run_recorder.OUTSIDE_ANY_TEST


def pytest_runtest_logreport(report: Any) -> None:
    """
    Count a phase that passed.
    """
    if report.outcome == "passed":
        passed_phases[report.nodeid] = passed_phases.get(report.nodeid, 0) + 1


def pytest_sessionfinish(session: Any) -> None:
    """
    Write the record of a worker, and the outcomes in the process that gathers them.
    """
    if run_recorder.RECORDER is not None:
        run_recorder.RECORDER.write()
    if "PYTEST_XDIST_WORKER" in os.environ or OUTCOMES_VARIABLE not in os.environ:
        return
    Path(os.environ[OUTCOMES_VARIABLE]).write_text(
        json.dumps(
            sorted(
                test
                for test, phases in passed_phases.items()
                if phases == PHASES_OF_A_PASSED_TEST
            )
        ),
        encoding="utf-8",
    )
